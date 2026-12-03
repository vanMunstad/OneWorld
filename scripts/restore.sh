#!/usr/bin/env bash
# Herstel naar een (lege of te overschrijven) database en controleer tellingen.
# Gebruik: scripts/restore.sh <backupmap> [DOEL_DATABASE_URL]
set -euo pipefail
SRC="$1"
URL="${2:-${DATABASE_URL:-postgresql://boer@localhost:55432/boerderijbrein}}"
RAW="${RAW_DIR:-$(cd "$(dirname "$0")/.." && pwd)/.data/raw}"
(cd "$SRC" && sha256sum -c SHA256SUMS)
psql "$URL" -qc "DROP SCHEMA public CASCADE; CREATE SCHEMA public;"
pg_restore --no-owner --dbname "$URL" "$SRC/db.dump"
if [ -f "$SRC/raw.tgz" ]; then mkdir -p "$RAW" && tar -C "$RAW" -xzf "$SRC/raw.tgz"; fi
psql "$URL" -tAc "SELECT 'dieren=' || count(*) FROM animal UNION ALL SELECT 'waarnemingen=' || count(*) FROM observation UNION ALL SELECT 'taken=' || count(*) FROM task UNION ALL SELECT 'uitkomsten=' || count(*) FROM outcome UNION ALL SELECT 'signalen=' || count(*) FROM signal" > /tmp/nb-restore-tellingen.txt
if diff -u "$SRC/tellingen.txt" /tmp/nb-restore-tellingen.txt; then echo "HERSTEL OK: tellingen gelijk"; else echo "HERSTEL AFWIJKEND"; exit 1; fi
