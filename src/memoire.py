"""Mémoire du projet : une petite base vectorielle faite maison (SQLite + NumPy).

- table `articles` : les articles de tous les jours (l'historique) ;
- table `passages` : chaque article découpé en passages, avec le vecteur de chaque passage.
La recherche compare le vecteur de la question à tous les passages (similarité cosinus).
"""
import re
import sqlite3
import threading

import numpy as np

import config
from src.embeddings import article_text, embed, nom

_verrou = threading.RLock()
CHAMPS = ["title", "summary", "content", "source", "link", "published", "day",
          "topic", "category", "sentiment", "sentiment_score"]


def _db():
    db = sqlite3.connect(config.DB_FILE)
    db.row_factory = sqlite3.Row
    db.executescript("""
        CREATE TABLE IF NOT EXISTS articles(
            id INTEGER PRIMARY KEY, title TEXT, summary TEXT, content TEXT, source TEXT, link TEXT UNIQUE,
            published TEXT, day TEXT, topic TEXT, category TEXT, sentiment TEXT, sentiment_score REAL);
        CREATE TABLE IF NOT EXISTS passages(
            id INTEGER PRIMARY KEY, article_id INTEGER, rang INTEGER, texte TEXT, modele TEXT, vecteur BLOB);
    """)
    return db


CLASSEMENT = 2  # à augmenter quand les thèmes de classifier.py changent


def reclasser(categories):
    """Une seule fois après une mise à jour : remet les anciens articles dans les nouveaux thèmes."""
    with _verrou, _db() as db:
        if db.execute("PRAGMA user_version").fetchone()[0] >= CLASSEMENT:
            return
        lignes = db.execute("SELECT article_id, vecteur FROM passages WHERE rang=0 AND modele=? AND article_id IN "
                            "(SELECT id FROM articles WHERE link NOT LIKE 'https://example.com/%')", [nom()]).fetchall()
        if lignes and nom() != "hachage de n-grammes":
            v = np.stack([np.frombuffer(x["vecteur"], dtype=np.float32) for x in lignes])
            db.executemany("UPDATE articles SET category=? WHERE id=?", [(c, x["article_id"]) for c, x in zip(categories(v), lignes)])
        db.execute(f"PRAGMA user_version={CLASSEMENT}")
        return bool(lignes)


def decouper(texte: str, taille: int = 700) -> list[str]:
    """Découpe un texte en passages d'environ `taille` caractères, sans couper les phrases."""
    passages, courant = [], ""
    for phrase in re.split(r"(?<=[.!?])\s+", texte.strip()):
        if courant and len(courant) + len(phrase) > taille:
            passages.append(courant)
            courant = phrase
        else:
            courant = f"{courant} {phrase}".strip()
    return passages + [courant] if courant else passages


def _indexer(db, articles: list[dict]):
    """Calcule et range les vecteurs. Le passage 0 (titre + chapeau) représente l'article."""
    lignes = []
    for a in articles:
        textes = [article_text(a)] + decouper(a.get("content") or "")[:7]  # le début suffit, et la collecte reste rapide
        lignes += [(a["id"], rang, t) for rang, t in enumerate(textes)]
    if not lignes:
        return
    # On ajoute le titre à chaque passage : un passage isolé garde ainsi son contexte
    titres = {a["id"]: a["title"] for a in articles}
    vecteurs = embed([t if rang == 0 else f"{titres[i]}. {t}" for i, rang, t in lignes])
    db.executemany("INSERT INTO passages(article_id, rang, texte, modele, vecteur) VALUES(?,?,?,?,?)",
                   [(i, r, t, nom(), v.tobytes()) for (i, r, t), v in zip(lignes, vecteurs)])


def ajouter(articles: list[dict]) -> int:
    """Ajoute les nouveaux articles (sans doublon de lien) et renvoie leur nombre."""
    with _verrou, _db() as db:
        nouveaux = []
        for a in articles:
            cur = db.execute(f"INSERT OR IGNORE INTO articles({','.join(CHAMPS)}) "
                             f"VALUES({','.join('?' * len(CHAMPS))})", [a.get(c) for c in CHAMPS])
            if cur.rowcount:
                nouveaux.append({**a, "id": cur.lastrowid})
        _indexer(db, nouveaux)
        return len(nouveaux)


def articles() -> list[dict]:
    with _verrou, _db() as db:
        return [dict(r) for r in db.execute("SELECT * FROM articles ORDER BY day, id")]


def passages() -> tuple[list[dict], np.ndarray]:
    """Tous les passages et leurs vecteurs (recalculés si le modèle d'embeddings a changé)."""
    with _verrou, _db() as db:
        if db.execute("SELECT 1 FROM passages WHERE modele != ? LIMIT 1", [nom()]).fetchone():
            db.execute("DELETE FROM passages")
            _indexer(db, [dict(r) for r in db.execute("SELECT * FROM articles")])
        lignes = [dict(r) for r in db.execute("SELECT * FROM passages ORDER BY article_id, rang")]
    if not lignes:
        return [], np.zeros((0, 1), dtype=np.float32)
    return lignes, np.stack([np.frombuffer(p.pop("vecteur"), dtype=np.float32) for p in lignes])


def oublier_les_exemples():
    """Retire les articles fictifs : ils ne doivent jamais se mélanger aux vrais."""
    with _verrou, _db() as db:
        db.execute("DELETE FROM passages WHERE article_id IN (SELECT id FROM articles WHERE link LIKE 'https://example.com/%')")
        db.execute("DELETE FROM articles WHERE link LIKE 'https://example.com/%'")


def vider():
    with _verrou, _db() as db:
        db.execute("DELETE FROM articles")
        db.execute("DELETE FROM passages")
