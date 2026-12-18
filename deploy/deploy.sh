#!/usr/bin/env bash
# Install or upgrade the GISMap Online MCP server on the GISMap SI VM.
#
#   sudo deploy/deploy.sh [git-ref]        # default: origin/main
#
# First install: run it from a fresh clone. Afterwards run the installed copy,
# /opt/gismap-mcp/current/deploy/deploy.sh, which is replaced by each release.
#
# Each release gets its own directory and venv under /opt/gismap-mcp/releases;
# /opt/gismap-mcp/current points at the live one. Touches nothing of GISMap SI.
set -Eeuo pipefail

root=/opt/gismap-mcp
source_dir="$root/source"
repo="${GISMAP_MCP_REPO:-https://github.com/geolibrerian/gismap-mcp.git}"
ref="${1:-origin/main}"
port=8095
python="${PYTHON:-python3}"

die() { echo "deploy: $*" >&2; exit 1; }
[[ $EUID -eq 0 ]] || die "run with sudo"
"$python" -c 'import sys; sys.exit(sys.version_info < (3, 12))' || die "Python 3.12+ required"

# Refuse to start if something other than us already holds the port.
if ss -Hltn "sport = :$port" | grep -q . && ! systemctl is-active --quiet gismap-mcp; then
  die "port $port is in use by another process"
fi

id gismap-mcp &>/dev/null || useradd --system --no-create-home --home-dir /nonexistent --shell /usr/sbin/nologin gismap-mcp
install -d -m 0755 "$root" "$root/releases"
install -d -m 0750 -g gismap-mcp /etc/gismap-mcp

if [[ -d "$source_dir/.git" ]]; then
  git -C "$source_dir" fetch --quiet --tags origin
else
  git clone --quiet "$repo" "$source_dir"
fi
commit="$(git -C "$source_dir" rev-parse --short=12 "$ref^{commit}")"
release="$root/releases/$commit"

if [[ ! -d "$release" ]]; then
  tmp="$release.tmp"; rm -rf "$tmp"
  git -C "$source_dir" archive "$commit" | { mkdir -p "$tmp"; tar -x -C "$tmp"; }
  "$python" -m venv "$tmp/.venv"
  "$tmp/.venv/bin/pip" install --quiet --no-cache-dir --upgrade pip
  "$tmp/.venv/bin/pip" install --quiet --no-cache-dir "$tmp"
  chown -R root:root "$tmp"; chmod -R go-w "$tmp"
  mv "$tmp" "$release"
fi

[[ -f /etc/gismap-mcp/config.env ]] || install -m 0640 -g gismap-mcp "$release/deploy/config.env.example" /etc/gismap-mcp/config.env
for unit in gismap-mcp.service gismap-mcp-contracts.service gismap-mcp-contracts.timer; do
  install -m 0644 "$release/deploy/$unit" "/etc/systemd/system/$unit"
done

previous="$(readlink -f "$root/current" 2>/dev/null || true)"
ln -sfn "$release" "$root/current.new" && mv -T "$root/current.new" "$root/current"
systemctl daemon-reload
systemctl enable --quiet gismap-mcp
systemctl enable --quiet --now gismap-mcp-contracts.timer
systemctl restart gismap-mcp

for _ in $(seq 1 20); do
  curl -fsS "http://127.0.0.1:$port/health" >/dev/null 2>&1 && break
  sleep 1
done
if ! curl -fsS "http://127.0.0.1:$port/health" >/dev/null; then
  echo "deploy: health check failed" >&2
  journalctl -u gismap-mcp -n 40 --no-pager >&2 || true
  if [[ -n "$previous" && "$previous" != "$release" ]]; then
    ln -sfn "$previous" "$root/current.new" && mv -T "$root/current.new" "$root/current"
    systemctl restart gismap-mcp
    die "rolled back to $(basename "$previous")"
  fi
  die "no previous release to roll back to"
fi

echo "$(date -Is) deployed $commit (from $ref)" >> "$root/deployment-history.log"
# Keep the five newest releases, never the live one.
ls -1dt "$root"/releases/*/ | sed 's:/$::' | grep -v "\.tmp$" | grep -vx "$release" | tail -n +5 | xargs -r rm -rf
echo "deploy: live at $commit"
curl -fsS "http://127.0.0.1:$port/ready" || echo "deploy: /ready not ready (gismap.online unreachable?); service is up"
