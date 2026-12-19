# Deploying on the GISMap SI VM

The GISMap Online MCP server runs on the GISMap SI VM (`GIS-Map-SI`, Ubuntu 24.04) as a Docker
container, built on the VM the same way GISMap SI's `deploy-vm` builds its services. It is its own
Compose project, `gismap-mcp`. It shares the Docker daemon and the VM-local `cloudflared` with SI,
and nothing else: no SI container, compose file, network, volume, env file or credentials. It only
fetches fixed `gismap.online` documentation paths and never fetches user-supplied URLs.

| Item | Value |
|---|---|
| Image | `gismap-mcp:portal-<7-char commit>`, built on the VM from `/opt/gismap-mcp/source` |
| Container | `gismap-mcp`, Compose project `gismap-mcp` |
| Compose file | `/opt/gismap-mcp/compose.yaml` (copied from `deploy/compose.yaml`), tag in `/opt/gismap-mcp/.env` |
| Config | `/opt/gismap-mcp/config/mcp.env` (optional settings; empty by default, no secrets needed) |
| Listen | `127.0.0.1:8095` on the host only |
| Public | `https://mcp.gismap.online/mcp` via the existing tunnel |
| Limits | 512 MB memory (256 MB reservation), 1 CPU, 64 pids, read-only root, no capabilities |
| Logs | `docker logs gismap-mcp` (json-file, 3 × 10 MB) |
| Drift check | `gismap-mcp-contracts.timer`, hourly, runs inside the container |
| Deploy tool | `/opt/gismap-mcp/bin/deploy.sh` |

Ports already used by SI on this VM: 8000 (API), 8080 (Koop), 8090 (feature service), 3900 (Garage).

## 1. Preflight (read-only)

```bash
docker --version && docker compose version
free -h; df -h /var/lib/docker /opt
sudo ss -lntp | grep -E ':8095\b' || echo "8095 free"
systemctl show cloudflared -p ExecStart --value
```

If `ExecStart` contains `--token`, the tunnel is remotely managed and routes are added in the
Cloudflare dashboard. If it reads `/etc/cloudflared/config.yml`, routes live in that file.

## 2. Repository access

The repository is private. GitHub deploy keys are per repository, so SI's key cannot be reused.
`deploy.sh` runs git as root, so the key belongs to root:

```bash
sudo ssh-keygen -t ed25519 -N '' -C gismap-mcp-deploy -f /root/.ssh/gismap_mcp_deploy
sudo tee -a /root/.ssh/config >/dev/null <<'EOF'
Host github-gismap-mcp
  HostName github.com
  User git
  IdentityFile /root/.ssh/gismap_mcp_deploy
  IdentitiesOnly yes
EOF
sudo cat /root/.ssh/gismap_mcp_deploy.pub
```

Add the public key under the repository's Settings → Deploy keys, read-only.

## 3. First install

```bash
sudo install -d -m 0755 /opt/gismap-mcp
sudo GIT_SSH_COMMAND='ssh -o StrictHostKeyChecking=accept-new' \
  git clone git@github-gismap-mcp:geolibrerian/gismap-mcp.git /opt/gismap-mcp/source
sudo /opt/gismap-mcp/source/deploy/deploy.sh origin/main
```

`deploy.sh` checks the port, builds `gismap-mcp:portal-<commit>` from exactly that commit (via
`git archive`, not the working tree), writes the tag to `.env`, runs `docker compose up -d`, and
waits for `/health` on the new image. If the check fails it restores the previous tag. It then
installs the drift-check timer and a copy of itself at `/opt/gismap-mcp/bin/deploy.sh`, and keeps
the three newest images.

Local checks:

```bash
sudo /opt/gismap-mcp/bin/deploy.sh status
curl -fsS http://127.0.0.1:8095/health; curl -fsS http://127.0.0.1:8095/version
curl -s -H 'Host: mcp.gismap.online' -H 'Content-Type: application/json' \
  -H 'Accept: application/json, text/event-stream' http://127.0.0.1:8095/mcp \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/list"}' | grep -o '"name":"gismap_[a-z_]*"' | wc -l   # 12
```

## 4. Tunnel route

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
`sudo systemctl restart cloudflared` (this briefly drops SI's routes too).

Keep the original `Host` header (no `httpHostHeader`): the server only accepts `mcp.gismap.online`,
`localhost` and `127.0.0.1`.

Edge settings for `mcp.gismap.online`:

- Cache rule: bypass cache for the whole hostname.
- Rate limiting rule per IP on `/mcp`. Required: the in-process limiter is a single shared bucket
  (600 burst, 50/second). Hosted clients such as ChatGPT and Claude send many people's requests from
  a few addresses, so a low limit such as 60 requests/minute blocks them all at once. Exempt the
  address ranges those companies publish, or set the limit high enough for them.
- No Cloudflare Access or browser challenge in front of `/mcp`; MCP clients cannot solve them.

## 5. Verify from off the VM

```bash
curl -fsS https://mcp.gismap.online/health
npx @modelcontextprotocol/inspector   # Streamable HTTP, https://mcp.gismap.online/mcp, connection type "Via Proxy"
```

Use Inspector's proxy mode: the server refuses browser `Origin`s other than gismap.online, so a
direct browser connection gets 403. Then call `gismap_create_map` and open the returned `shareUrl`.

## OpenAI domain verification

The ChatGPT plugin dashboard shows a token when you connect the server. Add it to
`/opt/gismap-mcp/config/mcp.env`, recreate the container, and check it:

```bash
echo 'GISMAP_OPENAI_CHALLENGE=<token>' | sudo tee -a /opt/gismap-mcp/config/mcp.env
sudo docker compose --project-directory /opt/gismap-mcp up -d --force-recreate
curl -fsS https://mcp.gismap.online/.well-known/openai-apps-challenge
```

## Operations

- Upgrade: `sudo /opt/gismap-mcp/bin/deploy.sh origin/main` (or any ref or tag).
- Roll back: `sudo /opt/gismap-mcp/bin/deploy.sh rollback`.
- Status and history: `sudo /opt/gismap-mcp/bin/deploy.sh status`.
- Logs: `docker logs -f gismap-mcp` (access logging is off).
- Contract drift: a failed `gismap-mcp-contracts` unit (`systemctl --failed`,
  `journalctl -u gismap-mcp-contracts`) means gismap.online changed a schema or capability file.
  In the repo, run `python -m app.check_contracts`, copy the new files into `app/contracts`, run
  the tests, release.
- Withdraw: remove the `mcp` public hostname, then
  `docker compose --project-directory /opt/gismap-mcp down`. Neither touches SI.
