"""Le dossier complet sur un sujet : un vrai texte à lire, découpé en chapitres.

1. On prend les articles du sujet (et on lance une collecte s'il y en a trop peu).
2. On les regroupe par actualité, et on garde les plus importantes et les plus récentes.
3. Un chapitre par actualité. Avec un LLM : texte rédigé, puis vérifié phrase par phrase.
   Sans LLM : les paragraphes sont des extraits exacts des articles, avec leur source.
"""
import re
from collections import Counter
from datetime import date

import numpy as np

from src import ecriture, llm, memoire, pipeline, rag
from src.agents import fidelite, pluriel
from src.clustering import regrouper
from src.extraits import choisir_phrases, coherence, meme_actualite
from src.nettoyage import phrases_utiles
from src.summarizer import find_divergences


def cle(texte: str) -> str:
    return " ".join(rag.sans_accents(texte).split())


def articles_du_sujet(sujet: str) -> list[dict]:
    """Les articles collectés pour ce sujet, plus ceux en mémoire qui en parlent vraiment."""
    tous = {a["id"]: a for a in memoire.articles()}
    mots = set(rag.mots(rag.mots_cles(sujet)))
    noms = {cle(sujet), cle(rag.mots_cles(sujet))}
    gardes = [a for a in tous.values() if cle(a["topic"] or "") in noms
              or mots and mots <= set(rag.mots(f"{a['title']} {a['summary']}"))]
    if len(gardes) < 3:
        ids = {a["id"] for a in gardes}
        gardes += [tous[t["id"]] for t in rag.chercher(sujet, 8) if t["id"] not in ids]
    return gardes


def titre_entier(titre: str, autres: list[dict]) -> str:
    """Le même titre non coupé, s'il existe chez un autre journal ; sinon on coupe proprement."""
    debut = re.sub(r"\s*(?:\.\.\.|…)$", "", titre)
    entier = next((a["title"] for a in autres if a["title"].startswith(debut[:60]) and not a["title"].endswith(("...", "…"))), None)
    return entier or debut.rsplit(", ", 1)[0]


def actualites(articles: list[dict], n: int) -> list[list[dict]]:
    """Regroupe les articles qui racontent la même chose et classe les groupes par importance."""
    if not articles:
        return []
    passages, vecteurs = memoire.passages()
    tete = {p["article_id"]: v for p, v in zip(passages, vecteurs) if p["rang"] == 0}
    articles = [a for a in articles if a["id"] in tete]
    v = np.stack([tete[a["id"]] for a in articles])
    recent = max(date.fromisoformat(a["day"]) for a in articles)
    groupes = []
    numeros = regrouper(v, 1.4)
    for g in set(numeros):
        idx = [i for i, x in enumerate(numeros) if x == g]
        centre = (v[idx] @ v[idx].T).sum(axis=1)
        matiere = np.array([min(len(phrases_utiles(articles[i])), 5) for i in idx])
        # L'article principal : au centre du groupe, et avec du texte
        ordre = np.argsort(-(centre / len(idx) + 0.12 * matiere))
        membres = [articles[idx[i]] for i in ordre]
        if re.search(r"(?:\.\.\.|…)$", membres[0]["title"]):  # titre coupé par le moteur de recherche
            membres[0] = {**membres[0], "title": titre_entier(membres[0]["title"], membres[1:])}
        age = min((recent - date.fromisoformat(a["day"])).days for a in membres)
        note = (1.5 * min(len({a["source"] for a in membres}), 6) + 0.6 * matiere.max()
                - min(age, 60) / 10 - 4 * (matiere.max() == 0))
        groupes.append((note, membres))
    groupes.sort(key=lambda x: -x[0])
    return [m for _, m in groupes[:n]]


