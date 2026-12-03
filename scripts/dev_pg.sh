#!/usr/bin/env bash
# Start een lokale PostgreSQL-ontwikkelcluster zonder Docker (in .data/pg).
# Gebruik: scripts/dev_pg.sh start|stop|status
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PGBIN="${PGBIN:-$(ls -d /usr/lib/postgresql/*/bin 2>/dev/null | sort -V | tail -1)}"
DATA="$ROOT/.data/pg"
PORT="${PGPORT:-55432}"
RUNAS=""
if [ "$(id -u)" = "0" ]; then
  id postgres >/dev/null 2>&1 || useradd -r -m postgres
  RUNAS="runuser -u postgres --"
fi
case "${1:-start}" in
  start)
    mkdir -p "$DATA"; [ -n "$RUNAS" ] && chown -R postgres "$ROOT/.data"
    if [ -n "$RUNAS" ] && ! $RUNAS test -w "$DATA"; then
      echo "FOUT: gebruiker 'postgres' kan $DATA niet bereiken (een bovenliggende map is afgeschermd)." >&2
      echo "Zet de repository op een voor 'postgres' toegankelijke plek of gebruik een eigen DATABASE_URL." >&2
      exit 1
    fi
    if [ ! -f "$DATA/PG_VERSION" ]; then
      $RUNAS "$PGBIN/initdb" -D "$DATA" -U boer --auth=trust -E UTF8 --locale=C.UTF-8 >/dev/null
    fi
    if ! $RUNAS "$PGBIN/pg_ctl" -D "$DATA" status >/dev/null 2>&1; then
      $RUNAS "$PGBIN/pg_ctl" -D "$DATA" -o "-p $PORT -k /tmp -c listen_addresses=localhost" -l "$DATA/../pg.log" start >/dev/null
    fi
    for i in $(seq 1 30); do "$PGBIN/pg_isready" -h localhost -p "$PORT" >/dev/null 2>&1 && break; sleep 0.5; done
    for db in boerderijbrein boerderijbrein_test; do
      psql -h localhost -p "$PORT" -U boer -d postgres -tAc "SELECT 1 FROM pg_database WHERE datname='$db'" | grep -q 1 \
        || psql -h localhost -p "$PORT" -U boer -d postgres -qc "CREATE DATABASE $db"
    done
    echo "PostgreSQL draait: postgresql://boer@localhost:$PORT/boerderijbrein";;
  stop) $RUNAS "$PGBIN/pg_ctl" -D "$DATA" stop -m fast;;
  status) $RUNAS "$PGBIN/pg_ctl" -D "$DATA" status;;
esac
