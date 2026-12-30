"""Étapes 4 et 5 : résumé multi-documents et détection des divergences."""
import re
from src import llm
from src.evaluation import _words


def _format_sources(cluster: list[dict]) -> str:
    return "\n".join(f"[{i + 1}] ({a['source']}) {a['title']}. {a.get('summary', '')}"
                     for i, a in enumerate(cluster))


def summarize_cluster(cluster: list[dict], use_llm: bool = True) -> dict:
    """Résume un groupe d'articles en un seul paragraphe, avec un titre."""
    if use_llm:
        try:
            prompt = ("Voici plusieurs articles sur le même événement :\n\n"
                      f"{_format_sources(cluster)}\n\n"
                      "Écris un titre court et un résumé de 3 phrases maximum. "
                      "Utilise UNIQUEMENT les informations des articles et cite-les avec [1], [2]...\n"
                      'Format : {"title": "...", "summary": "..."}')
            return llm.ask_json(prompt)
        except Exception as e:
            print(f"[summarizer] repli extractif : {e}")
    # Repli sans LLM : résumé extractif (on reprend les phrases des sources)
    sentences = []
    for i, a in enumerate(cluster[:3]):
        first = re.split(r"(?<=[.!?])\s", a.get("summary") or a["title"])[0]
        sentences.append(f"{first} [{i + 1}]")
    return {"title": cluster[0]["title"], "summary": " ".join(sentences)}


CHIFFRE = re.compile(r"(\d+(?:[ \u202f]\d{3})*(?:,\d+)?)\s*(%|millions?|milliards?)?\s*(?:d'|de |des |du )?\s*([a-zàâçéèêîôû-]{3,})")


MOIS = set("janvier février mars avril mai juin juillet août septembre octobre novembre décembre "
           "an année jour mois semaine lundi mardi mercredi jeudi vendredi samedi dimanche heure min minute".split())


def chiffres(texte: str) -> list[tuple[str, str, str]]:
    """Chiffres du texte avec leur unité : « 35 millions d'euros » donne ("millions euros", "35", extrait)."""
    trouves = []
    for m in CHIFFRE.finditer(texte):
        if m[3] in MOIS or m[3].rstrip("s") in MOIS or re.fullmatch(r"(?:19|20)\d\d", m[1]):
            continue  # une date ou une heure n'est pas un chiffre à comparer
        unite = f"{(m[2] or '').rstrip('s')} {m[3].rstrip('s')}".strip()
        trouves.append((unite, m[1].replace("\u202f", " "), m[0].strip()))
    return trouves


def chiffres_opposes(cluster: list[dict]) -> list[dict]:
    """Même unité, valeurs différentes, dans deux journaux différents, et des phrases qui parlent de la même chose."""
    vus, opposes = {}, []
    for a in cluster:
        for phrase in re.split(r"(?<=[.!?…])\s+|\n", f"{a.get('summary', '')} {a.get('content', '')}"):
            for unite, valeur, extrait in chiffres(phrase):
                contexte = _words(phrase) - _words(extrait)
                for autre_valeur, autre_extrait, b, autre_contexte in vus.get(unite, []):
                    if autre_valeur != valeur and b["source"] != a["source"] and len(contexte & autre_contexte) >= 3:
                        opposes.append({"unite": unite, "a": b, "extrait_a": autre_extrait, "b": a, "extrait_b": extrait})
                vus.setdefault(unite, []).append((valeur, extrait, a, contexte))
    uniques = {}
    for o in opposes:
        uniques.setdefault(o["unite"], o)
    return list(uniques.values())


def find_divergences(cluster: list[dict], use_llm: bool = True) -> list[str]:
    """Compare les sources d'un même groupe et liste ce qui diffère."""
    if len(cluster) < 2 or len({a["source"] for a in cluster}) < 2:
        return []
    if use_llm:
        try:
            prompt = ("Ces articles parlent du même événement :\n\n"
                      f"{_format_sources(cluster)}\n\n"
                      "Liste les DIVERGENCES entre les sources : chiffres différents, faits contradictoires, "
                      "ou ton/angle opposé. Cite les sources par leur nom. Si tout concorde, renvoie une liste vide.\n"
                      'Format : {"divergences": ["...", "..."]}')
            return llm.ask_json(prompt).get("divergences", [])
        except Exception as e:
            print(f"[summarizer] repli divergences : {e}")
    # Repli sans LLM : on compare les chiffres de même unité
    return [f"{o['a']['source']} écrit « {o['extrait_a']} », {o['b']['source']} écrit « {o['extrait_b']} »."
            for o in chiffres_opposes(cluster)]
