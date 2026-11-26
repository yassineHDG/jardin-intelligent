#!/usr/bin/env bash
# Restauration explicite sur volumes existants : lire docs/EXPLOITATION.md d'abord.
set -euo pipefail
cd "$(dirname "$0")/.."
[ "${CONFIRM_RESTORE:-}" = 'YES' ] || { echo 'Cette operation remplace les donnees. Definir CONFIRM_RESTORE=YES.'; exit 1; }
snapshot=${1:?Indiquer le dossier backups/DATE}
[ -f "$snapshot/database.dump" ] && [ -f "$snapshot/qdrant.tar.gz" ]
docker compose stop frontend admin app mcp mcp-google simulateur qdrant
docker compose exec -T db pg_restore -U jardin -d jardin --clean --if-exists < "$snapshot/database.dump"
docker compose run --rm --no-deps --user root --entrypoint sh qdrant -c 'find /qdrant/storage -mindepth 1 -maxdepth 1 -exec rm -rf -- {} +'
docker compose run --rm --no-deps --user root --entrypoint tar qdrant -C /qdrant/storage -xzf - < "$snapshot/qdrant.tar.gz"
tar -xzf "$snapshot/data.tar.gz"
docker compose start qdrant simulateur mcp mcp-google app admin frontend
echo 'Restauration terminee. Verifier /etat et reautoriser Google si necessaire.'
