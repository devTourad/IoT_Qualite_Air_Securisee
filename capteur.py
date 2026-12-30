import sys
import time
import paho.mqtt.client as mqtt
import kpn_senml as senml
from virtual_sensor import virtual_sensor

PIECE = sys.argv[1] if len(sys.argv) > 1 else "salle1"
SCENARIO = sys.argv[2] if len(sys.argv) > 2 else "normal"
TOPIC = "air/" + PIECE + "/mesures"
TOPIC_VENT = "air/" + PIECE + "/ventilation"

capteurs = {
    "co2":  (virtual_sensor(start=600, variation=30, min=400, max=1200), "ppm"),
    "pm25": (virtual_sensor(start=10, variation=2, min=0, max=30), "ug/m3"),
    "pm10": (virtual_sensor(start=20, variation=3, min=0, max=60), "ug/m3"),
    "co":   (virtual_sensor(start=1, variation=0.3, min=0, max=5), "ppm"),
    "no2":  (virtual_sensor(start=20, variation=3, min=0, max=60), "ug/m3"),
    "temp": (virtual_sensor(start=21,variation=0.2, min=15, max=30), "Cel"),
    "hum":  (virtual_sensor(start=45, variation=2, min=20, max=80), "%RH"),
}
derive = {"co2": 0, "co": 0}
ventilation = {"etat": "OFF"}

def on_connect(client, userdata, flags, rc):
    client.subscribe(TOPIC_VENT, qos=1)
    client.publish("air/" + PIECE + "/etat", "en ligne", qos=1, retain=True)

def on_message(client, userdata, msg):
    ventilation["etat"] = msg.payload.decode()
    print("[VENTILATION]", PIECE, ventilation["etat"])

client = mqtt.Client(client_id="capteur-" + PIECE)
client.username_pw_set(PIECE, __import__("json").load(open("mots_de_passe.json"))[PIECE])
client.tls_set(ca_certs="certs/ca.crt")
client.will_set("air/" + PIECE + "/etat", "hors ligne", qos=1, retain=True)
client.on_connect = on_connect
client.on_message = on_message
client.connect("localhost", 8883, keepalive=60)
client.loop_start()
client.publish("air/" + PIECE + "/etat", "en ligne", qos=1, retain=True)

while True:
    # R1 : la ventilation fait baisser le CO2, sinon la salle pleine le fait monter
    if ventilation["etat"] == "ON":
        derive["co2"] = max(0, derive["co2"] - 150)
    elif SCENARIO == "co2":
        derive["co2"] += 80
    if SCENARIO == "co":
        derive["co"] += 4
    # R2 : fuite de CO, saut brutal a environ 50 ppm
    if SCENARIO == "fuite":
        derive["co"] = 49
    # R4 : air trop sec, l'humidite baisse de 3 % a chaque envoi
    if SCENARIO == "sec":
        derive["hum"] = derive.get("hum", 0) - 3
    if SCENARIO == "exterieur":
        derive["pm25"] = derive.get("pm25", 0) + 3
        derive["pm10"] = derive.get("pm10", 0) + 6
        derive["no2"] = derive.get("no2", 0) + 15
    pack = senml.SenmlPack(PIECE)
    pack.base_time = time.time()
    for nom in capteurs:
        capteur, unite = capteurs[nom]
        valeur = round(max(0, capteur.read_value() + derive.get(nom, 0)), 2)
        pack.add(senml.SenmlRecord(nom, unit=unite, value=valeur))
    client.publish(TOPIC, pack.to_cbor(), qos=1)
    print(TOPIC, pack.to_json())
    time.sleep(10)

