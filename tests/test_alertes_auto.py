"""Tests des alertes automatiques (entretiens, vérifications, références, batterie). Aucun appel réel au réseau."""
import base64
import json
import os
import sys
import time
from pathlib import Path

os.environ["CODE_ACCES"] = "code-de-test"
os.environ["SQLITE_PATH"] = "/tmp/test_alertes_auto.db"
if os.path.exists("/tmp/test_alertes_auto.db"):
    os.remove("/tmp/test_alertes_auto.db")
os.environ.pop("DATABASE_URL", None)

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import main
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient

main.pluie_pause_jusqua = time.time() + 10 ** 9
ENTETE = {"x-code-acces": "code-de-test"}
ADRESSE = "https://fcm.googleapis.com/fcm/send/alertes1"

ENVOIS = []
RESULTAT = {"v": "ok"}
ETAT = {"composants": []}
BATTERIE = {"niveau": 80}


def texte(octets):
    return base64.urlsafe_b64encode(octets).rstrip(b"=").decode()


def abonnement(adresse=ADRESSE):
    cle = ec.generate_private_key(ec.SECP256R1()).public_key().public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    return {"endpoint": adresse, "p256dh": texte(cle), "auth": texte(os.urandom(16))}


def piece(identifiant, nom, pourcentage, verification=False):
    return {"id": identifiant, "nom": nom, "pourcentage_usure": pourcentage, "verification": verification}


@pytest.fixture(autouse=True)
def faux_monde(monkeypatch):
    ENVOIS.clear()
    RESULTAT["v"] = "ok"
    ETAT["composants"] = []
    BATTERIE["niveau"] = 80

    def faux_envoi(abonne, contenu, cle_privee):
        ENVOIS.append(json.loads(contenu))
        return RESULTAT["v"]

    monkeypatch.setattr(main, "envoyer_une_notification", faux_envoi)
    monkeypatch.setattr(main, "calculer_etat_velo", lambda velo_id, personne_id: {"composants": list(ETAT["composants"])})
    monkeypatch.setattr(main, "lire_niveau_batterie", lambda cursor, velo_id: {"estimation": {"niveau": BATTERIE["niveau"]}})
    monkeypatch.setattr(main, "rafraichir_bosch", lambda personnes: None)
    conn = main.db.connect()
    cur = conn.cursor()
    cur.execute("DELETE FROM notifications_auto")
    cur.execute("DELETE FROM abonnements_notif")
    cur.execute("DELETE FROM pieces_modele WHERE statut = 'propose'")
    conn.commit()
    conn.close()
    main.CONTROLE_NOTIF_DERNIER["matin"] = 0.0
    main.CONTROLE_NOTIF_DERNIER["soir"] = 0.0


@pytest.fixture()
def client():
    with TestClient(main.app, base_url="https://x.onrender.com") as c:
        yield c


def abonner(client, adresse=ADRESSE, entete=ENTETE):
    assert client.put("/api/notifications/abonnement", headers=entete, json=abonnement(adresse)).status_code == 200


def textes():
    return [m["texte"] for m in ENVOIS]


def test_matin_groupe_puis_ne_repete_pas(client):
    abonner(client)
    ETAT["composants"] = [piece(1, "Chaîne", 90), piece(2, "Contrôle des freins", 120, verification=True),
                          piece(3, "Pneu", 40)]
    main.lancer_controle_notifications("matin")
    assert textes() == ["1 vérification à faire, 1 entretien à prévoir"]
    assert ENVOIS[0]["titre"] == "Maillons"

    ENVOIS.clear()
    main.lancer_controle_notifications("matin")
    assert ENVOIS == []


def test_une_seule_piece_est_nommee_et_le_rouge_est_signale_apres_l_orange(client):
    abonner(client)
    ETAT["composants"] = [piece(1, "Chaîne", 90)]
    main.lancer_controle_notifications("matin")
    assert textes() == ["Chaîne : entretien à prévoir"]

    ENVOIS.clear()
    ETAT["composants"] = [piece(1, "Chaîne", 105)]
    main.lancer_controle_notifications("matin")
    assert textes() == ["Chaîne : entretien à faire"]

    ENVOIS.clear()
    main.lancer_controle_notifications("matin")
    assert ENVOIS == []


