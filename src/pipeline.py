"""Orchestration : collecte, analyse, mise en mémoire, puis calcul de la galaxie."""
import threading
from collections import Counter

import numpy as np

import config

from src import carte, classifier, clustering, collector, embeddings, llm, memoire, sentiment, summarizer

_verrou = threading.Lock()
_cache = None


def collecter(sujet: str, demo: bool = False, rapide: bool = False):
    """Générateur : annonce chaque étape (affichée en direct dans l'interface).

    rapide : pour répondre à une question. Moins d'articles, et des règles simples au lieu du LLM."""
    global _cache
    journal = []
    yield "Lecture des flux de presse" if not demo else "Chargement de l'édition de démonstration"
    articles = collector.load_sample() if demo else collector.collect(
        sujet, limit=16 if rapide else config.MAX_ARTICLES, log=journal.append, rapide=rapide)
    yield from journal
    if not articles:
        raise RuntimeError("Aucun article trouvé pour ce sujet.")
    complets = sum(bool(a["content"]) for a in articles)
    yield f"{len(articles)} articles trouvés, dont {complets} avec le texte complet"
    for i, a in enumerate(articles):
        a["id"] = i
    avec_llm = not rapide and llm.is_available()
    yield "Classement par thème"
    classifier.classify(articles, avec_llm)
    yield "Mesure du ton de chaque article"
    sentiment.analyze(articles, avec_llm)
    yield "Calcul des vecteurs et mise en mémoire"
    if not demo:
        memoire.oublier_les_exemples()
    nouveaux = memoire.ajouter(articles)
    _cache = None
    yield f"{nouveaux} nouveaux articles en mémoire"


def etat() -> dict:
    """Tout ce dont la galaxie a besoin : articles, positions, événements."""
    global _cache
    with _verrou:
        if _cache is None:
            _cache = _calculer()
        return {**_cache, "llm": llm.nom() if llm.is_available() else None}


def _calculer() -> dict:
    articles = memoire.articles()
    base = {"embeddings": embeddings.nom(), "articles": [], "evenements": []}
    if not articles:
        return base
    passages, vecteurs = memoire.passages()
    tete = {p["article_id"]: v for p, v in zip(passages, vecteurs) if p["rang"] == 0}
    v = np.stack([tete[a["id"]] for a in articles])
    xyz, proches, groupes = carte.positions(v), carte.voisins(v), clustering.regrouper(v)
    for i, a in enumerate(articles):
        a["pos"] = [round(float(x), 2) for x in xyz[i]]
        a["voisins"] = [[articles[j]["id"], s] for j, s in proches[i]]
        a["groupe"] = groupes[i]

    evenements = []
    for g in set(groupes):
        idx = [i for i, x in enumerate(groupes) if x == g]
        membres = [articles[i] for i in idx]
        # Titre de l'événement = article le plus central du groupe (médoïde)
        central = membres[int(np.argmax((v[idx] @ v[idx].T).sum(axis=1)))]
        evenements.append({
            "id": g, "titre": central["title"], "articles": [m["id"] for m in membres],
            "categorie": Counter(m["category"] for m in membres).most_common(1)[0][0],
            "divergences": summarizer.find_divergences(membres, use_llm=False)})
    evenements.sort(key=lambda e: -len(e["articles"]))
    return {**base, "articles": articles, "evenements": evenements}
