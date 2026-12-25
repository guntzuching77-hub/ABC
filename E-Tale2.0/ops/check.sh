#!/usr/bin/env bash
# Pemantauan. Pasang di cron tiap 5 menit:  */5 * * * * /srv/etale/E-Tale2.0/ops/check.sh
# Mengirim pesan ke ALERT_WEBHOOK hanya saat keadaan berubah. Hasil tiap pemeriksaan dicatat untuk menghitung uptime.
source "$(dirname "$0")/lib.sh"
export VERSION=$(cat "$STATE/versi")
DOMAIN=$(setting DOMAIN); HOOK=$(setting ALERT_WEBHOOK); DIR=$(setting BACKUP_DIR); DIR=${DIR:-./backups}
bad=()
curl -fsS -m 15 "https://$DOMAIN/api/health" > /dev/null 2>&1 || bad+=("API tidak menjawab")
curl -fsS -m 15 -o /dev/null "https://$DOMAIN/login" 2>/dev/null || bad+=("web tidak menjawab")
up=1; [ ${#bad[@]} = 0 ] || up=0
dc ps --format '{{.Service}} {{.Health}}' | grep -q '^jobs healthy$' || bad+=("pekerjaan latar belakang berhenti")
last=$(cat "$DIR/terakhir-berhasil" 2>/dev/null || echo 0)
[ $(( $(date +%s) - last )) -lt 100000 ] || bad+=("backup terakhir lebih dari 27 jam lalu")
used=$(df --output=pcent . | tail -1 | tr -dc 0-9)
[ "$used" -lt 85 ] || bad+=("disk terisi $used%")
if ! echo | timeout 15 openssl s_client -servername "$DOMAIN" -connect "$DOMAIN:443" 2>/dev/null | openssl x509 -checkend 864000 -noout > /dev/null 2>&1; then
  bad+=("sertifikat HTTPS berakhir kurang dari 10 hari atau tidak terbaca")
fi
echo "$(date +%F) $up" >> "$STATE/uptime"
month=$(date +%Y-%m)
awk -v m="$month" 'index($1, m) == 1 { n++; u += $2 } END { if (n) printf "uptime %s: %.2f%% dari %d pemeriksaan (target 99,5%%)\n", m, 100 * u / n, n }' "$STATE/uptime"
now=$(IFS=';'; echo "${bad[*]:-baik}"); before=$(cat "$STATE/keadaan" 2>/dev/null || echo baik)
echo "$now"
if [ "$now" != "$before" ]; then
  echo "$now" > "$STATE/keadaan"
  if [ -n "$HOOK" ]; then curl -fsS -m 15 -H 'Content-Type: application/json' -d "{\"text\": \"E-TALE $DOMAIN: $now\"}" "$HOOK" > /dev/null || true; fi
fi
[ "$now" = baik ]
