# Performance et microservices
RAG, LLM et agent sont internes au reseau Compose. Le token interne est obligatoire;
aucun port nouveau n'est publie. RAG charge les modeles au demarrage et centralise
le cache. La generation est progressive, les appels sont bornes, et le circuit
breaker ouvre 30 secondes apres deux echecs consecutifs par operation/modele.
Les extraits sources sont restitues en cas d'echec de generation.
Mesures dans service_metrics: rag_* (incluant fusion), llm_first_token,
agent_total, telegram_agent, telegram_send_text et echecs d'appels fournisseur.
Parametres actifs: candidats 15, contexte 8000, sortie 1024, thinking low.
Sauvegardes sources: backups/perf-20261223-183823.
Anciennes images: jardin-intelligent-admin:pre-perf et jardin-intelligent-app:pre-perf.
Pour un retour arriere: restaurer uniquement les fichiers sauvegardes,
supprimer les nouveaux modules app/services.py et common/service_client.py,
retagger les images pre-perf en latest, puis docker compose up -d --no-build admin app
et docker compose restart frontend. Arreter ensuite les services rag llm agent
(si encore presents). Restaurer les reglages precedents via Configuration:
30 candidats, auto, contexte 16000, sortie 2048. Ne jamais supprimer les volumes.
