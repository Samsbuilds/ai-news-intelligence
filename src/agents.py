"""La salle de rédaction : quatre agents préparent le journal, étape par étape.

    rédacteur en chef ─► reporter ─► rédacteur ─► vérificateur ─► rédacteur en chef
                                         ▲              │
                                         └── à refaire ─┘   (deux corrections au maximum)

- Le reporter utilise un outil : la recherche dans la mémoire (src/rag.py).
- Le vérificateur contrôle chaque phrase avec les sources, puis cherche les chiffres opposés.
- Avec un LLM, les agents rédigent et jugent. Sans LLM, ils suivent des règles simples.
`preparer_journal` est un générateur : chaque événement est affiché en direct dans l'interface.
"""
import re
from datetime import date

import numpy as np

from src import llm, pipeline, rag
from src.evaluation import _sentences, _words, lexical_faithfulness
from src.summarizer import chiffres, chiffres_opposes

CORRECTIONS_MAX = 2


def dit(agent, texte):
    return {"type": "dit", "agent": agent, "texte": texte}


def choisir_sujets(etat: dict, n: int = 3) -> list[dict]:
    """Le chef préfère les événements très couverts, avec un désaccord, et des thèmes variés."""
    restants, choisis = list(etat["evenements"]), []
    while restants and len(choisis) < n:
        themes = {e["categorie"] for e in choisis}
        mieux = max(restants, key=lambda e: len(e["articles"]) + 1.5 * bool(e["divergences"])
                    - 3 * (e["categorie"] in themes))
        choisis.append(mieux)
        restants.remove(mieux)
    return choisis


def _format(sources):
    return "\n".join(f"[{i}] ({s['source']}) {s['title']}. {s['summary']} {(s['content'] or '')[:900]}"
                     for i, s in enumerate(sources, 1))


def enqueter(evenement, articles, avec_llm):
    """Reporter : part des articles de l'événement et complète avec des recherches en mémoire."""
    requetes = [evenement["titre"]]
    if avec_llm:
        try:
            r = llm.ask_json(f"Sujet : {evenement['titre']}\nPropose 2 recherches courtes pour compléter l'enquête.\n"
                             'Format : {"recherches": ["...", "..."]}')
            requetes = [str(x) for x in r.get("recherches", [])][:2] or requetes
        except llm.LLMError as e:
            print(f"[reporter] {e}")
    ids = list(evenement["articles"])
    for q in requetes:
        trouves = rag.chercher(q, 5)
        yield {"type": "outil", "agent": "reporter", "outil": "recherche en mémoire", "requete": q,
               "ids": [t["id"] for t in trouves]}
        # On garde un article trouvé seulement s'il est vraiment proche du sujet
        groupes = {articles[i]["groupe"] for i in ids}
        ids += [t["id"] for t in trouves if t["id"] not in ids
                and (articles[t["id"]]["groupe"] in groupes or t["similarite"] > 0.6)]
    # Les articles les plus proches du sujet d'abord
    ordre = {t["id"]: k for k, t in enumerate(rag.chercher(evenement["titre"], 12))}
    return [articles[i] for i in sorted(ids, key=lambda i: ordre.get(i, 99))[:5]]


def rediger(sujet, sources, avec_llm, brouillon="", remarques=()):
    """Rédacteur : premier jet, ou correction après les remarques du vérificateur."""
    if avec_llm:
        consigne = (f"Voici ton brouillon :\n{brouillon}\n\nLe vérificateur demande :\n- " + "\n- ".join(remarques)
                    + "\n\nRéécris l'article en corrigeant ces points."
                    if brouillon else "Écris un article de presse de 4 phrases courtes.")
        try:
            yield from llm.stream(f"SOURCES :\n{_format(sources)}\n\nSUJET : {sujet}\n\n{consigne}\n"
                                  "Utilise UNIQUEMENT les sources. Termine chaque phrase par sa source, ex. [1]. "
                                  "Pas de titre, pas de liste.", temperature=0.4)
            return
        except llm.LLMError as e:
            print(f"[rédacteur] {e}")
    if brouillon:
        yield brouillon
        return
    # Sans LLM : la phrase la plus centrale de chaque source (mots les plus partagés avec les autres)
    phrases = [(p, i) for i, s in enumerate(sources, 1) for p in _sentences(f"{s['summary']} {s['content'] or ''}")]
    sacs = [_words(p) for p, _ in phrases]
    notes = np.array([sum(len(a & b) / (len(a | b) or 1) for b in sacs) for a in sacs])
    choisies = {}
    for k in np.argsort(-notes):
        choisies.setdefault(phrases[k][1], int(k))
    for i in sorted(choisies)[:4]:
        yield f"{phrases[choisies[i]][0]} [{i}] "


