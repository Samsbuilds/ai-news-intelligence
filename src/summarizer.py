"""Étapes 4 et 5 : résumé multi-documents et détection des divergences."""
import re
from src import llm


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


def _numbers(text: str) -> set[str]:
    return set(re.findall(r"\d+(?:[.,]\d+)?", text))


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
    # Repli sans LLM : on compare les chiffres cités par chaque source
    divergences = []
    for i, a in enumerate(cluster):
        for b in cluster[i + 1:]:
            na = _numbers(a["title"] + " " + a.get("summary", ""))
            nb = _numbers(b["title"] + " " + b.get("summary", ""))
            only_a, only_b = na - nb, nb - na
            if na and nb and only_a and only_b:
                divergences.append(
                    f"Chiffres différents : {a['source']} cite {', '.join(sorted(only_a))} "
                    f"alors que {b['source']} cite {', '.join(sorted(only_b))}.")
    return divergences
