#!/usr/bin/env bash
# Back-up van database (pg_dump, custom formaat) én ruwe aanleveringen. Gebruik: scripts/backup.sh [doelmap]
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
URL="${DATABASE_URL:-postgresql://boer@localhost:55432/boerderijbrein}"
RAW="${RAW_DIR:-$ROOT/.data/raw}"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
OUT="${1:-$ROOT/backups}/$STAMP"
mkdir -p "$OUT"
pg_dump --format=custom --no-owner --file "$OUT/db.dump" "$URL"
[ -d "$RAW" ] && tar -C "$RAW" -czf "$OUT/raw.tgz" . || echo "geen ruwe map"
psql "$URL" -tAc "SELECT 'dieren=' || count(*) FROM animal UNION ALL SELECT 'waarnemingen=' || count(*) FROM observation UNION ALL SELECT 'taken=' || count(*) FROM task UNION ALL SELECT 'uitkomsten=' || count(*) FROM outcome UNION ALL SELECT 'signalen=' || count(*) FROM signal" > "$OUT/tellingen.txt"
(cd "$OUT" && sha256sum db.dump raw.tgz tellingen.txt > SHA256SUMS 2>/dev/null || sha256sum db.dump tellingen.txt > SHA256SUMS)
echo "$OUT"