def _citation_exacte(phrase, corpus):
    """Vrai si la phrase cite entre guillemets un passage qui existe mot pour mot dans une source."""
    cites = re.findall(r"« (.+?) »", phrase)
    return bool(cites) and all(any(c in texte for texte in corpus) for c in cites)


def fidelite(texte, sources):
    """Part des phrases publiées que l'on retrouve dans les sources (contrôle lexical, sans LLM)."""
    corpus = [f"{s['title']}. {s['summary']} {s['content'] or ''}" for s in sources]
    phrases = _sentences(texte)
    bonnes = sum(bool(lexical_faithfulness(p, corpus) or _citation_exacte(p, corpus)) for p in phrases)
    return round(bonnes / max(len(phrases), 1), 2)


def verifier(texte, sources, avec_llm):
    """Vérificateur : un verdict par phrase, avec la raison quand il refuse."""
    morceaux = [m.strip() for m in re.findall(r".+?[.!?](?:\s*\[\d+\])*(?=\s|$)|.+$", texte.replace("\n", " ")) if m.strip()]
    corpus = [f"{s['title']}. {s['summary']} {s['content'] or ''}" for s in sources]
    raisons = {}
    if avec_llm:
        try:
            liste = "\n".join(f"{i}: {m}" for i, m in enumerate(morceaux))
            r = llm.ask_json(f"SOURCES :\n{_format(sources)}\n\nPHRASES :\n{liste}\n\n"
                             "Pour chaque phrase NON soutenue par les sources, explique pourquoi en 12 mots maximum.\n"
                             'Format : {"2": "raison"}. Si tout est juste : {}', temperature=0)
            raisons = {int(k): str(v) for k, v in r.items() if str(k).isdigit() and int(k) < len(morceaux) and v}
        except (llm.LLMError, AttributeError) as e:
            print(f"[vérificateur] {e}")
    else:
        raisons = {i: "Je ne retrouve pas cette phrase dans les sources." for i, m in enumerate(morceaux)
                   if not (lexical_faithfulness(m, corpus) or _citation_exacte(m, corpus))}
    for i, m in enumerate(morceaux):
        if not re.search(r"\[\d+\]", m):
            raisons.setdefault(i, "Il manque la source.")
    # Chiffres : s'ils changent d'un journal à l'autre, l'article doit citer les deux
    for o in chiffres_opposes(sources):
        valeurs = {v for u, v, _ in chiffres(texte) if u == o["unite"]}
        if len(valeurs) == 1:
            i = next(i for i, m in enumerate(morceaux) if o["unite"] in {u for u, _, _ in chiffres(m)})
            autre = o["b"] if chiffres(o["extrait_a"])[0][1] in valeurs else o["a"]
            extrait = o["extrait_b"] if autre is o["b"] else o["extrait_a"]
            raisons.setdefault(i, f"{autre['source']} donne un autre chiffre : {extrait}.")
            o.update(phrase=i, autre=autre, extrait=extrait)
            yield {"nuance": o}
    yield {"phrases": [{"texte": m, "ok": i not in raisons, "raison": raisons.get(i)} for i, m in enumerate(morceaux)]}


def corriger_sans_llm(phrases, nuances, sources):
    """Sans LLM : on cite le chiffre opposé, et on retire les phrases refusées pour une autre raison."""
    sortie = []
    for i, p in enumerate(phrases):
        ajouts = [n for n in nuances if n["phrase"] == i]
        if p["ok"] or ajouts:
            sortie.append(p["texte"])
        for n in ajouts:
            numero = next(k for k, s in enumerate(sources, 1) if s["id"] == n["autre"]["id"])
            sortie.append(f"Ce chiffre varie selon les journaux : {n['autre']['source']} écrit « {n['extrait']} ». [{numero}]")
    return " ".join(sortie)


