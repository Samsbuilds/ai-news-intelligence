"""Écrire avec le LLM : le style, la langue, puis la vérification de chaque phrase.

Le style et la langue sont seulement des consignes ajoutées au prompt. Les faits viennent toujours des sources."""
import re

from src import llm

STYLES = {
    "detaillee": ("Version détaillée", "Écris deux paragraphes clairs qui expliquent cette actualité à quelqu'un qui la découvre : les faits, "
                  "puis le contexte et ce que chaque journal ajoute. 6 à 8 phrases."),
    "courte": ("Version courte", "Écris 2 phrases courtes qui donnent l'essentiel, sans détail."),
    "simple": ("Expliqué simplement", "Explique cette actualité à un enfant de 12 ans, en 4 ou 5 phrases courtes. Mots simples, "
               "aucun jargon : si un mot est difficile, explique-le tout de suite. N'invente ni image ni comparaison."),
    "instagram": ("Post Instagram", "Écris un post Instagram : une première ligne qui attire, puis 3 ou 4 lignes courtes avec un emoji "
                  "au début de chacune, puis une dernière ligne avec 4 hashtags. Va à la ligne entre chaque partie."),
}
LANGUES = {"fr": "français", "ar": "arabe standard moderne", "en": "anglais"}
DANS = {"fr": "", "ar": "اكتب باللغة العربية فقط.", "en": "Write in English only."}


def regler(style: str, langue: str) -> tuple[str, str]:
    """Valeurs sûres. Sans LLM, on ne sait ni traduire ni changer de ton : seulement plus ou moins de phrases."""
    style, langue = style if style in STYLES else "detaillee", langue if langue in LANGUES else "fr"
    if not llm.is_available():
        return style if style == "courte" else "detaillee", "fr"
    if langue == "ar" and llm.lent():  # testé avec qwen2.5:3b : son arabe est faux, on ne le publie pas
        langue = "fr"
    return style, langue


def systeme(langue: str) -> str:
    return f"Tu es journaliste. Tu écris uniquement en {LANGUES[langue]}, sans mélanger d'autres langues."


def regles(langue: str) -> str:
    return ("Utilise UNIQUEMENT les sources, et ignore celles qui parlent d'autre chose. Termine chaque phrase par le numéro de sa "
            f"source, ex. [1]. Pas d'horaires ni d'adresses de commerces, pas de gras, pas de titre. Langue : {LANGUES[langue]}. {DANS[langue]}")


def assembler(phrases: list[dict]) -> str:
    """Remet les phrases acceptées en paragraphes, comme dans le texte de départ."""
    lignes = {}
    for p in phrases:
        if p["ok"]:
            lignes.setdefault(p.get("ligne", 0), []).append(p["texte"])
    return "\n\n".join(" ".join(x) for _, x in sorted(lignes.items()))


def propre(texte: str) -> str:
    """Retire le gras et les titres Markdown que certains modèles ajoutent, et regroupe [1, 2] en [1] [2]."""
    texte = re.sub(r"\*\*|__|^#+\s+|^[-*]\s+", "", texte, flags=re.M)
    texte = re.sub(r"\[(\d+(?:\s*[,،;]\s*\d+)+)\]", lambda m: " ".join(f"[{n}]" for n in re.findall(r"\d+", m[1])), texte)
    lignes = []
    for ligne in texte.split("\n"):
        # Certains petits modèles écrivent le numéro avant la phrase : on le remet à la fin
        if re.match(r"\W*\[\d+\]", ligne):
            ligne = " ".join(f"{p.strip()} {n}" for n, p in re.findall(r"(\[\d+\])\s*([^\[]+)", ligne))
        ligne = re.sub(r"(\[\d+\])(?:\s*\1)+", r"\1", ligne)
        lignes.append(re.sub(r"(\S)\s*(?:source|sources)\s*:?\s*(?=\[\d+\])", r"\1 ", ligne, flags=re.I))
    return "\n".join(lignes).strip()


def en_post(texte: str, sujet: str) -> str:
    """Met en forme un post : une idée par ligne, et des hashtags à la fin même si le modèle les oublie."""
    texte = re.sub(r"(?<=\S)[ \n]+(?=[\U0001F300-\U0001FAFF\u2600-\u27BF])", "\n\n", texte)
    if "#" not in texte:
        mots = [m for m in re.findall(r"\w+", sujet) if len(m) > 2]
        texte += "\n\n" + " ".join(f"#{m}" for m in dict.fromkeys(["".join(x.capitalize() for x in mots), "Actu", "Info"]) if m)
    return texte


