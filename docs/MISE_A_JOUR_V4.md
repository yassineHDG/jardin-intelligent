# Installation de Jardin Studio 4.0

## Mise à jour de votre installation V3

1. Gardez votre dossier actuel et extrayez la livraison V4 **dans un autre dossier**.
2. Démarrez Docker Desktop.
3. Depuis le nouveau dossier de livraison, lancez :

```powershell
python scripts/update_v4.py "C:\CHEMIN\VERS\VOTRE\jardin-intelligent"
```

Le chemin final est celui de l’installation actuelle contenant `.env`, `data`,
`secrets` et `docker-compose.yml`. Le script sauvegarde PostgreSQL, Qdrant, données,
jetons Google, configuration et code V3 sous `backups/avant-v4-…`, puis copie le
nouveau code et reconstruit **dans le dossier d’origine**. Il préserve `.env`,
SETTINGS_KEY, les volumes et les données. Cette sauvegarde contient des secrets :
conservez-la dans un emplacement privé. Vérifiez l’espace disque disponible.

La migration ajoute comptes, clients et mesures techniques ainsi que des colonnes
aux sessions et documents. Votre mot de passe propriétaire reste valide. Les
sessions V3 existantes sont migrées en sessions du propriétaire. Tous les documents
existants appartiennent initialement à `general` et restent accessibles aux rôles
auxquels vous autorisez cette collection. Le propriétaire administrateur garde
l’accès à toutes les collections.

Ne pas utiliser `docker compose down -v`. Ne pas changer de nom de projet Compose
ou déplacer l’installation pour la mise à jour. Les anciennes sauvegardes restent
conservées. Les scripts Docker de sauvegarde/migration nécessitent une recette sur
votre PC : le moteur Docker n’est pas disponible dans l’environnement de préparation.

## Première ouverture

- Ouvrir `http://localhost:8088`, puis `Ctrl+F5` ; vérifier la version **4.0**.
- Compte propriétaire : laisser le nouvel identifiant facultatif vide et saisir
  votre mot de passe existant. Les nouveaux comptes utilisent leur identifiant.
- Vérifier les zones, jours simulés, documents, réservoir et configuration conservés.
- Ouvrir **Sécurité et accès** pour les rôles, collections, accès Muse et journal.
- Ouvrir **Diagnostic IA**, lancer le test court, puis une question Telegram.
- Ouvrir **Apparence** pour les 22 effets procéduraux et la réduction des effets.
- Dans **MCP & Telegram**, ouvrir l’aperçu du nouveau rapport. Son envoi utilise le
  même modèle HTML avec image intégrée et corps texte alternatif.

## Activer Muse ensuite

Le MCP administrateur est facultatif, **désactivé dans le profil Compose normal**.
Suivre `MUSE_TAILSCALE.md`, puis :

```powershell
python scripts/start_muse.py --check
python scripts/start_muse.py
```

Aucune liaison à votre compte Meta ou à votre tailnet n’a été créée par la livraison.
Cela demande votre connexion interactive sur vos appareils. Aucun VPS ou tunnel
public n’est requis.

## Réglages IA conservés

La V4 ne remplace ni votre clé ni le modèle enregistré. Elle supprime le plafond
artificiel de 30 s : le délai SDK utilise désormais le budget configuré. Un timeout
n’est plus relancé automatiquement. Les reprises des autres erreurs temporaires
restent limitées par le budget total. Une réponse progressive apparaît dans Telegram
lorsque le fournisseur est Gemini ; la réponse finale est formatée et sourcée.

Les nouvelles valeurs par défaut sont : raisonnement Gemini 3 `low`, contexte de
8 000 caractères, trois tours d’historique et une reprise temporaire. Les valeurs
déjà enregistrées restent prioritaires. Ajustez-les consciemment depuis l’interface.
Le raisonnement configurable dépend du modèle ; choisir `auto` si votre modèle ne
prend pas en charge le niveau sélectionné. Aucun basculement vers un fournisseur
payant supplémentaire n’est effectué automatiquement.

## Rapport et confidentialité

`APP_PUBLIC_URL` désigne l’adresse privée joignable depuis l’appareil qui lit les
emails. Par défaut elle vaut `http://localhost:8088`, utilisable sur le PC uniquement.
Pour un accès depuis votre téléphone, publier le frontend sur l’adresse Tailscale
avec `ADMIN_BIND`, configurer son accès pour votre appareil et renseigner cette
adresse dans `APP_PUBLIC_URL`. Muse n’a besoin que du port MCP 8091 ; ne lui donnez
pas automatiquement le port d’administration frontend.

Le lien de désabonnement du rapport est signé, valable sept jours et demande une
confirmation POST : un aperçu automatique du mail ne désabonne pas le destinataire.
Le rapport manuel reste utilisable. Réactiver « Recevoir le rapport automatique »
dans les connexions lève le désabonnement.

Les conversations, journaux et mesures techniques expirent après 30 jours par
défaut, réglables dans les connexions. La purge est quotidienne quand le bot est
actif ; elle peut être lancée manuellement dans l’API/MCP (`prune_history`). Les
historiques d’arrosage, documents et sauvegardes ne sont pas supprimés par cette
purge. Les politiques détaillent le périmètre des exports et suppressions.

## Retour arrière

Conserver la sauvegarde avant V4. Un retour au code V3 désactive les contrôles RBAC
V4 : ne gardez aucun accès Muse ou compte délégué actif lors de ce retour. Arrêter
le MCP administrateur, retirer sa règle réseau, restaurer le code précédent puis
reconstruire dans une copie isolée avant retour en service. Pour retrouver l’état
exact d’avant mise à jour, restaurer également le dump SQL et les données sauvegardées.
