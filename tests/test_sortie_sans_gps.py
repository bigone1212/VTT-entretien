"""Tests de l'ajout d'une sortie Bosch sans GPS (pas de carte, chiffres seulement)."""
import os
import sys
from pathlib import Path

os.environ["CODE_ACCES"] = "code-de-test"
os.environ["SQLITE_PATH"] = "/tmp/test_sortie_sans_gps.db"
if os.path.exists("/tmp/test_sortie_sans_gps.db"):
    os.remove("/tmp/test_sortie_sans_gps.db")
os.environ.pop("DATABASE_URL", None)

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import main
from fastapi.testclient import TestClient

ENTETE = {"x-code-acces": "code-de-test"}
SORTIE = {
    "debut": "2026-12-03T13:05:12+01:00",
    "nom": "Sortie Bosch du 03/12",
    "distance_km": 23.4,
    "denivele_pos": 512,
    "denivele_neg": 498,
    "duree_s": 5400,
    "vitesse_max_kmh": 41.2,
    "bosch": {"puissance_moy": 160, "calories": 900},
}


def test_ajout_sans_gps_puis_doublon():
    with TestClient(main.app) as c:
        r = c.post("/api/sorties/import-sans-gps?velo_id=1", headers=ENTETE, json=SORTIE)
        assert r.status_code == 200, r.text
        assert r.json()["debut"] == "2026-12-03T12:05:12Z"
        sorties = c.get("/api/sorties?velo_id=1", headers=ENTETE).json()
        liste = sorties if isinstance(sorties, list) else sorties.get("sorties", [])
        s = next(x for x in liste if x["debut"] == "2026-12-03T12:05:12Z")
        assert s["distance_km"] == 23.4 and s["denivele_pos"] == 512 and s["duree_s"] == 5400
        assert s["vitesse_moy"] == 15.6
        assert not s.get("trace")
        # Même sortie : refusée.
        assert c.post("/api/sorties/import-sans-gps?velo_id=1", headers=ENTETE, json=SORTIE).status_code == 409
        # Départ 3 minutes plus tard, même distance : refusée aussi (déjà importée depuis une autre source).
        autre = dict(SORTIE, debut="2026-12-03T12:08:00Z")
        assert c.post("/api/sorties/import-sans-gps?velo_id=1", headers=ENTETE, json=autre).status_code == 409


def test_refus():
    with TestClient(main.app) as c:
        assert c.post("/api/sorties/import-sans-gps?velo_id=1", json=SORTIE).status_code in (401, 403)
        assert c.post("/api/sorties/import-sans-gps?velo_id=1", headers=ENTETE, json=dict(SORTIE, debut="hier matin")).status_code == 400
        assert c.post("/api/sorties/import-sans-gps?velo_id=1", headers=ENTETE, json=dict(SORTIE, distance_km=0)).status_code == 422
        assert c.post("/api/sorties/import-sans-gps?velo_id=999", headers=ENTETE, json=SORTIE).status_code == 404
