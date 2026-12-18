# Deploying on the GISMap SI VM

The GISMap Online MCP server runs on the GISMap SI VM (`GIS-Map-SI`, Ubuntu 24.04) as its own
systemd service. It shares the machine and the VM-local `cloudflared`, and nothing else: no SI
container, database, Compose project, credentials or Docker socket. It only fetches fixed
`gismap.online` documentation paths and never fetches user-supplied URLs.

| Item | Value |
|---|---|
| Service | `gismap-mcp.service`, user `gismap-mcp` (system, no login) |
| Code | `/opt/gismap-mcp/releases/<commit>/` (own venv), `/opt/gismap-mcp/current` symlink |
| Config | `/etc/gismap-mcp/config.env` (no secrets) |
| Listen | `127.0.0.1:8095` only |
| Public | `https://mcp.gismap.online/mcp` via the existing tunnel |
| Limits | 256 MB soft / 512 MB hard, 1 CPU, 64 tasks |
| Drift check | `gismap-mcp-contracts.timer`, hourly |

Ports already used by SI on this VM: 8000 (API), 8080 (Koop), 8090 (feature service), 3900 (Garage).

## 1. Preflight (read-only)

```bash
cat /etc/os-release | head -2
python3 --version            # needs 3.12+; Ubuntu 24.04 ships 3.12
free -h; df -h /opt; nproc
sudo ss -lntp | grep -E ':(8095)\b' || echo "8095 free"
systemctl is-active cloudflared
systemctl show cloudflared -p ExecStart --value
sudo test -f /etc/cloudflared/config.yml && echo "locally managed tunnel" || echo "probably remotely managed (token)"
```

If `ExecStart` contains `--token`, the tunnel is remotely managed and routes are added in the
Cloudflare dashboard. If it reads `/etc/cloudflared/config.yml`, routes live in that file.

If `python3 -m venv` fails, install `python3-venv` (`sudo apt install python3.12-venv`).

## 2. Install / upgrade

```bash
sudo git clone https://github.com/geolibrerian/gismap-mcp.git /opt/gismap-mcp/source
sudo /opt/gismap-mcp/source/deploy/deploy.sh origin/main
```

Upgrades: `sudo /opt/gismap-mcp/current/deploy/deploy.sh origin/main` (the copy in `source/` is
never checked out, so it would stay at the first clone's version).

If the repository is private, clone it with a read-only deploy key instead (as SI does), or set
`GISMAP_MCP_REPO` to an SSH URL. `deploy.sh` builds a fresh release and venv, installs the units,
restarts only `gismap-mcp`, checks `/health`, and restores the previous release if that fails.

Local checks:

```bash
curl -fsS http://127.0.0.1:8095/health
curl -fsS http://127.0.0.1:8095/ready
curl -fsS http://127.0.0.1:8095/version
sudo systemd-analyze security gismap-mcp
```

## 3. Tunnel route

Add one hostname to the existing tunnel. Do not change SI routes.

**Remotely managed (dashboard):** Zero Trust → Networks → Tunnels → the SI tunnel → Public
hostnames → Add: subdomain `mcp`, domain `gismap.online`, service `HTTP`, URL `127.0.0.1:8095`.
`gismap.online` must be a zone in the same Cloudflare account.

**Locally managed (`/etc/cloudflared/config.yml`):** add above the final catch-all rule:

```yaml
  - hostname: mcp.gismap.online
    service: http://127.0.0.1:8095
```

then `sudo cloudflared tunnel route dns <tunnel-name> mcp.gismap.online` and
`sudo systemctl restart cloudflared`.

Keep the original `Host` header (no `httpHostHeader`): the server only accepts `mcp.gismap.online`,
`localhost` and `127.0.0.1`.

Edge settings for `mcp.gismap.online`:

- Cache rule: bypass cache for the whole hostname.
- Rate limiting rule, e.g. 60 requests/minute per IP on `/mcp`.
- No Cloudflare Access or browser challenge in front of `/mcp`; MCP clients cannot solve them.

## 4. Verify from off the VM

```bash
curl -fsS https://mcp.gismap.online/health
npx @modelcontextprotocol/inspector   # transport: Streamable HTTP, URL https://mcp.gismap.online/mcp, connection type "Via Proxy"
```

Use Inspector's proxy mode: the server refuses browser `Origin`s other than gismap.online, so a
direct browser connection gets 403. Then call `gismap_create_map` and open the returned `shareUrl` in a browser.

## Operations

- Logs: `journalctl -u gismap-mcp -f` (access logging is off).
- Contract drift: `systemctl status gismap-mcp-contracts` / `journalctl -u gismap-mcp-contracts`.
  A failed unit means gismap.online changed a schema or capability file. Run
  `deploy/check-contracts` in the repo, copy the new files into `app/contracts`, run the tests,
  release.
- Rollback: `sudo /opt/gismap-mcp/current/deploy/rollback.sh [commit]`.
- Withdraw: remove the `mcp` public hostname, then `sudo systemctl disable --now gismap-mcp`.
  Neither touches SI.
