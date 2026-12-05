"""Tests du relevé du soir et de la correction d'un jour. Aucun appel réel à Bosch."""
import os
import sys
from pathlib import Path

os.environ["CODE_ACCES"] = "code-de-test"
os.environ["SQLITE_PATH"] = "/tmp/test_releve_nuit.db"
if os.path.exists("/tmp/test_releve_nuit.db"):
    os.remove("/tmp/test_releve_nuit.db")
os.environ.pop("DATABASE_URL", None)

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import main
from fastapi.testclient import TestClient

ENTETE = {"x-code-acces": "code-de-test"}
BIKE = "0ede75c1-3f16-46a0-9c18-f16afd601b50"


def preparer(odo):
    conn = main.db.connect()
    cur = conn.cursor()
    cur.execute("DELETE FROM bosch_jetons")
    cur.execute(
        "INSERT INTO bosch_jetons (personne_id, access_token, refresh_token, expire_le, mis_a_jour_le) VALUES (1, 'A', 'R', 9999999999, 'x')"
    )
    cur.execute("UPDATE velos SET bosch_bike_id = ?, bosch_odometre_m = NULL WHERE id = 1", (BIKE,))
    cur.execute("DELETE FROM bosch_odometre_jours")
    conn.commit()
    conn.close()
    main.bosch_lire_velos = lambda acces: (None, [{"id": BIKE, "driveUnit": {"odometer": odo}}])


def releves():
    conn = main.db.connect()
    cur = conn.cursor()
    cur.execute("SELECT jour, odometre_m FROM bosch_odometre_jours WHERE velo_id = 1 ORDER BY jour")
    r = [(x[0], int(x[1])) for x in cur.fetchall()]
    conn.close()
    return r


def test_releve_du_soir_sans_code_et_une_fois_par_20_min():
    with TestClient(main.app) as c:
        preparer(3228123)
        main.RELEVE_NUIT_DERNIER["t"] = 0
        r = c.post("/api/bosch/releve-nuit")
        assert r.status_code == 200 and r.json() == {"statut": "ok", "personnes": 1}
        assert releves()[-1][1] == 3228123
        assert c.get("/api/bosch/bilan?velo_id=1", headers=ENTETE).status_code == 200
        # Deuxième appel tout de suite : rien n'est relu.
        main.bosch_lire_velos = lambda acces: (None, [{"id": BIKE, "driveUnit": {"odometer": 3240000}}])
        assert c.post("/api/bosch/releve-nuit").json() == {"statut": "deja_fait"}
        assert releves()[-1][1] == 3228123
        # La synchro normale de l'appli marche toujours.
        assert c.post("/api/bosch/synchro", headers=ENTETE).status_code == 200
        assert releves()[-1][1] == 3240000


def test_correction_d_un_jour_passe():
    with TestClient(main.app) as c:
        preparer(3228123)
        c.post("/api/bosch/synchro", headers=ENTETE)
        r = c.post("/api/bosch/odometre-jour?velo_id=1", headers=ENTETE, json={"jour": "2026-12-02", "odometre_m": 3215917})
        assert r.status_code == 200, r.text
        assert ("2026-12-02", 3215917) in releves()
        # Plus que le compteur actuel : refusé. Jour à venir : refusé. Sans code : refusé.
        assert c.post("/api/bosch/odometre-jour?velo_id=1", headers=ENTETE, json={"jour": "2026-12-02", "odometre_m": 9999999}).status_code == 400
        assert c.post("/api/bosch/odometre-jour?velo_id=1", headers=ENTETE, json={"jour": "2099-01-01", "odometre_m": 3000000}).status_code == 400
        assert c.post("/api/bosch/odometre-jour?velo_id=1", json={"jour": "2026-12-02", "odometre_m": 3000000}).status_code in (401, 403)


def test_releve_en_retard_apres_minuit_compte_pour_la_veille():
    from datetime import datetime
    assert main.jour_du_releve_du_soir(datetime(2026, 12, 5, 4, 3)) == "2026-12-04"
    assert main.jour_du_releve_du_soir(datetime(2026, 12, 1, 0, 10)) == "2026-11-30"
    assert main.jour_du_releve_du_soir(datetime(2026, 12, 4, 23, 40)) == "2026-12-04"
    assert main.jour_du_releve_du_soir(datetime(2026, 12, 5, 7, 0)) == "2026-12-05"
