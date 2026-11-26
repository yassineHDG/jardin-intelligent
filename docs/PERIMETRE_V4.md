# Périmètre livré et points des captures

## Sécurité et gouvernance

| Fonction | Livraison |
|---|---|
| Authentification | Compte propriétaire préservé, comptes nommés, clients MCP Bearer révocables et expirables |
| Autorisation / RBAC | Admin, opérateur, lecteur ; contrôles serveur à chaque requête |
| Contrôle documentaire | Collections + rôles, filtrage avant BM25/vecteurs et contrôle au téléchargement |
| Prompt injection | Modèle RAG sans outil d’action, données non fiables explicites, arguments API validés, confirmation MCP ou délégation du propriétaire |
| Journalisation minimale | Sujet, route/opération, date, résultat ; sans requête complète, audio, mot de passe ou clé dans les nouveaux journaux techniques |
| Secrets | Chiffrement des réglages, empreinte des justificatifs clients, remplacement sans relecture, validation d’erreur sans valeur d’entrée |

L’administrateur accède à tous les documents. Le rôle seul ne permet pas à un
lecteur de dépasser ses collections autorisées. Les réponses d’historique ne sont
pas réinjectées pour les comptes délégués ; leurs exports masquent les anciennes
réponses afin de ne pas restituer une source dont l’accès a changé. Les requêtes
en cours peuvent terminer après une révocation ; les nouveaux appels sont refusés.

La protection contre les injections est une combinaison de contrôles, pas une
immunité du modèle. Un Muse administrateur auquel vous accordez une délégation
permanente reste un agent privilégié : il peut modifier les destinations des
rapports, envoyer des emails et supprimer des documents. Le périmètre réseau et
les rôles demeurent contrôlés ; les protections du simulateur restent obligatoires.

## Les 20 points de transparence et protection

| Nº | Point | État dans l’installation privée |
|---|---|---|
| 1 | Privacy policy | Page Confidentialité : données et destinataires réels |
| 2 | Terms of service | Conditions de l’installation et limites de simulation |
| 3 | Refund policy | Non applicable : aucun paiement collecté ; à établir avant offre payante |
| 4 | Cookie policy | Cookie de session nécessaire et préférence locale décrits |
| 5 | Cookie banner | Aucun traceur facultatif ajouté ; consentement à prévoir si cela change |
| 6 | Form consents | Délégation sensible explicite, autorisations Google existantes, actions destructrices expliquées |
| 7 | No useless data | Mesures techniques sans prompts ; conservation configurable ; pas de télémétrie ajoutée |
| 8 | Third-party SDKs | Inventaire des dépendances, licences déclarées et accès ; voir DEPENDANCES_LICENCES.md |
| 9 | No dark patterns | Libellés explicites, annulation et révocation disponibles |
| 10 | No hidden fees | Aucun paiement app ; test IA signalé comme consommant le quota fournisseur |
| 11 | No fake reviews | Aucun avis ou témoignage inventé |
| 12 | No unsupported claims | Simulation identifiée, références et incertitudes ; limites de vérification publiées |
| 13 | Alt text | Robot avec description, textures décoratives masquées aux lecteurs d’écran |
| 14 | Contrast | Texte secondaire, boutons, placeholders et badges renforcés ; email clair/sombre |
| 15 | Keyboard | Contrôles HTML natifs, focus visibles et navigation latérale défilante |
| 16 | Business details | Installation privée, sans identité commerciale inventée ; coordonnées à renseigner avant ouverture publique |
| 17 | Age consent | Pas d’inscription publique pour enfants ; parcours spécifique à définir si ce public est ciblé |
| 18 | Unsubscribe | Préférences et lien signé du mail, confirmation POST, annulation des rapports automatiques encore en attente |
| 19 | Licenses | Inventaire des licences déclarées ; robot fourni par le propriétaire, nouvelles textures CSS |
| 20 | Deletion request | Export/suppression des conversations de l’identité ; documents supprimables par admin ; sauvegardes conservées séparément |

Ce périmètre n’introduit pas un service marchand ni une inscription destinée aux
enfants. Les points conditionnels ne sont pas présentés comme de fausses fonctions
commerciales ou comme une certification de conformité.

## Les 22 pistes visuelles

La page Apparence contient les 22 choix de la capture : Thermal gradients, Fluted
glass, Water caustics, Halftone, Monochrome landscapes, Blueprint grids, Felt
texture, Dithered images, Grainy gradients, Paper texture, Topographic lines, Grass
texture, Noise texture, Impressionist paintings, Dot matrix, Cloudy sky, Pixel
mosaic, Blurred photos, Stippled gradients, Lens distortion, ASCII art, Iridescent 3D.

Il s’agit d’interprétations procédurales en CSS et d’une console décorative, sans
importer des photographies ou des œuvres tierces. La sélection agit sur les surfaces
décoratives du bandeau, pas sur le fond des formulaires. Les textures nécessitant
normalement une photo ou un rendu 3D sont évocatrices, sans prétendre fournir une
simulation physique ou un moteur 3D. Les effets peuvent être réduits et les
préférences sont conservées dans ce navigateur uniquement.

## Rapport Gmail

Mise en page fluide de largeur maximale 680 px, faible marge sur téléphone,
indicateurs prioritaires, robot intégré, texte alternatif, corps texte de secours,
CSS pour clair/sombre et lien de désabonnement. Les moteurs de messagerie peuvent
modifier les couleurs ; vérifier Gmail et Apple Mail sur les appareils réels.

## Fiabilité IA

Le plafond de 30 s de la V3 est retiré. Le budget configuré s’applique au SDK, les
timeouts ne sont pas redémarrés, la recherche est bornée en concurrence, la réponse
Gemini est progressive et les mesures sont disponibles dans Diagnostic IA. Le cas
c22e86fe1d exige les journaux de l’installation pour une attribution certaine.
