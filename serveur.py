import json
import time
import cbor2
import paho.mqtt.client as mqtt
from stockage import ecrire_influx

with open("seuils.json") as f:
    SEUILS = json.load(f)
SAUT_MAX = {"co2": 300, "pm25": 20, "pm10": 30, "co": 10, "no2": 30, "temp": 3, "hum": 15}
DERNIERES = {}
VENTILATION = {}
CONSEILS = {"co2": "aerer", "pm25": "fermer les fenetres",
            "pm10": "fermer les fenetres", "no2": "fermer les fenetres", "hum": "humidifier"}
DERNIER_MSG = {}     # piece -> heure de la derniere mesure
SILENCIEUX = set()   # pieces deja signalees
DELAI_SILENCE = 60   # secondes
HISTO = {}           # (piece, nom) -> dernieres valeurs
FENETRE = 3          # 3 mesures = 30 s
NOMS = {-2: "bn", -3: "bt", 0: "n", 1: "u", 2: "v", 6: "t"}
def decoder_senml(payload):
    records = cbor2.loads(payload)
    mesures = []
    bn, bt = "", 0
    for r in records:
        r = {NOMS.get(k, k): v for k, v in r.items()}
        bn = r.get("bn", bn)
        bt = r.get("bt", bt)
        mesures.append((bn, r["n"], r.get("v"), r.get("u", ""), bt + r.get("t", 0)))
    return mesures
def niveau(nom, valeur):
    s = SEUILS.get(nom)
    if s is None:
        return "inconnu"
    if valeur is None or valeur < s["min"] or valeur > s["max"]:
        return "incoherent"
    if "alerte" in s and valeur > s["alerte"]:
        return "ALERTE"
    if "attention" in s and valeur > s["attention"]:
        return "attention"
    if "alerte_bas" in s and valeur < s["alerte_bas"]:
        return "ALERTE"
    if "attention_bas" in s and valeur < s["attention_bas"]:
        return "attention"
    return "ok"

def on_connect(client, userdata, flags, rc):
    print("Connecte au broker, code", rc)
    client.subscribe("air/+/mesures", qos=1)
    client.subscribe("air/+/etat", qos=1)

def on_message(client, userdata, msg):
    piece = msg.topic.split("/")[1]
    if msg.topic.endswith("/etat"):
        print("[ETAT]", piece, ":", msg.payload.decode())
        return
    try:
        mesures = decoder_senml(msg.payload)
    except Exception as e:
        print("[REJET]", piece, ": message illisible", e)
        return
    DERNIER_MSG[piece] = time.time()
    if piece in SILENCIEUX:
        SILENCIEUX.discard(piece)
        print("[RETOUR]", piece, ": le capteur envoie de nouveau")
    heure = time.strftime("%H:%M:%S", time.localtime(mesures[0][4]))
    alerte = False
    tout_ok = True
    for bn, nom, valeur, unite, t in mesures:
        n = niveau(nom, valeur)
        cle = (piece, nom)
        saut = (n != "incoherent" and cle in DERNIERES
                and abs(valeur - DERNIERES[cle]) > SAUT_MAX.get(nom, 1e9))
        if saut and nom == "co" and n == "ALERTE":
            print("[ALERTE SAUT]", piece, "co saute de", DERNIERES[cle], "a", valeur)
            DERNIERES[cle] = valeur
        elif saut:
            n = "suspect"
            print("[SUSPECT]", piece, nom, "saute de", DERNIERES[cle], "a", valeur)
        elif n != "incoherent":
            DERNIERES[cle] = valeur

        if nom in ("pm25", "pm10", "no2") and n not in ("incoherent", "suspect"):
            h = HISTO.setdefault(cle, [])
            h.append(valeur)
            del h[:-FENETRE]
            moyenne = sum(h) / len(h)
            n = niveau(nom, moyenne)
            print("[MOYENNE] %s %s : %.2f sur %d mesures" % (piece, nom, moyenne, len(h)))
        ecrire_influx(piece, nom, valeur, unite, n, t)
        conseil = CONSEILS.get(nom, "") if n in ("attention", "ALERTE") else ""
        print("%s %-7s %-5s %8s %-6s %-9s %s" % (heure, piece, nom, valeur, unite, n, conseil))
        if n in ("attention", "ALERTE"):
            if nom == "co2" or n == "ALERTE":
                tout_ok = False
            client.publish("air/" + piece + "/alerte",
                           json.dumps({"n": nom, "v": valeur, "u": unite,

"niveau": n, "conseil": conseil}), qos=1)
        if n == "ALERTE":
            alerte = True
            print("[DELAI] %s %s : %.2f s" % (piece, nom, time.time() - t))
    if alerte:
        VENTILATION[piece] = True
    elif tout_ok:
        VENTILATION[piece] = False
    if VENTILATION.get(piece, False):
        print(">>> VENTILATION ACTIVE dans", piece)
    client.publish("air/" + piece + "/ventilation",

                   "ON" if VENTILATION.get(piece, False) else "OFF", qos=1, retain=True)
    print("-" * 40)

client = mqtt.Client(client_id="serveur")
client.username_pw_set("serveur", __import__("json").load(open("mots_de_passe.json"))["serveur"])
client.tls_set(ca_certs="certs/ca.crt")
client.on_connect = on_connect
client.on_message = on_message
client.connect("localhost", 8883, keepalive=60)
client.loop_start()
while True:
    time.sleep(5)
    maintenant = time.time()
    for piece, t in list(DERNIER_MSG.items()):
        if maintenant - t > DELAI_SILENCE and piece not in SILENCIEUX:
            SILENCIEUX.add(piece)
            print("[SILENCE] %s : aucune mesure depuis %d s, capteur hors ligne" % (piece, maintenant - t))
            client.publish("air/" + piece + "/alerte",
            json.dumps({"niveau": "ALERTE", "conseil": "capteur hors ligne",
                                       "silence": int(maintenant - t)}), qos=1)
