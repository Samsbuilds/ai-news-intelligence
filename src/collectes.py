"""Les collectes : des dossiers personnels où l'on range les articles que l'on choisit de garder.

L'historique garde tout automatiquement. Une collecte contient seulement ce que la personne y ajoute."""
import json
from datetime import datetime

from src.historique import cle
from src.memoire import _db, _verrou


def _base():
    db = _db()
    db.executescript("""
        CREATE TABLE IF NOT EXISTS collectes(id INTEGER PRIMARY KEY, cle TEXT UNIQUE, nom TEXT, cree TEXT);
        CREATE TABLE IF NOT EXISTS ranges(id INTEGER PRIMARY KEY, collecte INTEGER, type TEXT, titre TEXT, cree TEXT,
                                          contenu TEXT, UNIQUE(collecte, type, titre, contenu));
    """)
    return db


def maintenant() -> str:
    return datetime.now().isoformat(timespec="seconds")


def creer(nom: str) -> int:
    """Crée la collecte, ou retrouve celle qui a déjà ce nom."""
    nom = " ".join(nom.split())
    if not cle(nom):
        raise ValueError("Donne un nom à la collecte.")
    with _verrou, _base() as db:
        db.execute("INSERT OR IGNORE INTO collectes(cle, nom, cree) VALUES(?,?,?)", [cle(nom), nom, maintenant()])
        return db.execute("SELECT id FROM collectes WHERE cle=?", [cle(nom)]).fetchone()[0]


def liste() -> list[dict]:
    with _verrou, _base() as db:
        rangees = [dict(x) for x in db.execute("SELECT id, collecte, type, titre, cree FROM ranges ORDER BY id DESC")]
        return [{"id": c["id"], "cle": c["cle"], "nom": c["nom"], "cree": c["cree"],
                 "articles": [x for x in rangees if x["collecte"] == c["id"]]}
                for c in db.execute("SELECT * FROM collectes ORDER BY id DESC")]


def ranger(collecte: int, genre: str, titre: str, contenu: dict) -> bool:
    """Ajoute un article, une réponse ou un journal. Faux s'il y était déjà."""
    with _verrou, _base() as db:
        if not db.execute("SELECT 1 FROM collectes WHERE id=?", [collecte]).fetchone():
            raise ValueError("Cette collecte n'existe plus.")
        return db.execute("INSERT OR IGNORE INTO ranges(collecte, type, titre, cree, contenu) VALUES(?,?,?,?,?)",
                          [collecte, genre, titre, maintenant(), json.dumps(contenu, ensure_ascii=False)]).rowcount > 0


def lire(numero: int) -> dict | None:
    with _verrou, _base() as db:
        x = db.execute("SELECT type, contenu FROM ranges WHERE id=?", [numero]).fetchone()
    return x and {"type": x["type"], "contenu": json.loads(x["contenu"])}


def retirer(numero: int):
    with _verrou, _base() as db:
        db.execute("DELETE FROM ranges WHERE id=?", [numero])


def supprimer(collecte: int):
    with _verrou, _base() as db:
        db.execute("DELETE FROM ranges WHERE collecte=?", [collecte])
        db.execute("DELETE FROM collectes WHERE id=?", [collecte])