def reunir(sujet: str, minimum: int):
    """Les articles du sujet, avec une collecte s'il y en a trop peu. Transmet les étapes, renvoie les articles."""
    articles = articles_du_sujet(sujet)
    if len(articles) < minimum:
        yield {"type": "etape", "texte": f"Je cherche des articles sur « {rag.mots_cles(sujet)} »"}
        try:
            for t in pipeline.collecter(rag.mots_cles(sujet)):
                if isinstance(t, str):
                    yield {"type": "etape", "texte": t}
            yield {"type": "galaxie"}
        except RuntimeError as e:
            if not articles:
                raise RuntimeError(f"Je n'ai aucun article sur « {sujet} ». {e}") from e
        articles = articles_du_sujet(sujet)
    if not articles:
        raise RuntimeError(f"Je n'ai aucun article sur « {sujet} ».")
    return articles


def _extraits(titre: str, sources: list[dict], court: bool = False) -> str:
    """Sans LLM : un paragraphe par journal, l'article principal d'abord."""
    paragraphes = [f"{' '.join(phrases)} [{i}]" for i, phrases in choisir_phrases(titre, sources, 2 if court else 5, 1 if court else 2)]
    if paragraphes:
        return "\n\n".join(paragraphes[:1 if court else 4])
    # Seulement des titres : on les cite
    return " ".join(f"{s['source']} titre : « {s['title'].rstrip('.!?… ')} ». [{i}]" for i, s in enumerate(sources[:3], 1))


def _leger(sources):
    return [{k: s[k] for k in ("id", "title", "source", "link", "day")} for s in sources]


def _chapitre(titre, sources, style, langue, consigne=None):
    """Un chapitre rédigé par le LLM et vérifié, ou des extraits exacts si le LLM n'est pas là."""
    mode, nouveau = None, titre
    try:
        if not llm.is_available():
            raise llm.LLMError("pas de LLM")
        texte = ecriture.ecrire(titre, sources, consigne or ecriture.STYLES[style][1], langue)
        if style == "instagram":
            texte = ecriture.en_post(texte, titre)
        mode, nouveau = llm.nom(), ecriture.traduire_titre(titre, langue)
    except llm.LLMError as e:
        print(f"[dossier] {e}")
        texte = _extraits(titre, sources, style == "courte")
    return {"titre": nouveau, "categorie": sources[0]["category"], "texte": texte, "mode": mode, "langue": langue if mode else "fr",
            "corrections": 0, "fidelite": None if mode else fidelite(texte, sources),
            "coherence": coherence(texte, titre, sources[0]),
            "divergences": find_divergences(sources, False)[:2] if langue == "fr" and style != "instagram" else [],
            "sources": _leger(sources)}


def _final(titre, chapitres, articles, langue, style, bref=None, autres=(), **plus):
    jours = sorted(a["day"] for a in articles)
    ecrites = [c["langue"] for c in chapitres if c["mode"]]
    return {"type": "dossier", "dossier": {
        "titre": titre[:1].upper() + titre[1:], "date": date.today().isoformat(), "bref": bref, "articles": chapitres,
        "mode": next((c["mode"] for c in chapitres if c["mode"]), None), "autres": _leger(autres),
        "style": style, "langue": ecrites[0] if ecrites else "fr",
        "bilan": f"{pluriel(len(articles), 'article')} de {pluriel(len({a['source'] for a in articles}), 'journal')}",
        "alerte": llm.alerte, "debut": jours[0], "fin": jours[-1],
        "audio": audio(titre, chapitres, bref, ecrites[0] if ecrites else "fr"), **plus}}


