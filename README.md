# AstralPool Micro UP Bridge

Bridge non officiel pour récupérer les données pH, Redox et température de l'eau depuis des pompes doseuses **AstralPool Micro UP WiFi Direct**, avec intégration **Home Assistant**.

> ⚠️ Projet personnel, sans lien avec AstralPool. Le protocole a été découvert par reverse engineering de l'APK Android MaPiscine sur du matériel personnel.

---

## Version stable 1.1.0

Le bridge invalide les mesures après déconnexion ou expiration. Le tableau de bord V4 conserve les historiques et affiche les états de liaison, les consignes et les heures de dernière mesure. Le cycle de remise en route puis d’arrêt des deux appareils a été vérifié sur l’installation de référence.

## Fonctionnalités

- Connexion simultanée à 2 pompes AstralPool Micro UP (WiFi Direct)
- Décodage du protocole binaire TCP:5050 propriétaire
- Lecture de température via sonde DS18B20 (1-Wire)
- Exposition des données via API HTTP JSON
- Dashboard web intégré
- Modification des consignes pH et Redox
- Intégration Home Assistant avec alertes automatiques

---

## Matériel nécessaire

| Élément | Détail |
|---|---|
| Raspberry Pi 3B/3B+/4 | Avec alimentation et carte SD |
| Dongle USB WiFi | Compatible Linux (ex: TP-Link TL-WN725N) |
| Câble Ethernet | Pour la connexion au réseau local |
| 2× AstralPool Micro UP | 1 pH + 1 Redox avec WiFi Direct |
| Sonde DS18B20 étanche | Câble 3m recommandé + doigt de gant inox |
| Résistance 4.7 kΩ | Pull-up 1-Wire obligatoire |
| Fils Dupont femelle-femelle | Pour connexion GPIO |

---

## Architecture

```
[Pompe pH    SSID: MP1_xxxxx ] ←WiFi→ wlan1 ─┐
                                               ├─ [Raspberry Pi] ──eth0──▶ [Box / Home Assistant]
[Pompe Redox SSID: MP1_yyyyy ] ←WiFi→ wlan0 ─┘
[Sonde DS18B20] ──────────────────── GPIO4 ───┘
```

- `wlan0` (WiFi intégré) → pompe Redox
- `wlan1` (dongle USB)   → pompe pH
- `GPIO4` (pin 7)        → sonde DS18B20
- `eth0`                 → réseau local / Home Assistant

---

## Câblage DS18B20

```
Pin 1  (3.3V) ────┬──────────── Fil rouge  (VCC)
                  │
                [4.7kΩ]  ← résistance pull-up entre 3.3V et Data
                  │
Pin 7  (GPIO4) ───┴──────────── Fil jaune  (Data)

Pin 6  (GND)  ───────────────── Fil noir   (GND)
```

---

## Installation

### 1. Prérequis

```bash
sudo apt update && sudo apt upgrade -y
python3 --version  # Python 3.7+ requis
```

### 2. Activer le bus 1-Wire pour DS18B20

```bash
# Ajouter à /boot/firmware/config.txt
echo "dtoverlay=w1-gpio,gpiopin=4" | sudo tee -a /boot/firmware/config.txt
sudo reboot

# Vérifier que la sonde est détectée
ls /sys/bus/w1/devices/
# Doit afficher : 28-xxxxxxxxxxxx  w1_bus_master1

# Tester la lecture
cat /sys/bus/w1/devices/28-xxxxxxxxxxxx/temperature
# Retourne la température en millièmes de °C (ex: 25312 = 25.3°C)
```

### 3. Désactiver wpa_supplicant (évite les conflits au redémarrage)

```bash
sudo systemctl stop wpa_supplicant
sudo systemctl disable wpa_supplicant
sudo rm -f /var/run/wpa_supplicant/wlan0
sudo rm -f /var/run/wpa_supplicant/wlan1
```

### 4. Connecter les interfaces WiFi aux pompes

