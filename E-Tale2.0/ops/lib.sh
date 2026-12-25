# Dipakai skrip lain di folder ini.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
[ -f .env.production ] || { echo "Buat .env.production dulu (contoh: ops/env.production.example)"; exit 1; }
STATE=ops/.state; mkdir -p "$STATE"
dc() { docker compose --env-file .env.production -f docker-compose.prod.yml "$@"; }
setting() { sed -n "s/^$1=//p" .env.production | tail -1; }
healthy() {  # tunggu api, web, dan jobs sehat, paling lama 4 menit
  local n s
  for n in $(seq 48); do
    s=$(dc ps --format '{{.Service}} {{.Health}}')
    if [ "$(grep -cE '^(api|web|jobs) healthy$' <<< "$s")" = 3 ]; then return 0; fi
    sleep 5
  done
  dc ps; return 1
}
