#!/usr/bin/env bash
# Kembali ke versi sebelumnya: ops/rollback.sh
# Database tidak diubah: tabel dan kolom baru tetap ada, dan kode lama mengabaikannya.
# Bila datanya juga harus kembali, lanjutkan dengan ops/restore.sh (data setelah backup itu hilang).
source "$(dirname "$0")/lib.sh"
OLD=$(cat "$STATE/versi-sebelumnya" 2>/dev/null) || { echo "Tidak ada versi sebelumnya"; exit 1; }
NOW=$(cat "$STATE/versi"); export VERSION=$OLD
dc up -d --no-deps api jobs web && healthy
echo "$OLD" > "$STATE/versi"; echo "$NOW" > "$STATE/versi-sebelumnya"
echo "Versi $OLD berjalan. Untuk maju lagi: ops/rollback.sh"
