"""Interroger les actualités (RAG) avec citation des sources.

1. Recherche hybride dans les passages : lexicale (BM25) + sémantique (embeddings)
2. Fusion des deux classements avec Reciprocal Rank Fusion (RRF)
3. Le LLM répond uniquement à partir des passages retrouvés et les cite [1], [2]...
"""
import re
from collections import Counter

import numpy as np

from src import llm, memoire
from src.embeddings import VIDES, embed


def mots(texte: str) -> list[str]:
    """Mots importants, coupés à 6 lettres pour rapprocher « régulation » et « réguler »."""
    return [m[:6] for m in re.findall(r"\w+", texte.lower()) if m not in VIDES and len(m) > 1]


def bm25(question: str, textes: list[str], k1: float = 1.5, b: float = 0.75) -> np.ndarray:
    docs = [Counter(mots(t)) for t in textes]
    longueurs = np.array([sum(d.values()) for d in docs])
    moyenne = longueurs.mean() or 1
    scores = np.zeros(len(docs))
    for m in set(mots(question)):
        tf = np.array([d[m] for d in docs])
        df = (tf > 0).sum()
        idf = np.log(1 + (len(docs) - df + 0.5) / (df + 0.5))
        scores += idf * tf * (k1 + 1) / (tf + k1 * (1 - b + b * longueurs / moyenne))
    return scores


def _rangs(scores: np.ndarray) -> np.ndarray:
    rangs = np.empty(len(scores), dtype=int)
    rangs[np.argsort(-scores, kind="stable")] = np.arange(len(scores))
    return rangs


def chercher(question: str, k: int = 5) -> list[dict]:
    """Les k articles les plus utiles, chacun avec son meilleur passage."""
    passages, vecteurs = memoire.passages()
    if not passages:
        return []
    arts = {a["id"]: a for a in memoire.articles()}
    textes = [f"{arts[p['article_id']]['title']}. {p['texte']}" for p in passages]
    lexical = bm25(question, textes)
    semantique = vecteurs @ embed([question])[0]
    rrf = 1 / (60 + _rangs(lexical)) + 1 / (60 + _rangs(semantique))
    resultats, vus = [], set()
    for i in np.argsort(-rrf):
        a = arts[passages[i]["article_id"]]
        if a["id"] in vus:
            continue
        vus.add(a["id"])
        resultats.append({"id": a["id"], "title": a["title"], "source": a["source"], "link": a["link"],
                          "day": a["day"], "passage": passages[i]["texte"],
                          "similarite": round(float(semantique[i]), 2), "bm25": round(float(lexical[i]), 2)})
        if len(resultats) == k:
            break
    return resultats


def reponse_extractive(question: str, sources: list[dict]) -> str:
    """Sans LLM : on recopie les 3 phrases des sources les plus proches de la question."""
    phrases = [(p.strip(), i) for i, s in enumerate(sources, 1)
               for p in re.split(r"(?<=[.!?])\s+", s["passage"].removeprefix(f"{s['title']}. ")) if p.strip()]
    scores = bm25(question, [p for p, _ in phrases])
    meilleures = [i for i in np.argsort(-scores, kind="stable")[:3] if scores[i] > 0.35 * scores.max()]
    if not meilleures:
        return "Je n'ai pas trouvé de phrase qui réponde. Voici les articles les plus proches."
    return " ".join(f"{phrases[i][0]} [{phrases[i][1]}]" for i in sorted(meilleures, key=lambda i: phrases[i][1]))


def repondre(question: str, k: int = 5):
    """Générateur d'événements : d'abord les sources, puis la réponse morceau par morceau."""
    sources = chercher(question, k)
    yield {"type": "sources", "sources": sources}
    if not sources:
        yield {"type": "texte", "texte": "La mémoire est vide. Lance d'abord une collecte."}
        return
    if llm.is_available():
        contexte = "\n\n".join(f"[{i}] ({s['source']}, {s['day']}) {s['title']}. {s['passage']}"
                               for i, s in enumerate(sources, 1))
        prompt = (f"Articles :\n{contexte}\n\nQuestion : {question}\n\n"
                  "Réponds en 2 à 4 phrases, UNIQUEMENT avec ces articles, et cite-les avec [1], [2]... "
                  "Si les sources se contredisent, dis-le. Si l'information n'y est pas, dis-le.")
        commence = False
        try:
            for bout in llm.stream(prompt):
                if bout:
                    commence = True
                    yield {"type": "texte", "texte": bout}
            if commence:
                yield {"type": "fin", "mode": llm.nom()}
                return
        except llm.LLMError as e:
            print(f"[rag] {e}")
            if commence:
                yield {"type": "fin", "mode": f"{llm.nom()} (réponse interrompue)"}
                return
    yield {"type": "texte", "texte": reponse_extractive(question, sources)}
    yield {"type": "fin", "mode": "extraits, sans LLM"}
