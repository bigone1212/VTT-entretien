"""Tests du niveau de charge estimé de la batterie Bosch. Aucun appel réel à Bosch."""
import os
import sys
from pathlib import Path

os.environ["CODE_ACCES"] = "code-de-test"
os.environ["SQLITE_PATH"] = "/tmp/test_niveau_batterie.db"
if os.path.exists("/tmp/test_niveau_batterie.db"):
    os.remove("/tmp/test_niveau_batterie.db")
os.environ.pop("DATABASE_URL", None)

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import main
from fastapi.testclient import TestClient

ENTETE = {"x-code-acces": "code-de-test"}
BIKE = "0ede75c1-3f16-46a0-9c18-f16afd601b50"
ETAT = {"odo": 3096890, "wh": 50000.0, "cycles": 80.0}
HORLOGE = {"n": 0}


def fausse_heure():
    HORLOGE["n"] += 1
    return "2026-12-03T10:%02d:00Z" % (HORLOGE["n"] % 60)


main.maintenant_utc = fausse_heure


def faux_bosch():
    velo = {
        "id": BIKE,
        "driveUnit": {"odometer": ETAT["odo"], "powerOnTime": {"total": 150.0}},
        "batteries": [{"productName": "PowerTube 800", "deliveredWhOverLifetime": ETAT["wh"], "chargeCycles": {"total": ETAT["cycles"]}}],
    }
    main.bosch_lire_velos = lambda acces: (None, [velo])


def preparer():
    conn = main.db.connect()
    cur = conn.cursor()
    cur.execute("DELETE FROM bosch_jetons")
    cur.execute(
        "INSERT INTO bosch_jetons (personne_id, access_token, refresh_token, expire_le, mis_a_jour_le) VALUES (1, 'A', 'R', 9999999999, 'x')"
    )
    cur.execute("UPDATE velos SET bosch_bike_id = ?, bosch_odometre_m = NULL WHERE id = 1", (BIKE,))
    cur.execute("DELETE FROM bosch_batterie_releves")
    cur.execute("DELETE FROM bosch_batterie_repere")
    conn.commit()
    conn.close()


def test_capacite():
    assert main.capacite_batterie_wh(["PowerTube 800"]) == 800
    assert main.capacite_batterie_wh(["PowerTube 750", "PowerTube 500"]) == 1250
    assert main.capacite_batterie_wh([], "Bosch 625 Wh") == 625
    assert main.capacite_batterie_wh(["Batterie"]) is None


def test_repere_puis_sortie_puis_charge():
    with TestClient(main.app, base_url="https://x.onrender.com", follow_redirects=False) as c:
        preparer()
        ETAT.update({"odo": 3096890, "wh": 50000.0, "cycles": 80.0})
        faux_bosch()
        assert c.post("/api/bosch/synchro", headers=ENTETE).status_code == 200
        d = c.get("/api/bosch/niveau?velo_id=1", headers=ENTETE).json()
        assert d["capacite_wh"] == 800 and d["estimation"] is None and len(d["releves"]) == 1
        # Une synchro sans changement n'ajoute pas de relevé.
        c.post("/api/bosch/synchro", headers=ENTETE)
        assert len(c.get("/api/bosch/niveau?velo_id=1", headers=ENTETE).json()["releves"]) == 1
        # Repère : 60 %.
        d = c.post("/api/bosch/niveau?velo_id=1", headers=ENTETE, json={"niveau": 60}).json()
        assert d["estimation"]["niveau"] == 60
        # Sortie de 25 km, 300 Wh délivrés : capacité utile 800 x (1 - 0,0002 x 80) x 0,85 = 669 Wh, soit -45 %.
        ETAT.update({"odo": 3121890, "wh": 50300.0})
        faux_bosch()
        c.post("/api/bosch/synchro", headers=ENTETE)
        d = c.get("/api/bosch/niveau?velo_id=1", headers=ENTETE).json()
        assert d["estimation"]["niveau"] == 15
        assert d["conso_wh_km"] == 12.0 and d["conso_source"] == "releves"
        assert d["portee_km"] == round(0.15 * d["estimation"]["wh_utile"] / 12.0)
        # Charge : +0,5 cycle = +50 %.
        ETAT.update({"cycles": 80.5})
        faux_bosch()
        c.post("/api/bosch/synchro", headers=ENTETE)
        d = c.get("/api/bosch/niveau?velo_id=1", headers=ENTETE).json()
        assert d["estimation"]["niveau"] == 65 and d["estimation"]["charge_detectee"]


def test_niveau_borne_et_refus():
    with TestClient(main.app, base_url="https://x.onrender.com", follow_redirects=False) as c:
        preparer()
        assert c.post("/api/bosch/niveau?velo_id=1", headers=ENTETE, json={"niveau": 150}).status_code == 422
        assert c.get("/api/bosch/niveau?velo_id=1").status_code in (401, 403)


def test_pourcentage_depuis_portees():
    f = main.pourcentage_depuis_portees
    plein = [{"nom": "Eco", "km": 54}, {"nom": "Tour+", "km": 35}, {"nom": "eMTB", "km": 25}, {"nom": "Turbo", "km": 25}]
    assert f(plein)["niveau"] == 100
    # Les relevés de Math : portées -> % Flow.
    assert f([{"nom": "Eco", "km": 14}, {"nom": "Tour+", "km": 9}, {"nom": "eMTB", "km": 6}, {"nom": "Turbo", "km": 6}])["niveau"] in (25, 26, 27)
    assert f([{"nom": "Eco", "km": 22}, {"nom": "Tour+", "km": 14}, {"nom": "eMTB", "km": 10}, {"nom": "Turbo", "km": 10}])["niveau"] in (36, 37, 38)
    assert f([{"nom": "Eco", "km": 37}, {"nom": "Tour+", "km": 24}, {"nom": "eMTB", "km": 17}, {"nom": "Turbo", "km": 17}])["niveau"] in (76, 77, 78)
    assert f([{"nom": "Eco", "km": 90}])["niveau"] == 100
    assert f([{"nom": "Mode 1", "km": 20}]) is None and f(None) is None
