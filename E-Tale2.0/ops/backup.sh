#!/usr/bin/env bash
# SEC-06, HRD-02: backup database dan media ke /backups. Tanpa argumen: tiap 24 jam. "once": satu kali.
# Gagal (misalnya database belum siap): dicoba lagi tiap 5 menit, tidak menunggu besok.
set -uo pipefail
KEEP=${BACKUP_KEEP_DAYS:-14}

backup() {
  local f="/backups/etale-$(date +%Y%m%d-%H%M%S).dump"
  pg_isready -q || { echo "backup: database belum siap"; return 1; }
  if ! pg_dump -Fc -f "$f.tmp" || ! pg_restore -l "$f.tmp" > /dev/null; then
    rm -f "$f.tmp"; echo "backup GAGAL"; return 1
  fi
  mv "$f.tmp" "$f"
  if [ -d /data/media ]; then
    mkdir -p /backups/media && cp -ru /data/media/. /backups/media/ || { echo "backup media GAGAL"; return 1; }
  fi
  find /backups -maxdepth 1 -name 'etale-*.dump' -mtime +"$KEEP" -delete
  date +%s > /backups/terakhir-berhasil
  echo "backup: $f"
}

if [ "${1:-}" = once ]; then backup; exit; fi
while true; do
  if backup; then sleep 86400; else sleep 300; fi
done
