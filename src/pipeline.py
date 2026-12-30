"""Orchestration : collecte, analyse, mise en mémoire, puis calcul de la galaxie."""
import queue
import threading
from collections import Counter

import numpy as np

import config

from src import carte, classifier, clustering, collector, embeddings, llm, memoire, sentiment, summarizer

_verrou = threading.Lock()
_cache = None


def collecter(sujet: str, demo: bool = False, rapide: bool = False):
    """Générateur : annonce chaque étape (affichée en direct dans l'interface), puis un bilan (dict).

    rapide : pour répondre à une question. Moins d'articles, et des règles simples au lieu du LLM."""
    global _cache
    yield "Lecture des flux de presse" if not demo else "Chargement de l'édition de démonstration"
    avant = {a["link"]: a["id"] for a in memoire.articles()}
    if demo and any("example.com" not in lien for lien in avant):
        raise RuntimeError("Ta galaxie contient de vrais articles : on n'y mélange pas les exemples fictifs.")
    articles = collector.load_sample() if demo else (yield from _en_direct(
        sujet, connus=frozenset() if rapide else set(avant), limit=16 if rapide else config.MAX_ARTICLES, rapide=rapide))
    if not articles:
        raise RuntimeError("Aucun article trouvé pour ce sujet.")
    complets = sum(bool(a["content"]) for a in articles)
    yield f"{complets} article{'s' * (complets > 1)} sur {len(articles)} avec le texte complet"
    for i, a in enumerate(articles):
        a["id"] = i
    avec_llm = not rapide and llm.is_available()
    yield "Classement par thème"
    classifier.classify(articles, avec_llm)
    yield "Mesure du ton de chaque article"
    sentiment.analyze(articles, avec_llm)
    yield "Calcul des vecteurs, quelques secondes"
    if not demo:
        memoire.oublier_les_exemples()
    nouveaux = memoire.ajouter(articles)
    _cache = None
    yield f"{nouveaux} nouveau{'x' * (nouveaux > 1)} article{'s' * (nouveaux > 1)} en mémoire"
    liens, apres = {a["link"] for a in articles}, memoire.articles()
    yield {"type": "bilan", "sujet": sujet, "nouveaux": nouveaux, "total": len(apres),
           "ids": [a["id"] for a in apres if a["link"] in liens and (not nouveaux or a["link"] not in avant)]}


def _en_direct(sujet, **options):
    """Collecte dans un fil à part, pour transmettre chaque message dès qu'il arrive."""
    messages, resultat = queue.Queue(), {}

    def travail():
        try:
            resultat["articles"] = collector.collect(sujet, log=messages.put, **options)
        except Exception as e:
            resultat["erreur"] = e
        messages.put(None)

    threading.Thread(target=travail, daemon=True).start()
    while (m := messages.get()) is not None:
        yield m
    if "erreur" in resultat:
        raise resultat["erreur"]
    return resultat["articles"]


def etat() -> dict:
    """Tout ce dont la galaxie a besoin : articles, positions, événements."""
    global _cache
    with _verrou:
        if _cache is None:
            _cache = _calculer()
        return {**_cache, "llm": llm.nom() if llm.is_available() else None}


def _calculer() -> dict:
    articles = memoire.articles()
    # Une ancienne version pouvait mélanger les exemples fictifs aux vrais articles : on répare
    fictifs = sum(a["link"].startswith("https://example.com/") for a in articles)
    if 0 < fictifs < len(articles):
        memoire.oublier_les_exemples()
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