def preparer(sujet: str, style: str = "detaillee", langue: str = "fr"):
    """Générateur : étapes, puis chapitres un par un, puis le dossier entier."""
    articles = yield from reunir(sujet, 12)
    style, langue = ecriture.regler(style, langue)
    n = {"detaillee": 4 if llm.is_available() else 5, "instagram": 3}.get(style, 3)
    seuls = [g[0]["title"] for g in actualites(articles, n) if len({a["source"] for a in g}) < 4]
    if seuls:
        yield {"type": "etape", "texte": "Je cherche ce que les autres journaux en disent"}
        if pipeline.enrichir(sujet, seuls):
            articles = articles_du_sujet(sujet)
            yield {"type": "galaxie"}
    groupes, chapitres = actualites(articles, n), []
    if style == "instagram":  # un seul post, avec les grandes actualités du sujet
        groupes = [[g[0] for g in groupes]]
    for i, membres in enumerate(groupes, 1):
        titre = sujet[:1].upper() + sujet[1:] if style == "instagram" else membres[0]["title"]
        yield {"type": "etape", "texte": "J'écris le post" if style == "instagram" else f"J'écris la partie {i} sur {len(groupes)} : {titre}"}
        chapitres.append(_chapitre(titre, membres if style == "instagram" else meme_actualite(membres)[:5], style, langue))
        yield {"type": "chapitre", "chapitre": chapitres[-1]}
    vus = {s["id"] for c in chapitres for s in c["sources"]}
    autres = sorted((a for a in articles if a["id"] not in vus), key=lambda a: a["day"], reverse=True)[:12]
    bref = None
    if style == "detaillee" and any(c["mode"] for c in chapitres):
        yield {"type": "etape", "texte": "J'écris le résumé"}
        try:
            bref = ecriture.propre(llm.ask("Résume ces articles en 3 phrases simples, sans rien ajouter et sans liste.\n\n"
                                           + "\n\n".join(f"{c['titre']}\n{c['texte']}" for c in chapitres), system=ecriture.systeme(langue)))
            bref = re.sub(r"\s*\[\d+\]", "", bref)
        except llm.LLMError as e:
            print(f"[dossier] {e}")
    yield _final(sujet, chapitres, articles, langue, style, bref, autres, sujet=sujet)


def comparer(a: str, b: str, langue: str = "fr"):
    """Deux sujets côte à côte : les chiffres, l'actualité principale de chacun, puis ce qui les rapproche et les sépare."""
    lots = []
    for sujet in (a, b):
        lots.append((yield from reunir(sujet, 8)))
    _, langue = ecriture.regler("courte", langue)
    colonnes, chiffres, principaux = [], [], []
    for sujet, articles in zip((a, b), lots):
        nom = sujet[:1].upper() + sujet[1:]
        yield {"type": "etape", "texte": f"J'écris la partie sur « {nom} »"}
        tetes = [g[0] for g in actualites(articles, 3)]
        principaux += tetes[:2]
        c = _chapitre(nom, tetes, "courte", langue, "Écris 3 phrases : une par grande actualité de ce sujet. Chaque phrase dit de quoi il s'agit.")
        if not c["mode"]:  # une phrase exacte par actualité
            c["texte"] = "\n\n".join(f"{(phrases_utiles(s) or [s['title'].rstrip('.!?… ') + '.'])[0]} [{i}]" for i, s in enumerate(tetes, 1))
        c["titre"], c["coherence"] = nom, None
        colonnes.append(c)
        yield {"type": "chapitre", "chapitre": c}
        tons = Counter(x["sentiment"] for x in articles)
        themes = [t for t, _ in Counter(x["category"] for x in articles).most_common(2)]
        chiffres.append({"nom": nom, "articles": len(articles), "journaux": len({x["source"] for x in articles}),
                         "ton": f"{round(100 * tons['positif'] / len(articles))} % positifs, {round(100 * tons['négatif'] / len(articles))} % négatifs",
                         "themes": " et ".join(themes)})
    if llm.is_available():
        yield {"type": "etape", "texte": "Je compare les deux"}
        titre = f"{colonnes[0]['titre']} et {colonnes[1]['titre']}"
        c = _chapitre(titre, principaux, "courte", langue, f"Compare « {a} » et « {b} » dans l'actualité : une phrase sur ce qu'ils ont en commun, "
                      "puis deux phrases sur leurs différences.")
        if c["mode"]:
            c["coherence"] = None
            colonnes.append(c)
            yield {"type": "chapitre", "chapitre": c}
    vus = {x["id"]: x for lot in lots for x in lot}
    yield _final(f"{colonnes[0]['titre']} contre {colonnes[1]['titre']}", colonnes, list(vus.values()), langue, "comparaison", chiffres=chiffres,
                 sujet=f"{a} contre {b}")