def preparer_journal(n_sujets: int = 3):
    etat = pipeline.etat()
    if not etat["articles"]:
        raise RuntimeError("La mémoire est vide. Lance d'abord une collecte.")
    articles, avec_llm = {a["id"]: a for a in etat["articles"]}, llm.is_available()
    yield {"type": "debut", "mode": llm.nom() if avec_llm else None}
    sujets, journal = choisir_sujets(etat, n_sujets), []
    yield {**dit("chef", f"J'ai lu {len(articles)} articles. Aujourd'hui, on couvre {len(sujets)} sujets."),
           "ids": [i for e in sujets for i in e["articles"]]}

    for evenement in sujets:
        titre = evenement["titre"]
        yield {"type": "sujet", "titre": titre, "categorie": evenement["categorie"], "ids": evenement["articles"]}
        yield dit("chef", f"Reporter, enquête sur ce sujet : « {titre} ».")
        sources = yield from enqueter(evenement, articles, avec_llm)
        journaux = sorted({s["source"] for s in sources})
        yield {**dit("reporter", f"Je retiens {len(sources)} articles de {len(journaux)} journaux."),
               "ids": [s["id"] for s in sources]}

        texte, remarques, tours = "", [], 0
        yield dit("redacteur", "J'écris un premier jet.")
        while True:
            yield {"type": "page"}  # feuille blanche
            if tours and not avec_llm:
                nouveau = corriger_sans_llm(phrases, nuances, sources)
                yield {"type": "ecrit", "texte": nouveau}
            else:
                nouveau = ""
                for bout in rediger(titre, sources, avec_llm, texte, remarques):
                    nouveau += bout
                    yield {"type": "ecrit", "texte": bout}
            texte = nouveau.strip()
            nuances = []
            for r in verifier(texte, sources, avec_llm):
                if "nuance" in r:
                    nuances.append(r["nuance"])
                else:
                    phrases = r["phrases"]
            refus = [p for p in phrases if not p["ok"]]
            yield {"type": "verdict", "phrases": phrases}
            if not refus:
                yield dit("verificateur", f"{len(phrases)} phrases contrôlées, tout est dans les sources.")
                break
            if tours == CORRECTIONS_MAX:
                yield dit("verificateur", f"Il reste {len(refus)} phrase{'s' * (len(refus) > 1)} sans preuve.")
                phrases = [p for p in phrases if p["ok"]]
                texte = " ".join(p["texte"] for p in phrases)
                yield dit("chef", "On retire ce qui n'est pas prouvé.")
                yield {"type": "verdict", "phrases": phrases}
                break
            tours += 1
            remarques = [f"« {p['texte']} » : {p['raison']}" for p in refus]
            yield dit("verificateur", " ".join(p["raison"] for p in refus))
            yield dit("redacteur", "Bien vu, je corrige.")
        if not texte:
            yield dit("chef", "Pas assez de preuves : ce sujet n'est pas publié.")
            continue
        article = {
            "titre": titre, "categorie": evenement["categorie"], "texte": texte, "corrections": tours,
            "fidelite": fidelite(texte, sources),
            "sources": [{k: s[k] for k in ("id", "title", "source", "link", "day")} for s in sources]}
        journal.append(article)
        yield dit("chef", "Validé. On publie.")
        yield {"type": "publie", "article": article}
    yield {"type": "journal", "date": date.today().isoformat(), "articles": journal,
           "audio": script_audio(journal, avec_llm)}


def script_audio(journal, avec_llm):
    """Le journal parlé : un dialogue entre deux présentateurs (voix 0 et 1)."""
    if not journal:
        return []
    propre = [{"titre": a["titre"], "texte": re.sub(r"\s*\[\d+\]", "", a["texte"])} for a in journal]
    if avec_llm:
        try:
            r = llm.ask_json("Écris un court journal radio à deux présentateurs, vivant et simple, à partir de ces "
                             "articles. N'ajoute aucune information.\n\n"
                             + "\n\n".join(f"{a['titre']}\n{a['texte']}" for a in propre)
                             + '\n\nFormat : [{"voix": 0, "texte": "..."}, {"voix": 1, "texte": "..."}]')
            lignes = [{"voix": int(x["voix"]) % 2, "texte": str(x["texte"])} for x in r]
            if lignes:
                return lignes
        except (llm.LLMError, KeyError, TypeError, ValueError) as e:
            print(f"[audio] {e}")
    lignes = [{"voix": 0, "texte": "Bonjour et bienvenue dans votre journal."},
              {"voix": 1, "texte": f"Au programme : {len(propre)} sujets."}]
    for i, a in enumerate(propre):
        lignes.append({"voix": i % 2, "texte": f"{a['titre']}."})
        lignes += [{"voix": (i + 1 + k) % 2, "texte": p} for k, p in enumerate(re.split(r"(?<=[.!?])\s+", a["texte"]))]
    return lignes + [{"voix": 0, "texte": "C'est la fin de ce journal. Merci de votre écoute."}]
