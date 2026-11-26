# Vérification après déploiement sur le vieux PC

## Préservation

- [ ] VERSION = 5.0.0 ; tous les services habituels et mcp-admin démarrés.
- [ ] Connaissance : retrouver les 78 documents vérifiés, les mêmes passages et la même collection active. Aucun réindexage demandé.
- [ ] Connexion avec le compte propriétaire existant ; comptes/rôles/collections, credential Muse, expiration et délégation inchangés.
- [ ] Zones, humidités évolutives, réservoir et historiques conservés.
- [ ] Tailscale Serve reste « tailnet only » et pointe sur localhost:8091.
- [ ] Muse : deux nouvelles sessions, six outils, lecture des zones réussie sans ressaisie de clé.

## 1. Recherche

- [ ] Rechercher un passage connu. Trois colonnes sur grand écran, deux puis une en réduisant la fenêtre.
- [ ] Titres, plante, extrait lisible, scores disponibles et lien source sur chaque carte.
- [ ] Vérifier une source Markdown avec titre/liste/tableau et ouvrir aussi le PDF original. La structure déjà perdue à l’extraction PDF n’est pas reconstruite artificiellement.

## 2. Telegram

- [ ] /start puis /etat et /plantes.
- [ ] /recherche besoins en eau tomate : passages, scores et source téléchargeable, sans LLM.
- [ ] Tester --plante=tomate ; aucun résultat hors filtre.
- [ ] /orchestration puis /agent besoins en eau tomate : réponse et trace ; en cas d’indisponibilité du fournisseur, message d’erreur explicite.
- [ ] Un message libre, une photo et un vocal Darija fonctionnent comme avant. Les groupes et utilisateurs non propriétaires restent sans accès.
- [ ] /arroser propose seulement ; refuser la proposition pour ce test. Les limites de simulation restent actives.
- [ ] /rapport seulement si l’on souhaite réellement envoyer un email ; vérifier le rapport Gmail et les événements Google Agenda sans dupliquer un arrosage juste pour le test.

## 3–4. Sécurité et pagination

- [ ] Chaque lien du menu mène à sa page ; aucune clé en clair dans la liste des accès.
- [ ] Muse : création/révocation et délégation présentes ; ne pas révoquer l’accès actif pour tester l’affichage.
- [ ] Comptes : création, rôle, activation et collections présents.
- [ ] Documents : 50 par page, page 2 accessible avec le corpus de 78 documents ; filtre maintenu.
- [ ] Journal : 50 par page, filtre opération/acteur maintenu.
- [ ] Diagnostic IA : 50 par page, filtre référence maintenu. Si moins de 51 mesures existent, « Suivante » est désactivé.
- [ ] Dans les outils réseau du navigateur, ces pages utilisent les API paginées ; pas de téléchargement /api/files périodique sur ces routes.

## 5. Images

- [ ] Ajouter JPG, PNG ou WebP à une zone ; voir l’image sur carte, plan visuel et tableau de bord.
- [ ] Remplacer l’image, puis la supprimer à l’enregistrement ; une zone sans image reste normale.
- [ ] Vérifier absence de changement de débit, seuil, mesure ou historique causé par l’image.
- [ ] Un lecteur voit l’image mais ne peut pas la modifier ; un opérateur peut la gérer.
- [ ] Redémarrer admin et le frontend : l’image reste en base ; le corpus Connaissance n’a reçu aucun nouveau document de cette opération.

## Limites de la validation préparatoire

Les tests automatisés utilisent SQLite, Qdrant local et des doubles de services externes. Le build frontend est vérifié. Ils ne remplacent pas ces vérifications sur PostgreSQL/Docker/Tailscale du PC. Aucun email réel, événement Agenda, appel payant Gemini ni action sur votre bot réel n’a été exécuté pendant la préparation.
