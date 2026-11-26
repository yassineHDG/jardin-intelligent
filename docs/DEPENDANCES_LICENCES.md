# Inventaire des dépendances et licences

Versions de la préparation. Les dépendances conservent leurs avis de licence ; vérifier les termes applicables avant redistribution publique. Le robot est un fichier fourni par le propriétaire. Les nouvelles textures sont procédurales, sans photo ou police téléchargée.

## Python

| Paquet | Version | Licence déclarée |
|---|---|---|
| SQLAlchemy | 2.1.8 | MIT |
| psycopg | 3.3.8 | LGPL-3.0-only |
| httpx | 0.28.1 | BSD-3-Clause |
| paho-mqtt | 2.2.0 | EPL-2.0 OR BSD-3-Clause |
| fastmcp | 2.14.7 | Apache-2.0 |
| langgraph | 1.2.20 | MIT |
| python-telegram-bot | 22.8 | LGPL-3.0-only |
| google-genai | 2.34.0 | Apache-2.0 |
| qdrant-client | 1.15.1 | Apache-2.0 |
| pypdf | 7.0.1 | BSD-3-Clause |
| PyYAML | 6.0.3 | MIT |
| google-api-python-client | 2.202.0 | Apache 2.0 |
| google-auth-oauthlib | 1.5.0 | Apache 2.0 |
| fastapi | 0.162.4 | MIT |
| uvicorn | 0.54.0 | BSD-3-Clause |
| python-multipart | 0.0.33 | Apache-2.0 |
| cryptography | 50.0.2 | Apache-2.0 OR BSD-3-Clause |
| Pillow | 12.3.0 | MIT-CMU |
| markdown-it-py | 3.0.0 | MIT License |

## Frontend

| Paquet | Version | Licence déclarée |
|---|---|---|
| dompurify | 3.3.0 | (MPL-2.0 OR Apache-2.0) |
| lucide-vue-next | 0.468.0 | ISC |
| marked | 15.0.12 | MIT |
| vue | 3.5.45 | MIT |

## Permissions et échanges

| Composant | Accès nécessaire |
|---|---|
| Gemini / Ollama | Questions et contexte autorisé ; média si demandé |
| Google OAuth | Envoi Gmail et événements sur les agendas possédés ; aucune lecture de la boîte mail |
| Telegram | Messages du propriétaire et réponses |
| Muse | Opérations autorisées par son rôle ; réseau Tailscale et justificatif dédiés |
| Qdrant / PostgreSQL | Réseau interne Docker ; pas de port public publié |
| Modèles Hugging Face | Téléchargement au premier usage, trust_remote_code=False |

Cet inventaire et la revue des usages ne constituent pas un scan de vulnérabilités des dépendances transitives. Aucun rapport CVE fictif n’est annoncé. Aucun SDK publicitaire, pixel de suivi ou outil de mesure d’audience n’est ajouté.
