import urllib.request

URL = "http://localhost:8086/write?db=qualite_air&precision=s"

def ecrire_influx(piece, nom, valeur, unite, niveau, t):
    if valeur is None:
        return
    ligne = 'mesures,piece=%s,capteur=%s valeur=%s,unite="%s",niveau="%s" %d' % (
        piece, nom, float(valeur), unite, niveau, int(t))
    try:
        req = urllib.request.Request(URL, data=ligne.encode())
        urllib.request.urlopen(req, timeout=2)
    except Exception as e:
        print("[INFLUX] erreur :", e)
