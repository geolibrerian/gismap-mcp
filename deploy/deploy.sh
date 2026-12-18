#!/usr/bin/env bash
# Build-on-the-VM deployment for the GISMap Online MCP server, in the style of
# GISMap SI's deploy-vm but in its own Compose project (gismap-mcp).
#
#   sudo deploy.sh [git-ref]      # default origin/main: build gismap-mcp:portal-<commit>, swap, check
#   sudo deploy.sh rollback       # go back to the tag deployed before the current one
#   sudo deploy.sh status
#
# Install a copy rather than running it from the checkout it updates:
#   sudo install -m 0755 /opt/gismap-mcp/source/deploy/deploy.sh /opt/gismap-mcp/bin/deploy.sh
#
# Touches nothing of GISMap SI: no SI container, compose file, network or volume.
set -Eeuo pipefail

root="${GISMAP_MCP_ROOT:-/opt/gismap-mcp}"
source_dir="$root/source"
compose_file="$root/compose.yaml"
env_file="$root/.env"
history="$root/deployment-history.log"
health_url="http://127.0.0.1:8095/health"
port=8095

die() { echo "deploy: $*" >&2; exit 1; }
say() { echo "deploy: $*"; }
[[ $EUID -eq 0 ]] || die "run with sudo"
command -v docker >/dev/null || die "docker not found"
docker compose version >/dev/null 2>&1 || die "docker compose plugin not found"

compose() { docker compose --project-directory "$root" -f "$compose_file" "$@"; }
current_tag() { sed -n 's/^GISMAP_MCP_TAG=//p' "$env_file" 2>/dev/null || true; }

wait_healthy() {
  local expected="$1"
  for _ in $(seq 1 30); do
    if curl -fsS --max-time 3 "$health_url" >/dev/null 2>&1 &&
       [[ "$(docker inspect -f '{{.Config.Image}}' gismap-mcp 2>/dev/null)" == "gismap-mcp:$expected" ]]; then
      return 0
    fi
    sleep 1
  done
  return 1
}

# Switch the running container to an already built tag; restore the previous one on failure.
switch_to() {
  local tag="$1" previous; previous="$(current_tag)"
  docker image inspect "gismap-mcp:$tag" >/dev/null 2>&1 || die "no image gismap-mcp:$tag"
  [[ -f "$env_file" ]] && cp "$env_file" "$env_file.bak"
  [[ -f "$compose_file" ]] && cp "$compose_file" "$compose_file.bak"
  cp "$build_compose" "$compose_file"
  printf 'GISMAP_MCP_TAG=%s\n' "$tag" > "$env_file"
  compose up -d --remove-orphans
  if wait_healthy "$tag"; then
    echo "$(date -Is) $tag ${2:-}" >> "$history"
    say "live at gismap-mcp:$tag"
    curl -fsS --max-time 15 http://127.0.0.1:8095/ready && echo || say "/ready not ready (gismap.online unreachable?); service is up"
    return 0
  fi
  echo "deploy: gismap-mcp:$tag failed its health check" >&2
  docker logs --tail 40 gismap-mcp >&2 || true
  if [[ -n "$previous" && "$previous" != "$tag" && -f "$env_file.bak" ]]; then
    mv "$env_file.bak" "$env_file"; [[ -f "$compose_file.bak" ]] && mv "$compose_file.bak" "$compose_file"
    compose up -d --remove-orphans
    wait_healthy "$previous" && die "restored gismap-mcp:$previous" || die "restore of $previous also failed"
  fi
  die "no previous tag to restore"
}

case "${1:-origin/main}" in
  status)
    say "tag: $(current_tag)"; compose ps; tail -n 5 "$history" 2>/dev/null || true; exit 0 ;;
  rollback)
    now="$(current_tag)"
    target="$(awk '{print $2}' "$history" 2>/dev/null | grep -vx "$now" | tail -n 1)"
    [[ -n "$target" ]] || die "no earlier deployment in $history"
    build_compose="$compose_file.bak"; [[ -f "$build_compose" ]] || build_compose="$compose_file"
    tmp_compose="$(mktemp)"; cp "$build_compose" "$tmp_compose"; build_compose="$tmp_compose"
    switch_to "$target" "(rollback)"; rm -f "$tmp_compose"; exit 0 ;;
esac
ref="${1:-origin/main}"

# Refuse to start if something other than our container holds the port.
if ss -Hltn "sport = :$port" | grep -q . && ! docker ps -q --filter name='^gismap-mcp$' | grep -q .; then
  die "port $port is in use by another process"
fi

install -d -m 0755 "$root" "$root/bin"
install -d -m 0750 "$root/config"
[[ -f "$root/config/mcp.env" ]] || install -m 0640 /dev/null "$root/config/mcp.env"
[[ -d "$source_dir/.git" ]] || die "clone the repository to $source_dir first (see docs/deploy-si-vm.md)"

git -C "$source_dir" fetch --quiet --tags origin
commit="$(git -C "$source_dir" rev-parse --short=7 "$ref^{commit}")"
tag="portal-$commit"

# Build from exactly that commit, not the checkout's working tree.
ctx="$(mktemp -d)"; trap 'rm -rf "$ctx"' EXIT
git -C "$source_dir" archive "$commit" | tar -x -C "$ctx"
if docker image inspect "gismap-mcp:$tag" >/dev/null 2>&1; then
  say "image gismap-mcp:$tag already built"
else
  say "building gismap-mcp:$tag"
  docker build --quiet --label "org.opencontainers.image.revision=$commit" -t "gismap-mcp:$tag" "$ctx" >/dev/null
fi
build_compose="$ctx/deploy/compose.yaml"
switch_to "$tag" "(from $ref)"

# Hourly drift check, run inside the live container.
for unit in gismap-mcp-contracts.service gismap-mcp-contracts.timer; do
  install -m 0644 "$ctx/deploy/$unit" "/etc/systemd/system/$unit"
done
install -m 0755 "$ctx/deploy/deploy.sh" "$root/bin/deploy.sh"
systemctl daemon-reload
systemctl enable --quiet --now gismap-mcp-contracts.timer

# Keep the three newest images, never the live one.
docker image ls gismap-mcp --format '{{.Tag}}' | grep -vx "$tag" | tail -n +3 \
  | xargs -r -I{} docker image rm "gismap-mcp:{}" >/dev/null 2>&1 || true