def test_une_piece_entretenue_est_rearmee(client):
    abonner(client)
    ETAT["composants"] = [piece(1, "Chaîne", 105)]
    main.lancer_controle_notifications("matin")
    assert textes() == ["Chaîne : entretien à faire"]

    ETAT["composants"] = [piece(1, "Chaîne", 5)]  # remplacée
    ENVOIS.clear()
    main.lancer_controle_notifications("matin")
    assert ENVOIS == []

    ETAT["composants"] = [piece(1, "Chaîne", 90)]  # elle s'use de nouveau
    main.lancer_controle_notifications("matin")
    assert textes() == ["Chaîne : entretien à prévoir"]


def test_un_envoi_rate_n_est_pas_retenu(client):
    abonner(client)
    ETAT["composants"] = [piece(1, "Chaîne", 105)]
    RESULTAT["v"] = "echec"
    main.lancer_controle_notifications("matin")
    ENVOIS.clear()
    RESULTAT["v"] = "ok"
    main.lancer_controle_notifications("matin")
    assert textes() == ["Chaîne : entretien à faire"]


def test_sans_telephone_abonne_rien_n_est_envoye_ni_retenu(client):
    ETAT["composants"] = [piece(1, "Chaîne", 105)]
    resume = main.lancer_controle_notifications("matin")
    assert resume["personnes"] == 0 and ENVOIS == []
    conn = main.db.connect()
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM notifications_auto")
    assert cur.fetchone()[0] == 0
    conn.close()


def test_references_a_confirmer_pour_l_administrateur(client):
    abonner(client)
    conn = main.db.connect()
    cur = conn.cursor()

    def ajouter(nom):
        cur.execute("INSERT INTO pieces_modele (cle_modele, categorie, nom, statut) VALUES ('m', 'c', ?, 'propose')", (nom,))
        conn.commit()

    ajouter("A")
    ajouter("B")
    main.lancer_controle_notifications("matin")
    assert textes() == ["2 références de pièces à confirmer"]

    ENVOIS.clear()
    main.lancer_controle_notifications("matin")
    assert ENVOIS == []

    ajouter("C")
    main.lancer_controle_notifications("matin")
    assert textes() == ["3 références de pièces à confirmer"]

    ENVOIS.clear()
    cur.execute("DELETE FROM pieces_modele WHERE nom = 'C'")
    conn.commit()
    main.lancer_controle_notifications("matin")  # moins qu'avant : silence
    assert ENVOIS == []
    ajouter("D")
    main.lancer_controle_notifications("matin")  # de nouveau 3 : nouvelle alerte
    assert textes() == ["3 références de pièces à confirmer"]
    conn.close()


def test_references_pas_pour_un_invite(client):
    personne = client.post("/api/personnes", headers=ENTETE, json={"nom": "Invité"}).json()
    invite = {"x-code-acces": personne["code"]}
    abonner(client, "https://fcm.googleapis.com/fcm/send/invite1", invite)
    conn = main.db.connect()
    cur = conn.cursor()
    cur.execute("INSERT INTO pieces_modele (cle_modele, categorie, nom, statut) VALUES ('m', 'c', 'A', 'propose')")
    conn.commit()
    conn.close()
    main.lancer_controle_notifications("matin")
    assert ENVOIS == []


def test_batterie_basse_le_soir_puis_rearmee_apres_recharge(client):
    abonner(client)
    BATTERIE["niveau"] = 25
    main.lancer_controle_notifications("soir")
    assert len(ENVOIS) == 1
    assert ENVOIS[0]["texte"].startswith("Batterie à environ 25 %")
    assert "toute la nuit" in ENVOIS[0]["texte"]

    ENVOIS.clear()
    BATTERIE["niveau"] = 20  # toujours basse : pas de rappel
    main.lancer_controle_notifications("soir")
    assert ENVOIS == []

    BATTERIE["niveau"] = 35  # un peu remontée mais sous le seuil de réarmement
    main.lancer_controle_notifications("soir")
    BATTERIE["niveau"] = 20
    main.lancer_controle_notifications("soir")
    assert ENVOIS == []

    BATTERIE["niveau"] = 90  # rechargée
    main.lancer_controle_notifications("soir")
    BATTERIE["niveau"] = 28
    main.lancer_controle_notifications("soir")
    assert len(ENVOIS) == 1 and "28 %" in ENVOIS[0]["texte"]


