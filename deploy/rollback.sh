#!/usr/bin/env bash
# Point /opt/gismap-mcp/current at the previous release and restart. GISMap SI is untouched.
#   sudo deploy/rollback.sh [release-commit]
set -Eeuo pipefail
root=/opt/gismap-mcp
[[ $EUID -eq 0 ]] || { echo "run with sudo" >&2; exit 1; }
current="$(readlink -f "$root/current")"
if [[ -n "${1:-}" ]]; then
  target="$root/releases/$1"
else
  target="$(ls -1dt "$root"/releases/*/ | grep -v "\.tmp/$" | sed 's:/$::' | grep -vx "$current" | head -1)"
fi
[[ -d "$target" ]] || { echo "rollback: no release '$target'" >&2; exit 1; }
ln -sfn "$target" "$root/current.new" && mv -T "$root/current.new" "$root/current"
systemctl restart gismap-mcp
sleep 2
curl -fsS http://127.0.0.1:8095/health && echo
echo "$(date -Is) rolled back to $(basename "$target")" >> "$root/deployment-history.log"
