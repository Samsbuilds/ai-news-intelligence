"""L'historique : les sujets cherchés, et les journaux et dossiers déjà faits."""
import json
from datetime import datetime

from src import memoire, rag
from src.memoire import _db, _verrou


def cle(sujet: str) -> str:
    return " ".join(rag.sans_accents(sujet).split())


def _base():
    db = _db()
    db.executescript("""
        CREATE TABLE IF NOT EXISTS sujets(cle TEXT PRIMARY KEY, nom TEXT, vu TEXT);
        CREATE TABLE IF NOT EXISTS documents(id INTEGER PRIMARY KEY, type TEXT, cle TEXT, cree TEXT, contenu TEXT);
    """)
    return db


def noter(sujet: str):
    """Retient un sujet cherché (ou le remonte en tête s'il existe déjà)."""
    if cle(sujet):
        with _verrou, _base() as db:
            db.execute("INSERT INTO sujets VALUES(?,?,?) ON CONFLICT(cle) DO UPDATE SET vu=excluded.vu",
                       [cle(sujet), sujet.strip(), datetime.now().isoformat(timespec="seconds")])


def garder(genre: str, sujet: str, contenu: dict) -> int:
    """Enregistre un journal ou un dossier pour pouvoir le rouvrir."""
    if sujet:
        noter(sujet)
    with _verrou, _base() as db:
        return db.execute("INSERT INTO documents(type, cle, cree, contenu) VALUES(?,?,?,?)",
                          [genre, cle(sujet), datetime.now().isoformat(timespec="seconds"),
                           json.dumps(contenu, ensure_ascii=False)]).lastrowid


def liste() -> list[dict]:
    """Un sujet par ligne, le plus récent d'abord, avec ses documents. Clé vide : journaux sur tous les sujets."""
    lignes = {}
    for a in memoire.articles():
        if not a["link"].startswith("https://example.com/") and cle(a["topic"] or ""):
            x = lignes.setdefault(cle(a["topic"]), {"cle": cle(a["topic"]), "nom": a["topic"], "vu": "", "articles": 0, "id": 0, "documents": []})
            x["articles"] += 1
            x["id"] = max(x["id"], a["id"])
    with _verrou, _base() as db:
        for s in db.execute("SELECT * FROM sujets"):
            x = lignes.setdefault(s["cle"], {"cle": s["cle"], "articles": 0, "id": 0, "documents": []})
            x.update(nom=s["nom"], vu=s["vu"])
        for d in db.execute("SELECT id, type, cle, cree FROM documents ORDER BY id DESC"):
            x = lignes.setdefault(d["cle"], {"cle": d["cle"], "nom": "Tous mes sujets", "vu": d["cree"], "articles": 0, "id": 0, "documents": []})
            x["documents"].append({"id": d["id"], "type": d["type"], "cree": d["cree"]})
    return sorted(lignes.values(), key=lambda x: (x["vu"], x["id"]), reverse=True)


def document(numero: int) -> dict | None:
    with _verrou, _base() as db:
        d = db.execute("SELECT * FROM documents WHERE id=?", [numero]).fetchone()
    return d and {"type": d["type"], "contenu": json.loads(d["contenu"])}


def supprimer_document(numero: int):
    with _verrou, _base() as db:
        db.execute("DELETE FROM documents WHERE id=?", [numero])


def supprimer_sujet(c: str):
    """Retire le sujet, ses articles et ses documents."""
    ids = [a["id"] for a in memoire.articles() if c and cle(a["topic"] or "") == c]
    with _verrou, _base() as db:
        db.executemany("DELETE FROM passages WHERE article_id=?", [[i] for i in ids])
        db.executemany("DELETE FROM articles WHERE id=?", [[i] for i in ids])
        db.execute("DELETE FROM documents WHERE cle=?", [c])
        db.execute("DELETE FROM sujets WHERE cle=?", [c])
