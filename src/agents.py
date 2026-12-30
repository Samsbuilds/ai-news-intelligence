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

from src import ecriture, llm, memoire, pipeline, rag
from src.clustering import regrouper
from src.evaluation import _sentences, _words, lexical_faithfulness
from src.extraits import DANS_SUJET, choisir_phrases, coherence, meme_actualite, rapport_au_sujet, seuil
from src.nettoyage import phrases_utiles
from src.summarizer import chiffres, chiffres_opposes

CORRECTIONS_MAX = 2


def dit(agent, texte):
    return {"type": "dit", "agent": agent, "texte": texte}


def pluriel(n, mot):
    return f"{n} {mot}" if n < 2 else f"{n} {mot[:-2]}aux" if mot.endswith("al") else f"{n} {mot}s"


def _sujets_possibles(etat):
    """Les événements de la galaxie. Un gros groupe (tous les articles d'une recherche) est découpé en sujets précis."""
    articles, sujets = {a["id"]: a for a in etat["articles"]}, []
    passages, vecteurs = memoire.passages()
    tete = {p["article_id"]: v for p, v in zip(passages, vecteurs) if p["rang"] == 0}
    for e in etat["evenements"]:
        ids = [i for i in e["articles"] if i in tete]
        groupes = regrouper(np.stack([tete[i] for i in ids]), 1.4) if len(ids) > 6 else [0] * len(ids)
        if len(set(groupes)) < 2:
            sujets.append(e)
            continue
        for g in set(groupes):
            membres = [i for i, x in zip(ids, groupes) if x == g]
            v = np.stack([tete[i] for i in membres])
            # Le titre du sujet vient de l'article le plus central, de préférence avec du texte
            texte = np.array([bool(phrases_utiles(articles[i])) for i in membres])
            centre = articles[membres[int(np.argmax((v @ v.T).mean(axis=1) + 0.3 * texte))]]
            sujets.append({"titre": centre["title"], "categorie": centre["category"], "articles": membres,
                           "divergences": [], "decoupe": True})
    for s in sujets:  # matière : les articles qui ont de vraies phrases, pas seulement un titre
        s["matiere"] = sum(bool(phrases_utiles(articles[i])) for i in s["articles"])
    return sujets


