"""Tests des pièces et références partagées par modèle de vélo."""
import os
import sys
import time
from pathlib import Path

os.environ["CODE_ACCES"] = "code-de-test"
os.environ["SQLITE_PATH"] = "/tmp/test_pieces_modele.db"
if os.path.exists("/tmp/test_pieces_modele.db"):
    os.remove("/tmp/test_pieces_modele.db")
os.environ.pop("DATABASE_URL", None)

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import main
from fastapi.testclient import TestClient

main.pluie_pause_jusqua = time.time() + 10 ** 9
client = TestClient(main.app)
MATH = {"x-code-acces": "code-de-test"}


def test_la_cle_ignore_accents_parentheses_et_majuscules():
    assert main.cle_modele_velo("Cube", "Stereo Hybrid ONE44 EXC 800 (Bosch)", 2025) == main.CLE_MODELE_CUBE_EXC
    assert main.cle_modele_velo("CUBE", "stéréo hybrid one44 exc 800", "2025") == main.CLE_MODELE_CUBE_EXC
    assert main.cle_modele_velo("", "x", 2025) == ""


def test_math_voit_les_pieces_de_depart():
    r = client.get("/api/pieces-modele", params={"velo_id": 1}, headers=MATH)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["est_admin"] is True
    refs = {p["reference"] for p in d["pieces"]}
    assert "803-00-933" in refs and "Y8JA98010" in refs
    assert any(p["statut"] == "a_verifier" for p in d["pieces"])


def test_semer_ne_double_pas():
    avant = len(client.get("/api/pieces-modele", params={"velo_id": 1}, headers=MATH).json()["pieces"])
    conn = main.db.connect()
    cur = conn.cursor()
    main.semer_pieces_depart(cur)
    conn.commit()
    conn.close()
    apres = len(client.get("/api/pieces-modele", params={"velo_id": 1}, headers=MATH).json()["pieces"])
    assert avant == apres


def creer_personne(nom):
    conn = main.db.connect()
    cur = conn.cursor()
    cur.execute("INSERT INTO personnes (nom, est_admin, actif, cree_le) VALUES (?, 0, 1, 'x')", (nom,))
    cur.execute("SELECT id FROM personnes WHERE nom = ?", (nom,))
    pid = cur.fetchone()[0]
    code = main.donner_un_code_libre(cur, pid)
    cur.execute(
        "INSERT INTO velos (nom, type, marque, modele, annee, actif, personne_id) VALUES (?, 'vtt_electrique', 'Cube', 'Stereo Hybrid ONE44 EXC 800', 2025, 1, ?)",
        ("Vélo de " + nom, pid))
    cur.execute("SELECT id FROM velos WHERE personne_id = ?", (pid,))
    vid = cur.fetchone()[0]
    conn.commit()
    conn.close()
    return {"x-code-acces": code}, vid


def test_un_autre_utilisateur_complete_pour_tout_le_monde():
    entete, vid = creer_personne("Julie")
    d = client.get("/api/pieces-modele", params={"velo_id": vid}, headers=entete).json()
    assert d["est_admin"] is False
    cible = next(p for p in d["pieces"] if p["nom"] == "Partie haute du jeu de direction")
    r = client.put("/api/pieces-modele/%d" % cible["id"], headers=entete,
                   json={"velo_id": vid, "reference": "ZS56-TEST", "marque": "Acros"})
    assert r.status_code == 200, r.text
    vu_par_math = client.get("/api/pieces-modele", params={"velo_id": 1}, headers=MATH).json()["pieces"]
    modif = next(p for p in vu_par_math if p["id"] == cible["id"])
    assert modif["reference"] == "ZS56-TEST" and modif["statut"] == "propose"
    # Julie ne peut pas toucher une pièce confirmée
    confirmee = next(p for p in d["pieces"] if p["reference"] == "803-00-933")
    r = client.put("/api/pieces-modele/%d" % confirmee["id"], headers=entete,
                   json={"velo_id": vid, "reference": "FAUX"})
    assert r.status_code == 403
    # ni confirmer, ni supprimer
    assert client.post("/api/pieces-modele/%d/confirmer" % cible["id"], params={"velo_id": vid}, headers=entete).status_code == 403
    assert client.delete("/api/pieces-modele/%d" % cible["id"], params={"velo_id": vid}, headers=entete).status_code == 403
    # Math confirme
    assert client.post("/api/pieces-modele/%d/confirmer" % cible["id"], params={"velo_id": 1}, headers=MATH).status_code == 200
    vu = client.get("/api/pieces-modele", params={"velo_id": vid}, headers=entete).json()["pieces"]
    assert next(p for p in vu if p["id"] == cible["id"])["statut"] == "ok"


def test_ajout_de_piece_et_modele_different():
    entete, vid = creer_personne("Paul")
    r = client.post("/api/pieces-modele", headers=entete,
                    json={"velo_id": vid, "categorie": "selle", "nom": "Collier de selle", "reference": "COL-1"})
    assert r.status_code == 200
    d = client.get("/api/pieces-modele", params={"velo_id": vid}, headers=entete).json()["pieces"]
    assert any(p["nom"] == "Collier de selle" and p["statut"] == "propose" for p in d)
    # Un vélo d'un autre modèle ne voit pas ces pièces
    conn = main.db.connect()
    cur = conn.cursor()
    cur.execute("UPDATE velos SET modele = 'Autre modèle' WHERE id = ?", (vid,))
    conn.commit()
    conn.close()
    d = client.get("/api/pieces-modele", params={"velo_id": vid}, headers=entete).json()["pieces"]
    assert d == []


def test_vélo_d_un_autre_introuvable_et_lien_refuse():
    entete, vid = creer_personne("Luc")
    assert client.get("/api/pieces-modele", params={"velo_id": 1}, headers=entete).status_code == 404
    r = client.post("/api/pieces-modele", headers=entete,
                    json={"velo_id": vid, "categorie": "selle", "nom": "X", "lien": "http://pas-securise"})
    assert r.status_code == 400


def test_compteur_a_confirmer_pour_math_seulement():
    entete, vid = creer_personne("Zoe")
    d = client.get("/api/pieces-modele", params={"velo_id": vid}, headers=entete).json()
    cible = next(p for p in d["pieces"] if p["statut"] == "a_verifier")
    avant = client.get("/api/pieces-modele/a-confirmer", params={"velo_id": 1}, headers=MATH).json()
    r = client.put("/api/pieces-modele/%d" % cible["id"], headers=entete,
                   json={"velo_id": vid, "reference": "ZOE-REF"})
    assert r.status_code == 200, r.text
    apres = client.get("/api/pieces-modele/a-confirmer", params={"velo_id": 1}, headers=MATH).json()
    assert apres["est_admin"] is True
    assert apres["total"] == avant["total"] + 1
    assert apres["par_categorie"][cible["categorie"]] == avant["par_categorie"].get(cible["categorie"], 0) + 1
    # Zoe ne voit aucune pastille
    zoe = client.get("/api/pieces-modele/a-confirmer", params={"velo_id": vid}, headers=entete).json()
    assert zoe["total"] == 0 and zoe["est_admin"] is False
    # Math confirme : le compteur redescend
    assert client.post("/api/pieces-modele/%d/confirmer" % cible["id"], params={"velo_id": 1}, headers=MATH).status_code == 200
    fin = client.get("/api/pieces-modele/a-confirmer", params={"velo_id": 1}, headers=MATH).json()
    assert fin["total"] == avant["total"]
