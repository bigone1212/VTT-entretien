"""Tests des notifications sur le téléphone. Aucun appel réel au réseau."""
import base64
import os
import sys
import time
from pathlib import Path

os.environ["CODE_ACCES"] = "code-de-test"
os.environ["SQLITE_PATH"] = "/tmp/test_notifications.db"
if os.path.exists("/tmp/test_notifications.db"):
    os.remove("/tmp/test_notifications.db")
os.environ.pop("DATABASE_URL", None)

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import main
import requests
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient

main.pluie_pause_jusqua = time.time() + 10 ** 9
ENTETE = {"x-code-acces": "code-de-test"}
ADRESSE = "https://fcm.googleapis.com/fcm/send/abc123"


def texte(octets):
    return base64.urlsafe_b64encode(octets).rstrip(b"=").decode()


def abonnement(adresse=ADRESSE):
    cle = ec.generate_private_key(ec.SECP256R1()).public_key().public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    return {"endpoint": adresse, "p256dh": texte(cle), "auth": texte(os.urandom(16))}


def test_seules_les_adresses_des_navigateurs_sont_acceptees():
    for bonne in [ADRESSE, "https://web.push.apple.com/x", "https://updates.push.services.mozilla.com/x"]:
        assert main.adresse_notif_valide(bonne)
    for mauvaise in ["http://fcm.googleapis.com/x", "https://exemple.com/x", "https://localhost/x",
                     "https://fcm.googleapis.com.exemple.com/x", "https://moi@fcm.googleapis.com/x",
                     "https://fcm.googleapis.com:8443/x", "https://fcm.googleapis.com:abc/x"]:
        assert not main.adresse_notif_valide(mauvaise)


def test_abonnement_envoi_et_retrait(monkeypatch):
    envois = []

    class Reponse:
        status_code = 201
        reason = "Created"
        text = ""
        headers = {}

    reponse = Reponse()

    def faux_post(self_ou_url, *args, **kwargs):
        envois.append(kwargs)
        return reponse

    monkeypatch.setattr(requests, "post", faux_post)
    monkeypatch.setattr(requests.Session, "post", faux_post)

    with TestClient(main.app, base_url="https://x.onrender.com") as c:
        assert c.get("/api/notifications/cle").status_code == 401
        cle = c.get("/api/notifications/cle", headers=ENTETE).json()["cle"]
        assert len(cle) == 87
        assert c.get("/api/notifications/cle", headers=ENTETE).json()["cle"] == cle

        assert c.put("/api/notifications/abonnement", headers=ENTETE,
                     json=abonnement("https://exemple.com/pirate")).status_code == 400
        donnees = abonnement()
        for _ in range(2):  # deux fois : un seul abonnement gardé
            assert c.put("/api/notifications/abonnement", headers=ENTETE, json=donnees).status_code == 200

        envoyer = lambda: c.post("/api/notifications/envoyer", headers=ENTETE, json={"message": "Bonjour"})
        assert envoyer().json() == {"envoyes": 1, "echecs": 0}
        assert envois[0]["headers"]["authorization"].startswith("vapid")
        assert envois[0]["headers"]["ttl"] == str(3 * 24 * 3600)

        reponse.status_code = 410  # téléphone désabonné : retiré de la liste
        assert envoyer().json() == {"envoyes": 0, "echecs": 0}
        reponse.status_code = 201
        assert envoyer().json() == {"envoyes": 0, "echecs": 0}

        assert c.put("/api/notifications/abonnement", headers=ENTETE, json=donnees).status_code == 200
        assert c.post("/api/notifications/retirer", headers=ENTETE, json={"endpoint": ADRESSE}).status_code == 200
        assert envoyer().json() == {"envoyes": 0, "echecs": 0}


def test_seul_l_administrateur_peut_envoyer():
    with TestClient(main.app, base_url="https://x.onrender.com") as c:
        personne = c.post("/api/personnes", headers=ENTETE, json={"nom": "Invité"}).json()
        invite = {"x-code-acces": personne["code"]}
        assert c.post("/api/notifications/envoyer", headers=invite,
                      json={"message": "Salut"}).status_code == 403
        assert c.put("/api/notifications/abonnement", headers=invite, json=abonnement()).status_code == 200


def test_service_worker_gere_les_notifications():
    assert "addEventListener('push'" in main.SERVICE_WORKER_JS
    assert "notificationclick" in main.SERVICE_WORKER_JS
    assert chr(92) not in main.SERVICE_WORKER_JS