def choisir_sujets(etat: dict, n: int = 3) -> list[dict]:
    """Le chef préfère les sujets très couverts, avec de la matière ou un désaccord, et des thèmes variés."""
    restants, choisis = _sujets_possibles(etat), []
    while restants and len(choisis) < n:
        themes = {e["categorie"] for e in choisis}
        mieux = max(restants, key=lambda e: min(len(e["articles"]), 8) / 2 + min(e["matiere"], 8) / 2
                    - 3 * (e["matiere"] == 0) - 2 * (len(e["articles"]) == 1) + 1.5 * bool(e["divergences"])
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
        # Une recherche lancée pendant la séance a pu ajouter des articles : le journal garde ceux du début
        trouves = [t for t in rag.chercher(q, 5) if t["id"] in articles]
        yield {"type": "outil", "agent": "reporter", "outil": "recherche en mémoire", "requete": q,
               "ids": [t["id"] for t in trouves]}
        # On garde un article trouvé seulement s'il est vraiment proche du sujet
        groupes = {articles[i]["groupe"] for i in ids}
        ids += [t["id"] for t in trouves if t["id"] not in ids
                and (not evenement.get("decoupe") and articles[t["id"]]["groupe"] in groupes or t["similarite"] > 0.6)]
    # Les articles les plus proches du sujet d'abord
    ordre = {t["id"]: k for k, t in enumerate(rag.chercher(evenement["titre"], 12))}
    proches = [articles[i] for i in sorted(ids, key=lambda i: ordre.get(i, 99))]
    # L'article principal : celui qui a donné son titre au sujet, s'il a du texte. Puis seulement la même actualité.
    proches.sort(key=lambda a: (a["title"] != evenement["titre"], not phrases_utiles(a)))
    return meme_actualite(proches)[:5]


def rediger(sujet, sources, avec_llm, brouillon="", remarques=(), bilan=None, style="detaillee", langue="fr"):
    """Rédacteur : premier jet, ou correction après les remarques du vérificateur."""
    if avec_llm:
        consigne = (f"Voici ton brouillon :\n{brouillon}\n\nLe vérificateur demande :\n- " + "\n- ".join(remarques)
                    + "\n\nRéécris l'article en corrigeant ces points."
                    if brouillon else "Écris un article de presse de 4 phrases courtes." if style == "detaillee" else ecriture.STYLES[style][1])
        try:
            yield from llm.stream(f"SOURCES :\n{_format(sources)}\n\nSUJET : {sujet}\n\n{consigne}\n"
                                  + ecriture.regles(langue), system=ecriture.systeme(langue), temperature=0.4)
            if bilan is not None:
                bilan["mode"] = llm.nom()
            return
        except llm.LLMError as e:
            print(f"[rédacteur] {e}")
    if brouillon:
        yield brouillon
        return
    yield from _extraits(sujet, sources, style)


def _extraits(sujet, sources, style="detaillee"):
    """Sans LLM : des phrases exactes, dans l'ordre de l'article principal, puis une phrase par autre journal.

    Le rédacteur est large (0,2) : c'est le vérificateur qui retire ce qui sort du sujet."""
    choisies = []
    for i, phrases in choisir_phrases(sujet, sources, *((1, 1) if style == "courte" else (4, 1)), 0.2):
        for p in phrases:
            choisies.append((p, i))
            yield f"{p} [{i}] "
    cites = {i for _, i in choisies}
    # Certains journaux ne donnent que leur titre : on le cite, sans rien ajouter
    for i, s in enumerate(sources, 1):
        if len(choisies) < 3 and i not in cites and (s["title"] != sujet or not choisies):
            morceau = max(re.split(r"[.!?…]+(?:\s+|$)|\s*[«»]\s*", s["title"]), key=len).strip()
            if morceau:
                choisies.append(None)
                yield f"{s['source']} titre : « {morceau} ». [{i}] "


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


def _verifier_par_le_sens(morceaux, sources, langue):
    """Texte traduit, sans LLM pour juger : le sens doit être proche d'une source (embeddings multilingues) et les nombres exacts."""
    from src.embeddings import article_text, embed
    corpus = [p for s in sources for p in [article_text(s), *phrases_utiles(s)[:15]]]
    nus = [re.sub(r"\s*\[\d+\]", "", m) for m in morceaux]
    sims = (embed(nus) @ embed(corpus).T).max(axis=1)
    nombres = set(re.findall(r"\d+", re.sub(r"(?<=\d)[ .,\u202f](?=\d)", "", " ".join(f"{s['title']} {s['summary']} {s['content'] or ''}" for s in sources))))
    connus = rag.sans_accents(" ".join(f"{s['title']} {s['summary']} {s['content'] or ''} {s['source']}" for s in sources))
    raisons = {}
    for i, (m, sim) in enumerate(zip(nus, sims)):
        chiffres_ecrits = set(re.findall(r"\d+", re.sub(r"(?<=\d)[ .,\u202f](?=\d)", "", m)))
        if sim < 0.45:
            raisons[i] = "Je ne retrouve pas cette phrase dans les sources."
        elif chiffres_ecrits - nombres:
            raisons[i] = "Un chiffre n'est pas dans les sources."
        elif langue == "fr" and (ajoutes := [x for x in re.findall(r"(?<=[\w,] )[A-ZÉÈÀÎ][a-zà-ÿ]{3,}", m) if rag.sans_accents(x) not in connus]):
            raisons[i] = f"« {ajoutes[0]} » n'est pas dans les sources."
    return raisons


def verifier(texte, sources, avec_llm, sujet="", langue="fr", redige=False):
    """Vérificateur : un verdict par phrase, avec la raison quand il refuse.

    Deux questions : la phrase est-elle prouvée par une source, et parle-t-elle du sujet ?"""
    coupes = [(m.strip(), k) for k, ligne in enumerate(texte.split("\n"))
              for m in re.findall(r"[^\S\n]*.+?[.!?…؟](?:\s*\[\d+\])*(?=\s|$)|.+$", ligne) if m.strip()]
    morceaux, lignes = [m for m, _ in coupes], [k for _, k in coupes]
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
            avec_llm = False  # l'IA n'a pas pu contrôler : on compare avec les sources, sans jamais publier sans contrôle
    if not avec_llm and (redige or langue != "fr"):  # texte reformulé : les mots changent, le sens et les chiffres non
        raisons = _verifier_par_le_sens(morceaux, sources, langue)
    elif not avec_llm:
        raisons = {i: "Je ne retrouve pas cette phrase dans les sources." for i, m in enumerate(morceaux)
                   if not (lexical_faithfulness(m, corpus) or _citation_exacte(m, corpus))}
    if sujet and not avec_llm:
        notes = rapport_au_sujet([re.sub(r"\s*\[\d+\]", "", m) for m in morceaux], sujet, sources[0])
        for i, (m, note) in enumerate(zip(morceaux, notes)):
            if note < seuil(DANS_SUJET) and " titre : « " not in m:
                raisons.setdefault(i, "Cette phrase sort du sujet.")
    for i, m in enumerate(morceaux):
        if re.fullmatch(r"(?:#\S+\s*)+", m) or not re.search(r"\w{2}", re.sub(r"\[\d+\]", "", m)):
            raisons.pop(i, None)  # des hashtags ou des emojis ne sont pas une information
        elif not re.search(r"\[\d+\]", m) and not re.search(r"\[\d+\]", texte.split("\n")[lignes[i]]):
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
    yield {"phrases": [{"texte": m, "ok": i not in raisons, "raison": raisons.get(i), "ligne": lignes[i]} for i, m in enumerate(morceaux)]}


def corriger_sans_llm(phrases, nuances, sources):
    """Sans LLM : on cite le chiffre opposé, et on retire les phrases refusées pour une autre raison."""
    sortie = []
    for i, p in enumerate(phrases):
        ajouts = [n for n in nuances if n["phrase"] == i]
        if p["ok"] or ajouts:
            sortie.append((p.get("ligne", 0), p["texte"]))
        for n in ajouts:
            numero = next(k for k, s in enumerate(sources, 1) if s["id"] == n["autre"]["id"])
            sortie.append((p.get("ligne", 0), f"Ce chiffre varie selon les journaux : {n['autre']['source']} écrit « {n['extrait']} ». [{numero}]"))
    return ecriture.assembler([{"ok": True, "ligne": k, "texte": t} for k, t in sortie])


def _limiter(sujet, n):
    """Garde seulement les articles du sujet demandé, regroupés par actualité."""
    from src import dossier
    permis = {a["id"] for a in (yield from dossier.reunir(sujet, 8))}
    etat = pipeline.etat()
    parmi = {a["id"]: a for a in etat["articles"] if a["id"] in permis}
    sujets = [{"titre": g[0]["title"], "categorie": g[0]["category"], "articles": [a["id"] for a in g if a["id"] in parmi],
               "divergences": [], "decoupe": True} for g in dossier.actualites(list(parmi.values()), n)]
    return {**etat, "articles": list(parmi.values())}, sujets


def preparer_journal(n_sujets: int = 3, sujet: str = "", style: str = "detaillee", langue: str = "fr"):
    """sujet : le journal parle seulement de ce sujet. Vide : le chef choisit dans toute la galaxie."""
    if sujet:
        etat, sujets = yield from _limiter(sujet, n_sujets)
    else:
        etat = pipeline.etat()
        sujets = choisir_sujets(etat, n_sujets)
    if not etat["articles"]:
        raise RuntimeError("La mémoire est vide. Lance d'abord une collecte.")
    style, langue = ecriture.regler(style, langue)
    articles, avec_llm = {a["id"]: a for a in etat["articles"]}, llm.is_available()
    yield {"type": "debut", "mode": llm.nom() if avec_llm else None}
    journal = []
    yield {**dit("chef", f"J'ai lu {pluriel(len(articles), 'article')} sur « {sujet} ». Je garde {pluriel(len(sujets), 'actualité')}." if sujet else
                 f"J'ai lu {pluriel(len(articles), 'article')}. Aujourd'hui, on couvre {pluriel(len(sujets), 'sujet')}."),
           "ids": [i for e in sujets for i in e["articles"]]}

    for numero, evenement in enumerate(sujets, 1):
        titre = evenement["titre"]
        yield {"type": "sujet", "titre": titre, "categorie": evenement["categorie"], "ids": evenement["articles"],
               "numero": numero, "total": len(sujets)}
        yield dit("chef", f"Reporter, enquête sur ce sujet : « {titre} ».")
        sources = yield from enqueter(evenement, articles, avec_llm and not llm.lent())
        journaux = sorted({s["source"] for s in sources})
        yield {**dit("reporter", f"Je retiens {pluriel(len(sources), 'article')} de {pluriel(len(journaux), 'journal')}."),
               "ids": [s["id"] for s in sources]}

        texte, remarques, tours, bilan = "", [], 0, {"mode": None}
        yield dit("redacteur", "J'écris un premier jet.")
        while True:
            yield {"type": "page"}  # feuille blanche
            if tours and not juge:
                nouveau = corriger_sans_llm(phrases, nuances, sources)
                yield {"type": "ecrit", "texte": nouveau}
            else:
                nouveau = ""
                for bout in rediger(titre, sources, avec_llm, texte, remarques, bilan, style, langue):
                    nouveau += bout
                    yield {"type": "ecrit", "texte": bout}
            texte = ecriture.propre(nouveau)
            if bilan["mode"]:
                try:
                    texte = texte if ecriture.bonne_langue(texte, langue) else ecriture.traduire(texte, langue)
                    texte = ecriture.citer(texte, sources)
                except llm.LLMError as e:
                    print(f"[rédacteur] {e}")
                    texte = ""
            nuances, juge = [], bool(bilan["mode"]) and not llm.lent()
            for r in verifier(texte, sources, juge, titre, langue if bilan["mode"] else "fr", bool(bilan["mode"])):
                if "nuance" in r:
                    nuances.append(r["nuance"])
                else:
                    phrases = r["phrases"]
            refus = [p for p in phrases if not p["ok"]]
            yield {"type": "verdict", "phrases": phrases}
            if not phrases:
                break
            if not refus:
                yield dit("verificateur", f"{pluriel(len(phrases), 'phrase')} contrôlée{'s' * (len(phrases) > 1)}, tout est dans les sources.")
                break
            if tours == CORRECTIONS_MAX:
                yield dit("verificateur", f"Il reste {pluriel(len(refus), 'phrase')} sans preuve.")
                phrases = [p for p in phrases if p["ok"]]
                texte = ecriture.assembler(phrases)
                yield dit("chef", "On retire ce qui n'est pas prouvé.")
                yield {"type": "verdict", "phrases": phrases}
                break
            tours += 1
            remarques = [f"« {p['texte']} » : {p['raison']}" for p in refus]
            yield dit("verificateur", " ".join(p["raison"] for p in refus))
            yield dit("redacteur", "Bien vu, je corrige.")
        if not re.search(r"\w{3}", texte) and bilan["mode"]:  # le LLM n'a rien prouvé : on revient aux phrases exactes des articles
            bilan["mode"], texte = None, "".join(_extraits(titre, sources, style)).strip()
            yield dit("redacteur", "Je reprends les phrases exactes des articles.")
            yield {"type": "page"}
            yield {"type": "ecrit", "texte": texte}
        if not texte:
            yield dit("chef", "Pas assez de preuves : ce sujet n'est pas publié.")
            continue
        article = {
            "titre": ecriture.traduire_titre(titre, langue) if bilan["mode"] else titre, "langue": langue if bilan["mode"] else "fr", "categorie": evenement["categorie"], "texte": texte, "mode": bilan["mode"], "corrections": tours,
            "fidelite": None if bilan["mode"] else fidelite(texte, sources), "coherence": coherence(texte, titre, sources[0]),
            "sources": [{k: s[k] for k in ("id", "title", "source", "link", "day")} for s in sources]}
        journal.append(article)
        yield dit("chef", "Validé. On publie.")
        yield {"type": "publie", "article": article}
    yield {"type": "journal", "date": date.today().isoformat(), "sujet": sujet, "style": style, "langue": langue, "articles": journal,
           "mode": next((a["mode"] for a in journal if a["mode"]), None), "alerte": llm.alerte,
           "audio": script_audio(journal, avec_llm and not llm.lent(), langue)}


def script_audio(journal, avec_llm, langue="fr"):
    """Le journal parlé : un dialogue entre deux présentateurs (voix 0 et 1)."""
    if not journal:
        return []
    propre = [{"titre": a["titre"], "texte": re.sub(r"\s*\[\d+\]", "", a["texte"])} for a in journal]
    if avec_llm:
        try:
            r = llm.ask_json("Écris un court journal radio à deux présentateurs, vivant et simple, à partir de ces "
                             f"articles. N'ajoute aucune information. Langue : {ecriture.LANGUES[langue]}.\n\n"
                             + "\n\n".join(f"{a['titre']}\n{a['texte']}" for a in propre)
                             + '\n\nFormat : [{"voix": 0, "texte": "..."}, {"voix": 1, "texte": "..."}]')
            lignes = [{"voix": int(x["voix"]) % 2, "texte": str(x["texte"])} for x in r]
            if lignes:
                return lignes
        except (llm.LLMError, KeyError, TypeError, ValueError) as e:
            print(f"[audio] {e}")
    if langue != "fr":
        from src.dossier import audio
        return audio("AI News Intelligence", journal, None, langue)
    lignes = [{"voix": 0, "texte": "Bonjour et bienvenue dans votre journal."},
              {"voix": 1, "texte": f"Au programme : {pluriel(len(propre), 'sujet')}."}]
    for i, a in enumerate(propre):
        lignes.append({"voix": i % 2, "texte": re.sub(r"[ .]*$", "", a["titre"]) + "."})
        lignes += [{"voix": (i + 1 + k) % 2, "texte": p} for k, p in enumerate(re.split(r"(?<=[.!?…])\s+", a["texte"]))]
    return lignes + [{"voix": 0, "texte": "C'est la fin de ce journal. Merci de votre écoute."}]
