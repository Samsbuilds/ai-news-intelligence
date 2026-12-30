"""Orchestration : collecte, analyse, mise en mémoire, puis calcul de la galaxie."""
import queue
import threading
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

import numpy as np

import config

from src import carte, classifier, clustering, collector, embeddings, llm, memoire, rag, sentiment, summarizer

_verrou = threading.Lock()
_memoire = object()  # change à chaque modification de la mémoire
_cache = (None, None)  # la mémoire au début du calcul, et son résultat


def collecter(sujet: str, demo: bool = False, rapide: bool = False):
    """Générateur : annonce chaque étape (affichée en direct dans l'interface), puis un bilan (dict).

    rapide : pour répondre à une question. Moins d'articles, et des règles simples au lieu du LLM."""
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
    avec_llm = not rapide and llm.is_available() and not llm.lent()
    yield "Classement par thème"
    classifier.classify(articles, avec_llm)
    yield "Mesure du ton de chaque article"
    sentiment.analyze(articles, avec_llm)
    yield "Calcul des vecteurs, quelques secondes"
    if not demo:
        memoire.oublier_les_exemples()
    nouveaux = memoire.ajouter(articles)
    oublier_le_calcul()
    yield f"{nouveaux} nouveau{'x' * (nouveaux > 1)} article{'s' * (nouveaux > 1)} en mémoire"
    liens, apres = {a["link"] for a in articles}, memoire.articles()
    yield {"type": "bilan", "sujet": sujet, "nouveaux": nouveaux, "total": len(apres),
           "ids": [a["id"] for a in apres if a["link"] in liens and (not nouveaux or a["link"] not in avant)]}


def enrichir(sujet: str, titres: list[str]) -> int:
    """Pour chaque actualité, cherche ce que d'autres journaux en disent. Garde seulement les articles vraiment proches."""
    connus = {a["link"] for a in memoire.articles()}

    def chercher(titre):
        try:
            return collector.collect(" ".join(rag.mots_cles(titre).split()[:7]), limit=6, rapide=True, log=lambda t: None)
        except RuntimeError:
            return []

    with ThreadPoolExecutor(5) as pool:
        lots = list(pool.map(chercher, titres))
    reperes, gardes = embeddings.embed(titres), {}
    for repere, lot in zip(reperes, lots):
        lot = [a for a in lot if a["link"] not in connus]
        if lot:
            proches = embeddings.embed([embeddings.article_text(a) for a in lot]) @ repere
            gardes.update({a["link"]: {**a, "topic": sujet} for a, s in zip(lot, proches) if s > 0.6})
    articles = [{**a, "id": i} for i, a in enumerate(gardes.values())]
    if articles:
        classifier.classify(articles, False)
        sentiment.analyze(articles, False)
        memoire.ajouter(articles)
        oublier_le_calcul()
    return len(articles)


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


def oublier_le_calcul():
    global _memoire
    _memoire = object()


def etat() -> dict:
    """Tout ce dont la galaxie a besoin : articles, positions, événements."""
    global _cache
    with _verrou:
        while _cache[0] is not _memoire:  # vrai aussi si des articles arrivent pendant le calcul : on recommence
            avant = _memoire
            _cache = (avant, _calculer())
        return {**_cache[1], "llm": llm.nom() if llm.is_available() else None}


def _calculer() -> dict:
    articles = memoire.articles()
    # Une ancienne version pouvait mélanger les exemples fictifs aux vrais articles : on répare
    fictifs = sum(a["link"].startswith("https://example.com/") for a in articles)
    if 0 < fictifs < len(articles):
        memoire.oublier_les_exemples()
        articles = memoire.articles()
    if memoire.reclasser(classifier.categories):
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
