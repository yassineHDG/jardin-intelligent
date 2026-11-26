# Fonctionnement de cette demonstration
Ce projet simule un jardin. Les valeurs de data/zones.json sont des exemples
numeriques pour tester le logiciel : elles ne constituent pas des recommandations
pour une tomate, un olivier ou toute autre plante reelle.
Le reservoir de demonstration contient initialement 100 litres simules.
Un arrosage exige une proposition identifiee et une validation humaine.
Une proposition expire apres 10 minutes reelles. La duree maximale absolue est
30 minutes simulees. Le mode observation est active au premier demarrage.
Aucun arrosage n'est possible avant 7 jours simules d'observation et activation
explicite de ALLOW_IRRIGATION. La pluie est lue sur Open-Meteo a Casablanca.
Une prevision de 5 mm ou plus sur 24 heures bloque la proposition par defaut.
Ce seuil est un choix de test configurable, pas une regle horticole universelle.
