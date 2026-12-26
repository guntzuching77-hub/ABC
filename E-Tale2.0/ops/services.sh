#!/usr/bin/env bash
# Periksa email, WhatsApp, penilaian otomatis, dan media setelah kuncinya diisi:
#   ops/services.sh [--email alamat] [--wa nomor]
source "$(dirname "$0")/lib.sh"
export VERSION=$(cat "$STATE/versi")
dc run --rm --no-deps api python -m scripts.check_services "$@"