def modifier(doc: dict, consigne: str):
    """Réécrit un article selon une demande libre (« plus court », « en anglais »). Chaque fait reste vérifié."""
    if not llm.is_available():
        raise RuntimeError("Branche une IA pour modifier un article.")
    langue = doc.get("langue") or "fr"
    for code, mots in (("ar", r"\barabe\b"), ("en", r"\banglais\b|\benglish\b"), ("fr", r"\bfrançais\b")):
        if re.search(mots, consigne, re.I):
            langue = code
    connus, chapitres, rates = {a["id"]: a for a in memoire.articles()}, [], 0
    for i, c in enumerate(doc["articles"], 1):
        yield {"type": "etape", "texte": f"Je réécris la partie {i} sur {len(doc['articles'])}"}
        # Un article retiré de la mémoire garde son titre comme source, avec l'ancien texte
        sources = [connus.get(s["id"]) or {**s, "summary": "", "content": c["texte"]} for s in c["sources"]] or [
            {"id": 0, "title": c["titre"], "source": "Texte de départ", "link": "", "day": doc["date"], "summary": "", "content": c["texte"]}]
        try:
            texte = ecriture.ecrire(c["titre"], sources, f"Réécris le TEXTE ACTUEL en suivant cette demande : « {consigne} ». "
                                    "Garde le reste du sens.", langue, c["texte"])
            c = {**c, "texte": texte, "mode": llm.nom(), "langue": langue, "fidelite": None, "coherence": None,
                 "titre": ecriture.traduire_titre(c["titre"], langue) if langue != (c.get("langue") or "fr") else c["titre"]}
        except llm.LLMError as e:
            print(f"[modifier] {e}")
            rates += 1
        chapitres.append(c)
    if rates == len(chapitres):
        raise RuntimeError(llm.alerte or "L'IA n'a rien écrit que les sources puissent prouver. L'article n'a pas changé.")
    bref = None if doc.get("seul") else doc.get("bref") if langue == (doc.get("langue") or "fr") else None
    yield {"type": "dossier", "dossier": {**doc, "articles": chapitres, "langue": langue, "bref": bref, "mode": chapitres[0].get("mode") or llm.nom(),
                                          "alerte": llm.alerte, "audio": audio(doc["titre"], chapitres, bref, langue)}}


PAROLES = {"fr": ("Bonjour. Voici l'article sur le sujet : {}.", "C'est la fin. Merci de votre écoute."),
           "en": ("Hello. Here is the article about: {}.", "That is all. Thank you for listening."),
           "ar": ("مرحبا. إليكم المقال حول الموضوع: {}.", "انتهى المقال. شكرا لاستماعكم.")}


def audio(sujet, chapitres, bref, langue="fr"):
    debut, fin = PAROLES[langue]
    lignes = [{"voix": 0, "texte": debut.format(sujet)}]
    if bref:
        lignes.append({"voix": 1, "texte": bref})
    for i, c in enumerate(chapitres):
        lignes.append({"voix": i % 2, "texte": re.sub(r"[ .]*$", "", c["titre"]) + "."})
        lignes += [{"voix": (i + 1 + k) % 2, "texte": p} for k, p in
                   enumerate(x for x in re.sub(r"\s*\[\d+\]|#\S+", "", c["texte"]).split("\n\n") if x.strip())]
    return lignes + [{"voix": 0, "texte": fin}]
