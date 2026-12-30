"""Interroger les actualités (RAG) avec citation des sources.

1. Recherche hybride dans les passages : lexicale (BM25) + sémantique (embeddings)
2. Fusion des deux classements avec Reciprocal Rank Fusion (RRF)
3. Le LLM répond uniquement à partir des passages retrouvés et les cite [1], [2]...
"""
import re
import unicodedata
from collections import Counter

import numpy as np

from src import llm, memoire
from src.embeddings import VIDES, embed
from src.evaluation import _sentences
from src.nettoyage import phrases_utiles


# Mots des questions qui n'aident pas à chercher
QUESTION = set("quoi quel quelle quels quelles comment pourquoi quand combien où est-ce dit dire disent passe parle "
               "parler nouvelles nouvelle neuf actualité actualités actualite actualites infos info news sujet presse "
               "article articles sait savoir donne donner moi peux peut tu veux je il y sur aujourd hui dernières "
               "dernieres derniers récentes été etre être avoir fait faire".split())


def sans_accents(texte: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texte.lower().replace("œ", "oe")) if not unicodedata.combining(c))


def mots(texte: str) -> list[str]:
    """Mots importants, sans accents, coupés à 6 lettres pour rapprocher « régulation » et « réguler »."""
    return [sans_accents(m)[:6] for m in re.findall(r"\w+", texte.lower()) if m not in VIDES and len(m) > 1]


def mots_cles(question: str) -> str:
    """La question réduite à ses mots utiles, pour interroger les flux de presse."""
    question = re.sub(r"(?i)\bquel(le)? (temps|météo)\b( fait| fera)?", "météo ", question)
    gardes = [m for m in re.findall(r"[\w-]+", re.sub(r"\b(?:\w{1,2}|qu)['’]|-t-(?:il|elle|on)\b|-(?:il|elle|on|ils|elles|tu|ce|moi)\b", " ", question))
              if m.lower() not in VIDES | QUESTION and len(m) > 1]
    return " ".join(gardes) or question.strip()


def deja_couvert(question: str) -> bool:
    """Vrai si au moins deux vrais articles en mémoire contiennent tous les mots utiles de la question."""
    cles = set(mots(mots_cles(question)))
    vrais = [a for a in memoire.articles() if not a["link"].startswith("https://example.com/")]
    pleins = sum(cles <= set(mots(f"{a['category']} {a['title']} {a['summary']} {a['content']}")) for a in vrais)
    return bool(cles) and pleins >= 2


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


def chercher(question: str, k: int = 5, sujet: str | None = None) -> list[dict]:
    """Les k articles les plus utiles, chacun avec son meilleur passage.

    sujet : recherche de presse qui vient d'être faite. Ses articles passent devant, ce qui permet de répondre
    même avec une faute de frappe (« Mbapé » trouve les articles sur Mbappé)."""
    passages, vecteurs = memoire.passages()
    if not passages:
        return []
    arts = {a["id"]: a for a in memoire.articles()}
    # Le thème fait partie du texte cherché : la question « Sport » trouve ainsi les articles de sport
    textes = ["{category}. {title}. ".format(**arts[p["article_id"]]) + p["texte"] for p in passages]
    lexical = bm25(question, textes)
    semantique = vecteurs @ embed([question])[0]
    rrf = 1 / (60 + _rangs(lexical)) + 1 / (60 + _rangs(semantique))
    # Si la question est juste le nom d'un thème, les articles de ce thème passent devant
    cles = set(mots(mots_cles(question)))
    rrf += np.array([cles == set(mots(arts[p["article_id"]]["category"])) for p in passages], dtype=float)
    frais = np.array([bool(sujet) and sans_accents(arts[p["article_id"]]["topic"] or "") == sans_accents(sujet) for p in passages])
    rrf += frais
    # Un article sans aucun mot commun et loin par le sens n'est pas une source : mieux vaut n'en citer aucune
    utile = frais | (lexical > 0) | (semantique >= 0.45)
    resultats, vus = [], set()
    for i in np.argsort(-rrf):
        a = arts[passages[i]["article_id"]]
        if a["id"] in vus or not utile[i]:
            continue
        vus.add(a["id"])
        resultats.append({"id": a["id"], "title": a["title"], "source": a["source"], "link": a["link"],
                          "day": a["day"], "passage": passages[i]["texte"],
                          "similarite": round(float(semantique[i]), 2), "bm25": round(float(lexical[i]), 2)})
        if len(resultats) == k:
            break
    return resultats


