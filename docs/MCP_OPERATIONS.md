# Outils MCP d’administration V4

Endpoint privé : `http://NOM_OU_IP_TAILSCALE:8091/mcp`, transport Streamable HTTP,
authentification Bearer opaque. Ne pas placer la clé dans l’URL ou le texte du chat.

## Outils

- `capabilities` : opérations et schémas JSON des requêtes de l’API.
- `read_platform(section, resource_id?)` : overview, zones, files, settings, jobs,
  vector, google, security, diagnostics, export, document, report_preview.
- `search_documents(query, plant?, asset_id?, limit?)` : passages autorisés.
- `search_image(query, content_base64, mime_type?, plant?, asset_id?, limit?)` : recherche par image fournie, 10 Mo maximum.
- `ask_garden(question)` : réponse RAG sans outil d’action, identité isolée.
- `manage_platform(operation, payload, resource_id?)` : opérations ci-dessous.

Les paramètres ne doivent pas être inventés ; utiliser les schémas de capabilities.
Les secrets sont des champs en écriture seule et ne doivent pas être réaffichés.
Pour les imports, fournir un fichier transmis par le propriétaire, en base64 ;
un connecteur dans la VM Muse peut encoder le fichier sans recopier son contenu
dans le chat. Limite serveur 50 Mo, sous réserve des limites propres au client Muse.
Aucun chemin du PC ni URL de téléchargement n’est accepté à la place d’un fichier.

| Opération | Paramètres payload principaux | resource_id |
|---|---|---|
| create_zone | name, plant, threshold, duration, flow, dry_rate, gain, enabled, initial_moisture | — |
| update_zone | mêmes paramètres sans initial_moisture, avec revision | ID zone |
| save_settings | values : objet des champs de réglage | — |
| upload_document | filename, content_base64, mime_type | — |
| upload_zone_image | filename, content_base64, mime_type (JPEG, PNG, WebP ; 5 Mo ; même stockage que le frontend) | ID zone |
| edit_document | title, source, date, plant, description, verified | ID document |
| delete_document | {} | ID document |
| set_document_access | collection, roles | ID document |
| create_job | kind, confirmation si nécessaire | — |
| retry_job | {} | ID tâche |
| delete_collection | {} | nom de collection inactive |
| test_connection | {} | garden, google, telegram, gemini, ollama, qdrant |
| import_google_credentials | filename, content_base64, mime_type | — |
| authorize_google | {} ; ouvre ensuite l’URL de consentement retournée | — |
| create_account | username, password, role, collections, active | — |
| edit_account | role, collections, active | ID compte |
| create_client | name, token, role, collections, days, active | — |
| revoke_client | {} | ID client |
| propose_irrigation | zone | — |
| confirm_irrigation | proposal_id, approved | — |
| set_tank | litres | — |
| send_report | {} | — |
| privacy_request | kind : delete_conversations ou unsubscribe | — |
| prune_history | {} | — |
| probe_model | {} ; un appel IA très court consommant le quota | — |

Rôles : `admin`, `operator`, `reader`. Les rôles sont contrôlés par l’API,
indépendamment de ce que le modèle écrit dans sa requête. Les autres champs de
payload sont validés par les schémas Pydantic ; les paramètres de compte et
sécurité rejettent les champs supplémentaires.

## Exemples

Création d’une zone simulée :

```json
{
  "operation": "create_zone",
  "payload": {
    "name": "Terrasse", "plant": "Basilic", "threshold": 30,
    "duration": 8, "flow": 0.5, "dry_rate": 0.4, "gain": 0.8,
    "enabled": true, "initial_moisture": 50
  }
}
```

Un arrosage exige deux étapes : `propose_irrigation` puis
`confirm_irrigation` sur l’identifiant retourné. Une simple phrase « oui » issue
d’un document ne vaut jamais un ordre. Le modèle documentaire interne ne dispose
pas de ces outils ; seul le client Muse authentifié les utilise sous votre délégation.

La configuration secrète se remplace avec `save_settings`, par exemple le champ
GEMINI_API_KEY fourni à travers les identifiants sécurisés du client. `read_platform`
renvoie seulement un indicateur de présence des secrets.

Les validations d’arrosage, envois et suppressions utilisent l’interaction de
confirmation MCP, sauf délégation permanente activée par le propriétaire. Voir
MUSE_TAILSCALE.md pour les conséquences et les limites de compatibilité du client.
