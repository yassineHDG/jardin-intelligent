# Google depuis Jardin Studio

1. Dans Google Cloud, creer un projet et activer **Google Calendar API** et **Gmail API**.
2. Configurer l'ecran de consentement et ajouter votre compte comme utilisateur
   de test si l'application est en mode test.
3. Creer un client OAuth. Pour le parcours depuis l'interface, un client **Web**
   permet de declarer exactement la redirection :
   `http://localhost:8088/api/google/callback`.
4. Telecharger le JSON du client, puis l'importer dans
   **MCP & Telegram → Autorisation Google → Importer le JSON**.
5. Cliquer **Autoriser Google** et effectuer le consentement dans votre navigateur.
6. Revenir a MCP & Telegram, activer Google et enregistrer l'expediteur,
   le destinataire et l'identifiant d'un agenda dont le compte est proprietaire.
7. Tester un arrosage valide et `/rapport` sur Telegram.

Le retour utilise `ADMIN_PUBLIC_URL`, configurable dans le `.env` lors du
lancement. Si vous changez de domaine ou de port, declarer la meme URL dans
Google Cloud et recreer le conteneur admin. L'acces hors localhost exige une
configuration HTTPS et des cookies securises adaptee a votre deploiement.
La livraison expose le frontend sur 127.0.0.1 uniquement par defaut.

Le flux OAuth utilise un etat aleatoire a usage unique, une expiration de dix
minutes et PKCE. Les JSON client et jeton restent dans `secrets/`, jamais dans
le ZIP ni dans les reponses de l'API. Le statut montre seulement leur presence.
Un jeton present peut avoir expire ou avoir ete revoque ; reautoriser si necessaire.

Alternative locale : `python scripts/google_oauth.py` avec un client Bureau
place dans `secrets/credentials.json`. Cette methode reste disponible pour
un serveur sans interface navigateur, avec transfert protege des fichiers.

Permissions :

- `calendar.events.owned` : gestion des evenements des agendas possedes ; Google
  ne propose pas ici une portee limitee a la seule creation.
- `gmail.send` : envoi uniquement, sans lecture des mails personnels.

Les IDs d'evenements sont deterministes pour eviter les doublons. Un resultat
Gmail incertain est marque `needs_review`, sans renvoi automatique aveugle.
Verifier la boite avant de demander un nouveau rapport.

Documentation officielle :

- https://developers.google.com/calendar/api/quickstart/python
- https://developers.google.com/gmail/api/guides/sending
- https://developers.google.com/identity/protocols/oauth2/web-server
