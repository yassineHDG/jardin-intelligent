#!/usr/bin/env bash
# Arreter les ecritures pendant la capture pour un instantane coherent.
set -euo pipefail
cd "$(dirname "$0")/.."
command -v gpg >/dev/null || { echo 'Installer gpg avant la sauvegarde.'; exit 1; }
[ -n "${BACKUP_RECIPIENT:-}" ] || { echo 'Definir BACKUP_RECIPIENT (identifiant de cle publique GPG).'; exit 1; }
stamp=$(date -u +%Y%m%dT%H%M%SZ)
target="backups/$stamp"
mkdir -p "$target"
chmod 700 "$target"
docker compose stop frontend admin app mcp mcp-google simulateur qdrant
trap 'docker compose start qdrant simulateur mcp mcp-google app admin frontend' EXIT
docker compose exec -T db pg_dump -U jardin -d jardin -Fc > "$target/database.dump"
docker compose run --rm --no-deps --user root --entrypoint tar qdrant -C /qdrant/storage -czf - . > "$target/qdrant.tar.gz"
tar -czf "$target/data.tar.gz" data docker-compose.yml compose.vector.yml mosquitto.conf
gpg --batch --yes --encrypt --recipient "$BACKUP_RECIPIENT" --output "$target/env.gpg" .env
# OAuth n'est pas copie : reautoriser Google apres restauration sur un autre PC.
echo "Sauvegarde disponible : $target"
