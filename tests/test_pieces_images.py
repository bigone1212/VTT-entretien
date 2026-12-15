"""Tests des images de pièces partagées entre les personnes qui ont la même pièce."""
import base64
import os
import sys
import time
from pathlib import Path

os.environ["CODE_ACCES"] = "code-de-test"
os.environ["SQLITE_PATH"] = "/tmp/test_pieces_images.db"
if os.path.exists("/tmp/test_pieces_images.db"):
    os.remove("/tmp/test_pieces_images.db")
os.environ.pop("DATABASE_URL", None)

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import main
from fastapi.testclient import TestClient

main.pluie_pause_jusqua = time.time() + 10 ** 9
client = TestClient(main.app)
MATH = {"x-code-acces": "code-de-test"}
JPEG = "data:image/jpeg;base64," + base64.b64encode(b"\xff\xd8\xff\xe0" + b"x" * 200).decode()
JPEG2 = "data:image/jpeg;base64," + base64.b64encode(b"\xff\xd8\xff\xe0" + b"y" * 200).decode()


def creer_personne(nom, modele):
    conn = main.db.connect()
    cur = conn.cursor()
    cur.execute("INSERT INTO personnes (nom, est_admin, actif, cree_le) VALUES (?, 0, 1, 'x')", (nom,))
    cur.execute("SELECT id FROM personnes WHERE nom = ?", (nom,))
    pid = cur.fetchone()[0]
    code = main.donner_un_code_libre(cur, pid)
    cur.execute(
        "INSERT INTO velos (nom, type, marque, modele, annee, actif, personne_id) VALUES (?, 'vtt_electrique', 'Autre', ?, 2024, 1, ?)",
        ("Vélo de " + nom, modele, pid))
    cur.execute("SELECT id FROM velos WHERE personne_id = ?", (pid,))
    vid = cur.fetchone()[0]
    conn.commit()
    conn.close()
    return {"x-code-acces": code}, vid


def test_la_cle_ignore_accents_majuscules_et_ponctuation():
    assert main.cle_piece_image("Maxxis Minion DHF 29 x 2,5") == main.cle_piece_image("maxxis  MINION dhf 29 x 2.5")
    assert main.cle_piece_image("Dérailleur Shimano XT") == "derailleur shimano xt"
    assert main.cle_piece_image("   ") == ""


def test_une_image_ajoutee_est_vue_par_une_autre_personne_avec_un_autre_velo():
    julie, vid_julie = creer_personne("Julie", "Autre modele")
    r = client.put("/api/pieces-images", headers=julie,
                   json={"velo_id": vid_julie, "nom": "Maxxis Minion DHF 29 x 2,5", "image": JPEG})
    assert r.status_code == 200, r.text
    d = client.post("/api/pieces-images/lire", headers=MATH,
                    json={"velo_id": 1, "noms": ["maxxis minion dhf 29 x 2.5", "Pièce inconnue"]}).json()
    assert d["est_admin"] is True
    assert d["images"] == {"maxxis minion dhf 29 x 2.5": JPEG}


def test_une_autre_personne_ne_remplace_pas_mais_l_administrateur_oui():
    paul, vid_paul = creer_personne("Paul", "Encore un modele")
    r = client.put("/api/pieces-images", headers=paul,
                   json={"velo_id": vid_paul, "nom": "Maxxis Minion DHF 29 x 2.5", "image": JPEG2})
    assert r.status_code == 403
    r = client.put("/api/pieces-images", headers=MATH,
                   json={"velo_id": 1, "nom": "Maxxis Minion DHF 29 x 2.5", "image": JPEG2})
    assert r.status_code == 200, r.text
    d = client.post("/api/pieces-images/lire", headers=paul,
                    json={"velo_id": vid_paul, "noms": ["Maxxis Minion DHF 29 x 2,5"]}).json()
    assert d["est_admin"] is False
    assert d["images"]["Maxxis Minion DHF 29 x 2,5"] == JPEG2


def test_images_refusees():
    r = client.put("/api/pieces-images", headers=MATH, json={"velo_id": 1, "nom": "X", "image": "data:text/html;base64,AAAA" + "A" * 40})
    assert r.status_code == 400
    r = client.put("/api/pieces-images", headers=MATH, json={"velo_id": 1, "nom": "!!!", "image": JPEG})
    assert r.status_code == 400
    r = client.put("/api/pieces-images", json={"velo_id": 1, "nom": "X", "image": JPEG})
    assert r.status_code in (401, 403)


def test_le_vélo_d_un_autre_reste_introuvable():
    julie, vid_julie = creer_personne("Marie", "Modele Marie")
    r = client.post("/api/pieces-images/lire", headers=julie, json={"velo_id": 1, "noms": ["X"]})
    assert r.status_code == 404


def test_retirer_est_reserve_a_l_administrateur():
    luc, vid_luc = creer_personne("Luc", "Modele Luc")
    r = client.delete("/api/pieces-images", headers=luc, params={"velo_id": vid_luc, "nom": "Maxxis Minion DHF 29 x 2.5"})
    assert r.status_code == 403
    r = client.delete("/api/pieces-images", headers=MATH, params={"velo_id": 1, "nom": "Maxxis Minion DHF 29 x 2,5"})
    assert r.status_code == 200
    d = client.post("/api/pieces-images/lire", headers=MATH, json={"velo_id": 1, "noms": ["Maxxis Minion DHF 29 x 2.5"]}).json()
    assert d["images"] == {}