def test_batterie_correcte_ne_dit_rien_et_le_matin_ne_parle_pas_de_batterie(client):
    abonner(client)
    BATTERIE["niveau"] = 70
    main.lancer_controle_notifications("soir")
    assert ENVOIS == []
    BATTERIE["niveau"] = 10
    main.lancer_controle_notifications("matin")
    assert ENVOIS == []


def test_essai_force_signale_tout_sans_rien_consommer(client):
    abonner(client)
    ETAT["composants"] = [piece(1, "Chaîne", 105)]
    resume = main.lancer_controle_notifications("matin", forcer=True, seulement_personne=1)
    assert resume["lignes"] == ["Chaîne : entretien à faire"]
    ENVOIS.clear()
    main.lancer_controle_notifications("matin")  # la vraie alerte part toujours
    assert textes() == ["Chaîne : entretien à faire"]


def test_route_de_controle(client):
    assert client.post("/api/notifications/controle?moment=minuit").status_code == 400
    abonner(client)
    ETAT["composants"] = [piece(1, "Chaîne", 105)]
    reponse = client.post("/api/notifications/controle?moment=matin")
    assert reponse.json() == {"statut": "ok", "messages": 1}
    assert client.post("/api/notifications/controle?moment=matin").json() == {"statut": "deja_fait"}
    assert client.post("/api/notifications/controle?moment=soir").json()["statut"] == "ok"


def test_un_seul_calcul_par_jour_sauf_si_un_envoi_a_rate(client, monkeypatch):
    abonner(client)
    ETAT["composants"] = [piece(1, "Chaîne", 105)]
    appels = []
    vrai = main.preparer_alertes_matin
    monkeypatch.setattr(main, "preparer_alertes_matin", lambda personne_id, forcer=False: appels.append(1) or vrai(personne_id, forcer))

    RESULTAT["v"] = "echec"  # envoi raté : le deuxième essai doit refaire le calcul
    assert client.post("/api/notifications/controle?moment=matin").json()["statut"] == "ok"
    main.CONTROLE_NOTIF_DERNIER["matin"] = 0.0
    RESULTAT["v"] = "ok"
    assert client.post("/api/notifications/controle?moment=matin").json() == {"statut": "ok", "messages": 1}
    assert len(appels) == 2

    main.CONTROLE_NOTIF_DERNIER["matin"] = 0.0  # tout est parti : le troisième essai ne calcule plus rien
    assert client.post("/api/notifications/controle?moment=matin").json() == {"statut": "deja_fait"}
    assert len(appels) == 2


def test_route_d_essai_reservee_a_l_administrateur(client):
    personne = client.post("/api/personnes", headers=ENTETE, json={"nom": "Autre invité"}).json()
    invite = {"x-code-acces": personne["code"]}
    assert client.post("/api/notifications/controle-test", headers=invite).status_code == 403
    assert client.post("/api/notifications/controle-test").status_code == 401
    assert client.post("/api/notifications/controle-test", headers=ENTETE).status_code == 409  # pas de téléphone

    abonner(client)
    reponse = client.post("/api/notifications/controle-test", headers=ENTETE)
    assert reponse.status_code == 200
    assert reponse.json()["lignes"] == ["Essai des alertes : rien à signaler pour le moment."]

    ETAT["composants"] = [piece(1, "Chaîne", 105)]
    BATTERIE["niveau"] = 15
    lignes = client.post("/api/notifications/controle-test", headers=ENTETE).json()["lignes"]
    assert lignes[0] == "Chaîne : entretien à faire"
    assert lignes[1].startswith("Batterie à environ 15 %")


def test_le_bouton_d_essai_est_dans_la_page():
    source = Path(main.__file__).read_text(encoding="utf-8")
    assert 'id="boutonEssaiAlertes"' in source
    assert source.count("/api/notifications/controle-test") >= 4