def bonne_langue(texte: str, langue: str) -> bool:
    """Un petit modèle oublie parfois la langue demandée : on compte les lettres arabes ou les petits mots."""
    lettres = re.findall(r"[^\W\d_]", re.sub(r"#\S+", "", texte)) or [""]
    arabes = sum("\u0600" <= c <= "\u06ff" for c in lettres) / len(lettres)
    if langue == "ar" or arabes > 0.3:
        return langue == "ar" and arabes > 0.6
    m = re.findall(r"[a-zàâçéèêëîïôûù]+", texte.lower())
    fr, en = (sum(x in liste for x in m) for liste in (
        "le la les des du une est et dans pour que qui sur au avec son par ont".split(),
        "the of and to in is for that with by on was are has from at its".split()))
    return fr >= en if langue == "fr" else en > fr


def traduire(texte: str, langue: str) -> str:
    r = propre(llm.ask(f"{texte}\n\n---\nTraduis le texte ci-dessus en {LANGUES[langue]}. {DANS[langue]} "
                       "Garde les numéros entre crochets et les retours à la ligne. Écris seulement la traduction.",
                       system=systeme(langue), temperature=0.1))
    if not bonne_langue(r, langue):
        raise llm.LLMError(f"le modèle n'arrive pas à écrire en {LANGUES[langue]}")
    return r


def citer(texte: str, sources: list[dict]) -> str:
    """Une phrase sans numéro reçoit celui de la source qui lui ressemble le plus, si la ressemblance est nette."""
    from src.embeddings import article_text, embed
    from src.nettoyage import phrases_utiles
    morceaux = [(i, p) for i, s in enumerate(sources, 1) for p in [article_text(s), *phrases_utiles(s)[:15]]]
    v = embed([p for _, p in morceaux])
    lignes = []
    for ligne in texte.split("\n"):
        phrases = [m.strip() for m in re.findall(r".+?[.!?…؟](?:\s*\[\d+\])*(?=\s|$)|.+$", ligne) if m.strip()]
        for k, p in enumerate(phrases):
            nu = re.sub(r"#\S+", "", p)
            if not re.search(r"\[\d+\]", p) and len(re.findall(r"\w{3,}", nu)) >= 3:
                sim = v @ embed([nu])[0]
                if sim.max() >= 0.5:
                    phrases[k] = f"{p} [{morceaux[int(sim.argmax())][0]}]"
        lignes.append(" ".join(phrases))
    return "\n".join(lignes)


def ecrire(titre: str, sources: list[dict], consigne: str, langue: str = "fr", brouillon: str = "") -> str:
    """Écrit (ou réécrit) un texte, puis retire les phrases que les sources ne prouvent pas."""
    from src.agents import _format, verifier
    choisies = sources[:3] if llm.lent() else sources
    texte = propre(llm.ask(f"SOURCES :\n{_format(choisies)}\n\nSUJET : {titre}\n\n"
                           + (f"TEXTE ACTUEL :\n{brouillon}\n\n" if brouillon else "") + f"{consigne}\n{regles(langue)}",
                           system=systeme(langue), temperature=0.3))
    if not bonne_langue(texte, langue):
        texte = traduire(texte, langue)
    if re.search(r"[\u4e00-\u9fff]", texte):  # caractères chinois glissés par certains petits modèles
        raise llm.LLMError("le modèle a mélangé les langues")
    texte = citer(texte, sources)
    juste = assembler(list(verifier(texte, sources, not llm.lent(), langue=langue, redige=True))[-1]["phrases"])
    if not re.search(r"\w{3}", re.sub(r"#\S+|\[\d+\]", "", juste)):
        raise llm.LLMError("aucune phrase prouvée")
    return juste


def traduire_titre(titre: str, langue: str) -> str:
    if langue == "fr" and not re.search(r"[\u0600-\u06ff]", titre):
        return titre
    try:
        return re.sub(r"\s*\[\d+\]", "", traduire(titre, langue)).split("\n")[0].strip("\"«»* ") or titre
    except llm.LLMError:
        return titre


def expliquer(mot: str, contexte: str, langue: str = "fr") -> dict:
    """Le sens d'un mot dans sa phrase. Sans LLM : le début de la page Wikipédia."""
    if llm.is_available():
        try:
            r = llm.ask(f"Phrase : {contexte}\n\nExplique « {mot} » dans cette phrase, en 2 phrases très simples, pour un étudiant. "
                        f"Si tu n'es pas sûr, dis-le. Réponds en {LANGUES[langue]}.", system=systeme(langue))
            return {"texte": propre(r), "source": llm.nom()}
        except llm.LLMError as e:
            print(f"[expliquer] {e}")
    from src import collector
    pages = collector.wikipedia(mot)
    if pages:
        return {"texte": f"{pages[0]['title']} : {pages[0]['summary']}", "source": "Wikipédia"}
    raise RuntimeError("Je n'ai pas trouvé d'explication. Branche une IA pour en avoir une.")
