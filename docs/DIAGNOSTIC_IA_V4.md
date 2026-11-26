# Délais Telegram / Gemini : constat et diagnostic

## Cause applicative identifiée dans la V3

Le client Gemini utilisait `timeout=min(30000, budget*1000)` : même avec 75 s de
budget total, **chaque requête était interrompue à 30 s**. Le wrapper pouvait
recommencer la requête après timeout, ce qui augmentait l’attente sans laisser
finir une génération nécessitant plus de 30 s. Ce réglage est corrigé dans la V4.

L’erreur « Le service a dépassé le délai » signifie qu’une limite de temps a été
atteinte ; elle ne prouve pas seule une panne de Gemini. La cause de la référence
`c22e86fe1d` n’a pas été vérifiée sur votre installation : ses journaux ne sont pas
présents dans la livraison ni dans l’environnement de préparation.

## Autres facteurs possibles et mesures apportées

- La recherche BM25/vecteurs/reranking précède le modèle : ses temps sont enregistrés
  séparément. Une seule recherche lourde est exécutée à la fois par processus ;
  la saturation est signalée après cinq secondes d’attente.
- Les premiers chargements des modèles CPU et les limites RAM/CPU du vieux PC
  peuvent augmenter les délais ; les modèles restent mis en cache par processus.
- L’historique est borné à 300 caractères de question et 700 de réponse par tour.
  Le contexte documentaire par défaut est réduit ; les réglages existants restent
  conservés.
- Gemini 3 utilise un niveau de raisonnement faible quand ce réglage est pris en
  charge. Les paramètres de température personnalisée ne sont plus envoyés à ces
  modèles. Le mode `auto` laisse le fournisseur choisir.
- Telegram traite jusqu’à quatre mises à jour en concurrence ; les contrôles SQL
  d’arrosage restent transactionnels. Un traitement IA ne bloque plus à lui seul
  tous les autres messages.
- La génération Gemini est diffusée dans un aperçu provisoire, puis remplacée par
  la réponse finale sourcée. L’aperçu ne doit pas être interprété comme définitif.
- Le test « fournisseur sans RAG » aide à distinguer lenteur réseau/modèle et lenteur
  de recherche. Il consomme votre quota.

## Retrouver une référence V3

Depuis votre installation :

```powershell
python scripts/diagnose_ai.py --reference c22e86fe1d --hours 168
```

Le script n’imprime que les lignes techniques correspondant à cette référence.
S’il n’y a plus de logs conservés, reproduire une question et utiliser la nouvelle
référence dans **Diagnostic IA**. Comparer les étapes recherche et texte, le statut,
la durée et le nombre d’essais. Aucun contenu de prompt, clé ni audio n’est stocké
dans les mesures techniques.

## Interprétation

| Observation | Vérification suivante |
|---|---|
| Recherche longue, appel court rapide | Modèles CPU, reranker, charge Docker, corpus |
| Appel court lent aussi | Modèle actif, connexion depuis le conteneur, proxy/CA, disponibilité fournisseur |
| Erreur 429 | Quota et limites du compte |
| Erreur 503 | Indisponibilité temporaire, reprises bornées |
| Erreur 401/403 | Identifiants et permissions |
| Erreur 404 | Modèle disponible pour ce compte |
| Timeout sans code HTTP | Délai local/réseau ; ne pas conclure automatiquement à un 504 fournisseur |
| Échec de certificat | Autorité racine du réseau, sans désactiver TLS |

La V4 reste compatible avec Ollama pour le texte, sans changer automatiquement
votre fournisseur. Son mode texte n’utilise pas encore l’aperçu progressif Gemini.
Aucune durée de réponse réelle n’est garantie sans mesures sur votre PC et votre compte.

Références :
- https://ai.google.dev/gemini-api/docs/troubleshooting
- https://ai.google.dev/gemini-api/docs/thinking
- https://googleapis.github.io/python-genai/genai.html
