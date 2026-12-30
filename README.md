# Surveillance sécurisée de la qualité de l'air intérieur

Projet du module Internet des Objets, réalisé par TOURAD DAHE (Master Sécurité des Systèmes, 2026-2027).

Des capteurs simulés dans 3 salles mesurent 7 grandeurs (CO2, CO, PM2.5, PM10, NO2, température, humidité) et les publient toutes les 10 s par MQTT, au format SenML encodé en CBOR. Un serveur vérifie les mesures, déclenche les alertes et une ventilation simulée, puis enregistre les données dans InfluxDB. Grafana les affiche.

```
capteur.py  --MQTT/TLS-->  Mosquitto  --MQTT/TLS-->  serveur.py  -->  InfluxDB  -->  Grafana
                           (port 8883)  <--alertes, ventilation--
```

## Sécurité

- Chiffrement TLS 1.2 : le broker écoute seulement sur le port 8883.
- Authentification : un compte par capteur, aucune connexion anonyme.
- Contrôle d'accès (ACL) : un capteur publie seulement sur ses propres topics.
- Intégrité : les valeurs impossibles sont marquées `incoherent` et les sauts brusques `suspect`.

## Fichiers

| Fichier | Rôle |
|---|---|
| `capteur.py` | Capteur simulé d'une salle |
| `serveur.py` | Contrôles, alertes et ventilation |
| `stockage.py` | Écriture dans InfluxDB |
| `injection.py` | Test d'attaque : envoie une fausse valeur de CO2 |
| `virtual_sensor.py` | Générateur de valeurs (classe fournie en TP) |
| `seuils.json` | Seuils d'alerte |
| `mots_de_passe.exemple.json` | Modèle du fichier de mots de passe |
| `mosquitto/` | Configuration du broker et ACL |

## Installation

Testé sur Debian 9 avec Python 3.5, Mosquitto 1.4.10, InfluxDB 1.8.10 et Grafana 7.5.17.

1. Installer les bibliothèques : `pip3 install -r requirements.txt`
2. Copier `mots_de_passe.exemple.json` en `mots_de_passe.json` et changer les valeurs.
3. Créer les mêmes comptes dans `/etc/mosquitto/passwd` avec `mosquitto_passwd`.
4. Avec OpenSSL, créer une autorité locale et un certificat de serveur (CN = `localhost`). Placer `ca.crt`, `server.crt` et `server.key` dans `/etc/mosquitto/certs/`, et une copie de `ca.crt` dans `certs/`.
5. Copier `mosquitto/acl` dans `/etc/mosquitto/` et `mosquitto/securite.conf` dans `/etc/mosquitto/conf.d/`, puis redémarrer Mosquitto.
6. Créer la base InfluxDB : `influx -execute 'CREATE DATABASE qualite_air'`

Les mots de passe et les clés privées ne sont pas publiés.

## Lancement

Une commande par terminal, depuis le dossier du projet :

```
python3 serveur.py
python3 capteur.py salle1
python3 capteur.py salle2 co2
python3 capteur.py salle3 fuite
```

Scénarios disponibles : `co2` (salle pleine), `co` (fuite progressive), `fuite` (fuite brutale), `exterieur` (pollution extérieure), `sec` (air sec).

Test d'attaque, à lancer seulement sur sa propre installation :

```
python3 injection.py salle1 5000
```

Le serveur doit afficher `[SUSPECT]`.