```bash
sudo nmcli device wifi connect <SSID_REDOX> ifname wlan0
sudo nmcli device wifi connect <SSID_PH> ifname wlan1

# Forcer l'interface et la reconnexion automatique
sudo nmcli connection modify <SSID_REDOX> connection.interface-name wlan0
sudo nmcli connection modify <SSID_PH> connection.interface-name wlan1
sudo nmcli connection modify <SSID_REDOX> connection.autoconnect-retries 0
sudo nmcli connection modify <SSID_PH> connection.autoconnect-retries 0

sudo systemctl restart NetworkManager
nmcli device status

# Désactiver wpa_supplicant pour éviter les conflits au redémarrage
sudo systemctl stop wpa_supplicant
sudo systemctl disable wpa_supplicant

# Nettoyer les fichiers socket
sudo rm -f /var/run/wpa_supplicant/wlan0
sudo rm -f /var/run/wpa_supplicant/wlan1

# Associer explicitement chaque connexion à son interface
sudo nmcli connection modify MP1_3691FA connection.interface-name wlan0
sudo nmcli connection modify MP1_A9470 connection.interface-name wlan1

# Réessayer indéfiniment en cas d'échec de connexion
sudo nmcli connection modify MP1_3691FA connection.autoconnect-retries 0
sudo nmcli connection modify MP1_A9470 connection.autoconnect-retries 0

# Redémarrer NetworkManager
sudo systemctl restart NetworkManager
```

### 5. Configurer le bridge

Éditez `bridge.py` et adaptez :

```python
# SSIDs de vos pompes
POMPES = {
    "ph": {
        "ssid":        "MP1_A9470",   # ← votre SSID pompe pH
        "local_iface": "wlan1",
    },
    "redox": {
        "ssid":        "MP1_3691FA",  # ← votre SSID pompe Redox
        "local_iface": "wlan0",
    },
}

# Identifiant de votre sonde DS18B20
W1_PATH = "/sys/bus/w1/devices/28-xxxxxxxxxxxx/temperature"  # ← adapter
```

### 6. Installer le service systemd

```bash
sudo mkdir -p /opt/astralpool
sudo cp bridge.py /opt/astralpool/
sudo cp astralpool-bridge.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable astralpool-bridge
sudo systemctl start astralpool-bridge
```

### 7. Vérifier

```bash
sudo systemctl status astralpool-bridge
curl http://127.0.0.1:8080/status
curl http://127.0.0.1:8080/temperature
```

---

## API

| Méthode | Endpoint | Description |
|---|---|---|
| GET | `/` | Dashboard HTML |
| GET | `/status` | Toutes les données JSON |
| GET | `/ph` | Données pH |
| GET | `/redox` | Données Redox |
| GET | `/temperature` | Température eau |
| POST | `/ph/setpoint` | Changer consigne pH `{"value": 7.2}` |
| POST | `/redox/setpoint` | Changer consigne Redox `{"value": 700}` |

### Exemple de réponse `/status`

```json
{
  "ph": {
    "type": "PHPMINUS",
    "connecte": true,
    "disponible": true,
    "derniere_mesure": "2026-12-31T10:24:22",
    "current": 7.33,
    "tPoint": 7.3,
    "min": 6.9,
    "max": 7.6,
    "alarm": false,
    "pump_status": false,
    "calibDate": "2025-06-28T16:50:02",
    "unite": "pH"
  },
  "redox": {
    "type": "REDOX",
    "connecte": true,
    "disponible": true,
    "derniere_mesure": "2026-12-31T10:24:22",
    "current": 570,
    "tPoint": 650,
    "min": 300,
    "max": 800,
    "alarm": false,
    "pump_status": true,
    "calibDate": "2025-06-28T16:52:54",
    "unite": "mV"
  },
  "temperature": {
    "valeur": 25.4,
    "unite": "°C"
  }
}
```

---

## Home Assistant

Les fichiers se trouvent dans `homeassistant/`. Sauvegardez vos fichiers locaux avant de les modifier.

1. Adaptez l’adresse du Raspberry Pi et son port dans `configuration.yaml` et `piscine_liaisons.yaml`.
2. Intégrez les cinq capteurs de `configuration.yaml` dans la liste `sensor:` existante. Conservez les autres capteurs et les identifiants déjà utilisés.
3. Copiez `piscine_liaisons.yaml` dans `/config/packages/`. Si vous utilisez déjà `packages: !include_dir_named packages` sous `homeassistant:`, gardez cette configuration. Sinon, ajoutez cette directive à la section existante ou intégrez la liste `rest:` du fichier directement dans la configuration, une seule fois.
4. Vérifiez la configuration et redémarrez Home Assistant. Vérifiez les entités `sensor.piscine_liaison_ph` et `sensor.piscine_liaison_redox`.
5. Ouvrez l’éditeur de configuration brute du tableau de bord dédié à la piscine et collez tout le contenu de `lovelace.yaml`. Les cartes utilisent les composants natifs de Home Assistant.
6. Si vous souhaitez les alertes, adaptez les automatisations de `automations.yaml` à votre installation.

