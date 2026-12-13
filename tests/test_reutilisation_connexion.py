"""Connexions PostgreSQL réutilisées (db.py), avec une fausse connexion : aucune base nécessaire."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.pop("DATABASE_URL", None)
import db


class Fausse:
    def __init__(self):
        self.closed = False
        self.coupee = False
        self.annulations = 0

    def rollback(self):
        if self.coupee:
            raise OSError("coupée")
        self.annulations += 1

    def execute(self, sql):
        if self.coupee:
            raise OSError("coupée")

    def close(self):
        self.closed = True


ouvertes = []


class FauxPsycopg:
    @staticmethod
    def connect(*args, **options):
        ouvertes.append(Fausse())
        return ouvertes[-1]


db.USE_PG = True
db.psycopg = FauxPsycopg

# Une connexion rangée est reprise, après annulation de ce qui n'était pas validé.
c = db.connect()
c.close()
c.close()
assert ouvertes[0].annulations == 1 and not ouvertes[0].closed and len(db._gardees) == 1
c = db.connect()
assert len(ouvertes) == 1 and c._conn is ouvertes[0]
c.close()

# Coupée par le serveur après un moment de repos : remplacée.
ouvertes[0].coupee = True
db._gardees[0] = (ouvertes[0], time.monotonic() - 60)
c = db.connect()
assert len(ouvertes) == 2 and ouvertes[0].closed
c.close()

# Restée trop longtemps au repos : remplacée.
db._gardees[0] = (ouvertes[1], time.monotonic() - db.REPOS_MAXI_S - 1)
c = db.connect()
assert len(ouvertes) == 3 and ouvertes[1].closed
c.close()

# Jamais plus de GARDEES_MAXI connexions gardées.
db._gardees.clear()
lot = [db.connect() for _ in range(db.GARDEES_MAXI + 3)]
for c in lot:
    c.close()
assert len(db._gardees) == db.GARDEES_MAXI

print("OK : connexions réutilisées, remplacées si coupées, nombre limité.")