def est_un_theme(question: str) -> bool:
    """« Football » ou « énergie solaire » sont des thèmes ; « Qui a gagné ? » est une question."""
    return "?" not in question and len(question.split()) <= 4 and not re.match(
        r"(?i)(qui|que|quoi|quel|quelle|quels|quelles|comment|pourquoi|quand|combien|où|est-ce|c'est)\b", question.strip())


def sources_du_theme(sujet: str, k: int) -> list[dict]:
    """Pour un thème large : un article par grande actualité récente, au lieu des phrases où le mot revient le plus."""
    from src import dossier
    sources = []
    for a in (g[0] for g in dossier.actualites(dossier.articles_du_sujet(sujet), k)):
        phrases = phrases_utiles(a)
        entieres = [p for p in phrases if not re.search(r"(?:\.\.\.|…)$", p)] or phrases or [a["title"]]
        sources.append({**{c: a[c] for c in ("id", "title", "source", "link", "day")},
                        "passage": " ".join(entieres[:4]), "extrait": entieres[0]})
    return sources


def reponse_extractive(question: str, sources: list[dict]) -> str:
    """Sans LLM : on recopie les 3 phrases des sources les plus proches de la question."""
    # Un article sans résumé est représenté par son titre
    corps = [s["passage"].removeprefix(f"{s['title']}. ").strip() or s["title"] for s in sources]
    phrases = [(p.strip(), i) for i, t in enumerate(corps, 1) for p in re.split(r"(?<=[.!?])\s+", t) if p.strip()]
    scores = bm25(question, [p for p, _ in phrases])
    meilleures = [i for i in np.argsort(-scores, kind="stable")[:3] if scores[i] > 0.35 * scores.max()]
    if not meilleures:  # la question est un thème, pas une phrase : un aperçu des trois premiers articles
        return " ".join(f"{(_sentences(t) or [t])[0]} [{i}]" for i, t in enumerate(corps[:3], 1))
    return " ".join(f"{phrases[i][0]} [{phrases[i][1]}]" for i in sorted(meilleures, key=lambda i: phrases[i][1]))


def repondre_a_tout(question: str, collecter):
    """N'importe quel sujet : s'il n'est pas déjà en mémoire, on va d'abord chercher de vrais articles."""
    trouve = None
    if not deja_couvert(question):
        sujet, erreur = mots_cles(question), None
        yield {"type": "etape", "texte": f"Recherche de vrais articles sur « {sujet} »"}
        # Si la recherche complète ne donne rien, on réessaie avec le mot le plus long
        for essai in dict.fromkeys([sujet, max(sujet.split(), key=len)]):
            try:
                for t in collecter(essai, rapide=True):
                    if isinstance(t, str):
                        yield {"type": "etape", "texte": t}
                erreur, trouve = None, essai
                break
            except RuntimeError as e:
                erreur = str(e)
        if erreur:
            yield {"type": "alerte", "texte": erreur}
        else:
            yield {"type": "galaxie"}  # l'interface recharge la carte avec les nouvelles étoiles
    yield from repondre(question, sujet=trouve)


def repondre(question: str, k: int = 5, sujet: str | None = None):
    """Générateur d'événements : d'abord les sources, puis la réponse morceau par morceau."""
    theme = est_un_theme(question)
    sources = (sources_du_theme(question, k) if theme else []) or chercher(question, k, sujet)
    yield {"type": "sources", "sources": sources}
    if not sources:
        yield {"type": "texte", "texte": "Je n'ai aucun article sur ce sujet, donc je n'invente pas de réponse. "
               "Vérifie ta connexion Internet ou essaie d'autres mots."}
        yield {"type": "fin", "mode": "aucune source"}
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
    if theme and "extrait" in sources[0]:
        texte = "\n\n".join(f"{s['extrait']} [{i}]" for i, s in enumerate(sources[:3], 1))
    else:
        texte = reponse_extractive(question, sources)
    yield {"type": "texte", "texte": texte}
    yield {"type": "fin", "mode": "extraits, sans LLM"}
