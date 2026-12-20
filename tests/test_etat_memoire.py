"""Tests de la mémoire du calcul d'usure : même résultat qu'avant, et les gros champs ne sont relus que si
quelque chose a changé. Aucun appel réel au réseau."""
import json
import os
import sys
import time
from pathlib import Path

os.environ["CODE_ACCES"] = "code-de-test"
os.environ["SQLITE_PATH"] = "/tmp/test_etat_memoire.db"
if os.path.exists("/tmp/test_etat_memoire.db"):
    os.remove("/tmp/test_etat_memoire.db")
os.environ.pop("DATABASE_URL", None)

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import main
import pytest
from fastapi.testclient import TestClient

main.pluie_pause_jusqua = time.time() + 10 ** 9
ENTETE = {"x-code-acces": "code-de-test"}
LECTURES = []


def trace(n=40):
    return json.dumps([[43.1 + i * 0.001, 2.1 + i * 0.001, i * 10, 300.0 + i, 150] for i in range(n)])


def ajouter_sortie(debut, km=20.0, terrain="mixte", bosch=None, surfaces=None, pluie=None, nb_points=40):
    conn = main.db.connect()
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO sorties (velo_id, debut, distance_km, denivele_pos, denivele_neg, terrain, trace, surfaces, "
        "donnees_bosch, pluie_mm, temperature_c) VALUES (1, ?, ?, 300, 300, ?, ?, ?, ?, ?, 12)",
        (debut, km, terrain, trace(nb_points), surfaces, json.dumps(bosch) if bosch else None, pluie))
    conn.commit()
    cur.execute("SELECT id FROM sorties WHERE debut = ? AND velo_id = 1", (debut,))
    identifiant = cur.fetchone()[0]
    conn.close()
    return identifiant


def modifier(sql, parametres=()):
    conn = main.db.connect()
    conn.cursor().execute(sql, parametres)
    conn.commit()
    conn.close()


@pytest.fixture(autouse=True)
def propre(monkeypatch):
    main.SORTIES_USURE_MEMOIRE.clear()
    modifier("DELETE FROM sorties")
    LECTURES.clear()
    vrai = main.preparer_sorties_usure

    def espion(sorties, reglages):
        LECTURES.append(len(sorties))
        return vrai(sorties, reglages)

    monkeypatch.setattr(main, "preparer_sorties_usure", espion)
    yield
    main.SORTIES_USURE_MEMOIRE.clear()


@pytest.fixture()
def client():
    with TestClient(main.app, base_url="https://x.onrender.com") as c:
        yield c


def etat(client):
    reponse = client.get("/api/etat?velo_id=1", headers=ENTETE)
    assert reponse.status_code == 200
    return reponse.json()


def pourcentages(donnees):
    return {c["id"]: (c["pourcentage_usure"], c["km_usure"]) for c in donnees["composants"]}


def sans_memoire(client):
    """Le même état, calculé comme avant : mémoire vidée."""
    main.SORTIES_USURE_MEMOIRE.clear()
    return etat(client)


def test_meme_resultat_avec_et_sans_memoire(client):
    ajouter_sortie("2026-12-01T09:00:00", 30.0, "sentier", bosch={"puissance_moy": 180, "cadence_moy": 70}, pluie=4.0)
    ajouter_sortie("2026-12-05T09:00:00", 12.0, "route", surfaces="rrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrr")
    ajouter_sortie("2026-12-09T09:00:00", 55.0, "mixte", bosch={"puissance_moy": 240})
    premier = etat(client)
    second = etat(client)
    assert pourcentages(premier) == pourcentages(second)
    assert pourcentages(sans_memoire(client)) == pourcentages(premier)


def test_gros_champs_relus_une_seule_fois_si_rien_ne_change(client):
    ajouter_sortie("2026-12-01T09:00:00")
    ajouter_sortie("2026-12-02T09:00:00")
    etat(client)
    assert LECTURES == [2]
    etat(client)
    etat(client)
    assert LECTURES == [2]


@pytest.mark.parametrize("changement", [
    "UPDATE sorties SET terrain = 'sentier' WHERE debut = '2026-12-01T09:00:00'",
    "UPDATE sorties SET surfaces = 'ssssssssssssssssssssssssssssssssssssssss' WHERE debut = '2026-12-01T09:00:00'",
    "UPDATE sorties SET pluie_mm = 9.5 WHERE debut = '2026-12-01T09:00:00'",
    "UPDATE sorties SET temperature_c = 2 WHERE debut = '2026-12-01T09:00:00'",
    "UPDATE sorties SET donnees_bosch = '{\"puissance_moy\": 300}' WHERE debut = '2026-12-01T09:00:00'",
    "UPDATE sorties SET distance_km = 99 WHERE debut = '2026-12-01T09:00:00'",
    "DELETE FROM sorties WHERE debut = '2026-12-02T09:00:00'",
])
def test_un_changement_force_la_relecture(client, changement):
    ajouter_sortie("2026-12-01T09:00:00")
    ajouter_sortie("2026-12-02T09:00:00")
    etat(client)
    assert len(LECTURES) == 1
    modifier(changement)
    apres = etat(client)
    assert len(LECTURES) == 2
    assert pourcentages(apres) == pourcentages(sans_memoire(client))


def test_nouvelle_sortie_et_nouveau_trace(client):
    ajouter_sortie("2026-12-01T09:00:00")
    etat(client)
    ajouter_sortie("2026-12-03T09:00:00", nb_points=60)
    apres = etat(client)
    assert LECTURES == [1, 2]
    assert pourcentages(apres) == pourcentages(sans_memoire(client))


def test_un_changement_de_reglage_force_la_relecture(client):
    ajouter_sortie("2026-12-01T09:00:00", bosch={"puissance_moy": 200})
    etat(client)
    modifier("DELETE FROM reglages WHERE cle = 'puissance_reference'")
    modifier("INSERT INTO reglages (cle, valeur) VALUES ('puissance_reference', 250)")
    etat(client)
    assert len(LECTURES) == 2


def test_la_memoire_ne_garde_pas_les_gros_champs(client):
    ajouter_sortie("2026-12-01T09:00:00", bosch={"puissance_moy": 200}, surfaces="rrrr")
    etat(client)
    _, legeres = main.SORTIES_USURE_MEMOIRE[1][0], main.SORTIES_USURE_MEMOIRE[1][1]
    ligne = legeres[0][0]
    assert ligne[5] is None and ligne[6] is None and ligne[7] is None
    assert ligne[1] == 20.0 and ligne[4] == "mixte"


def test_un_vide_de_sorties_fonctionne(client):
    donnees = etat(client)
    assert donnees["composants"]
    assert etat(client)["composants"] == donnees["composants"]