Les voyants distinguent une mesure disponible (vert), une pompe hors ligne (rouge), une attente ou une mesure périmée (orange) et une liaison inconnue (gris). Les jauges pH et Redox exigent une mesure numérique disponible. La température reste indépendante. Son horodatage indique le dernier rapport reçu par Home Assistant. Après redémarrage du bridge, les consignes et horodatages des pompes restent vides jusqu’à réception des nouvelles données.

### Alertes configurées

| Alerte | Condition |
|---|---|
| pH bas | pH < 6.9 pendant 5 min |
| pH élevé | pH > 7.6 pendant 5 min |
| Redox bas | Redox < 300 mV pendant 5 min |
| Redox élevé | Redox > 800 mV pendant 5 min |
| Alarme pompe pH | Bit alarme actif |
| Alarme pompe Redox | Bit alarme actif |
| Température élevée | Température > 30°C pendant 5 min |

---

## Protocole binaire AstralPool

```
Format : [SRC][DEST][CMD][NB_BYTES][data...][checksum]

SRC / DEST :
  0x01 = PHPLUS    0x02 = PHPMINUS   0x04 = REDOX
  0x08 = APP       0xFF = BROADCAST  0x99 = PHPUNIFIED

CMD :
  0x01 = DATE_NOW        0x02 = INFO       0x03 = SETPOINT
  0x04 = READ            0x05 = DATE_LAST_CALIB
  0x06 = DATE_START_END  0x07 = CHART
  0xAA = ACK             0xBB = NAK

INFO (cmd=0x02, nb=5) :
  [4:5] max   LE16  (/100 pour pH)
  [6:7] min   LE16  (/100 pour pH)
  [8]   flags bit0=alarm, bit7=pump_status

READ (cmd=0x04, nb=2) :
  [4:5] valeur mesurée LE16 (/100 pour pH, brut mV pour Redox)

SETPOINT (cmd=0x03, nb=2) :
  [4:5] consigne LE16 (/100 pour pH, brut mV pour Redox)
```

---

## Dépannage

| Symptôme | Solution |
|---|---|
| `Cannot assign requested address` | `nmcli device status` — vérifier wlan0/wlan1 connectés |
| Valeurs `null` | Pompes hors portée WiFi |
| wlan en `unavailable` au reboot | `sudo systemctl disable wpa_supplicant` + `nmcli connection modify ... connection.interface-name wlanX` |
| Sonde non détectée | Vérifier `dtoverlay=w1-gpio` dans `/boot/firmware/config.txt` et la résistance 4.7kΩ |
| Température à `null` | Vérifier le chemin `W1_PATH` dans `bridge.py` avec `ls /sys/bus/w1/devices/` |
| HA ne trouve pas les sensors | Utiliser la syntaxe `platform: rest` (pas le bloc `rest:`) |

---

## Licence

MIT — libre d'utilisation, modification et redistribution.

## Disponibilité des mesures

Mettre à jour le bridge en premier en conservant les paramètres locaux, puis
redémarrer son service. Vérifier les réponses de `/ph`, `/redox` et `/status`
avant de reporter les changements des fichiers YAML dans Home Assistant.
Conserver les adresses et identifiants locaux. Les anciennes mesures enregistrées
ne sont pas modifiées.

- `connecte` décrit la connexion TCP. Une perte détectée invalide la mesure.
- `derniere_mesure` indique la dernière trame READ (heure locale du bridge).
- `disponible` nécessite une connexion et une mesure de moins de 90 secondes.
  Sinon `current` vaut null. Une trame de statut ou de consigne ne suffit pas.
  Ajuster MAX_AGE_MESURE dans bridge.py si les trames READ sont plus espacées.
- Home Assistant interroge le bridge toutes les 30 secondes. Les consignes
  restent les dernières reçues en mémoire, y compris pendant une coupure.
  Les entités de mesure et les graphiques conservent leurs identifiants.

Tests sans matériel depuis la racine du dépôt avec `python3 -m unittest -v test_disponibilite`.
