#!/usr/bin/env bash
# Pasang versi dari folder ini: ops/deploy.sh [NAMA_VERSI]
# Backup dulu, bangun, jalankan, periksa. Bila tidak sehat, kembali ke versi sebelumnya dengan sendirinya.
source "$(dirname "$0")/lib.sh"
export VERSION=${1:-$(date +%Y%m%d-%H%M%S)}
OLD=$(cat "$STATE/versi" 2>/dev/null || true)
[ "$VERSION" != "$OLD" ] || { echo "Versi $VERSION sudah terpasang"; exit 1; }
dc build migrate web
if [ -n "$OLD" ]; then VERSION=$OLD dc run --rm --no-deps backup bash /backup.sh once; fi
if dc up -d --remove-orphans && healthy; then
  if [ -n "$OLD" ]; then echo "$OLD" > "$STATE/versi-sebelumnya"; fi
  echo "$VERSION" > "$STATE/versi"
  echo "Versi $VERSION terpasang."
  exit
fi
echo "Versi $VERSION tidak sehat."; dc logs --tail 40 migrate api web jobs || true
if [ -n "$OLD" ]; then
  echo "Kembali ke $OLD."; export VERSION=$OLD
  dc up -d --no-deps api jobs web && healthy && echo "Versi $OLD berjalan lagi."
fi
exit 1
