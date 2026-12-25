#!/usr/bin/env bash
# Periksa atau pulihkan backup.
#   ops/restore.sh uji FILE.dump       pulihkan ke database percobaan, hitung isinya, lalu hapus percobaannya
#   ops/restore.sh pulihkan FILE.dump  GANTI database yang sedang dipakai (meminta konfirmasi; dibackup dulu)
source "$(dirname "$0")/lib.sh"
export VERSION=$(cat "$STATE/versi")
MODE=${1:-}; FILE=$(basename "${2:-}")
[[ $MODE =~ ^(uji|pulihkan)$ && -n $FILE ]] || { sed -n '2,5p' "$0"; exit 1; }
run() { dc exec -T backup "$@"; }
run test -f "/backups/$FILE" || { echo "Tidak ada $FILE di folder backup"; exit 1; }
COUNT="SELECT 'sekolah', count(*) FROM schools UNION ALL SELECT 'user', count(*) FROM users UNION ALL SELECT 'log', count(*) FROM audit_logs UNION ALL SELECT 'assessment', count(*) FROM attempts"
run dropdb --if-exists etale_uji
run createdb etale_uji
run pg_restore --no-owner --exit-on-error -d etale_uji "/backups/$FILE"
echo "Isi backup:"; run psql -d etale_uji -Atc "$COUNT"
if [ "$MODE" = uji ]; then run dropdb etale_uji; echo "Backup bisa dipulihkan."; exit; fi
echo "Isi sekarang:"; run psql -d etale -Atc "$COUNT"
read -rp "Ketik PULIHKAN untuk mengganti isi sekarang: " OK
[ "$OK" = PULIHKAN ] || { run dropdb etale_uji; echo "Dibatalkan."; exit 1; }
run bash /backup.sh once
dc stop api jobs
SIMPAN="etale_sebelum_$(date +%Y%m%d%H%M%S)"
run psql -d postgres -v ON_ERROR_STOP=1 -c "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname IN ('etale', 'etale_uji')" \
  -c "ALTER DATABASE etale RENAME TO $SIMPAN" -c "ALTER DATABASE etale_uji RENAME TO etale"
dc up -d migrate api jobs && healthy
echo "Selesai. Database lama masih disimpan dengan nama $SIMPAN."
