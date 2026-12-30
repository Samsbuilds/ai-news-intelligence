"""Ajout : évaluation chiffrée de la fidélité des résumés (faithfulness).

Idée (comme RAGAS) : un résumé est fidèle si chaque affirmation qu'il contient
est soutenue par les articles sources. Score = affirmations soutenues / total.

Deux méthodes :
  - LLM-as-a-judge : le LLM vérifie chaque phrase du résumé.
  - Lexicale (sans LLM) : une phrase est soutenue si la majorité de ses mots
    importants apparaissent dans les sources (proche d'une précision ROUGE-1).
"""
import re
from src import llm

STOPWORDS = set("le la les un une des de du d l et ou à au aux en dans sur pour par avec "
                "est sont a ont qui que quoi ce cette ces son sa ses leur leurs il elle ils "
                "elles on se ne pas plus selon être été the of and to in".split())


def _sentences(text: str) -> list[str]:
    text = re.sub(r"\[\d+\]", "", text)
    return [s.strip() for s in re.split(r"(?<=[.!?…])\s+", text) if len(s.strip()) > 10]


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"\w+", text.lower()) if w not in STOPWORDS and len(w) > 2}


def lexical_faithfulness(summary: str, sources: list[str], min_overlap: float = 0.6) -> float:
    source_words = _words(" ".join(sources))
    sents = _sentences(summary)
    if not sents:
        return 0.0
    supported = 0
    for s in sents:
        w = _words(s)
        if w and len(w & source_words) / len(w) >= min_overlap:
            supported += 1
    return round(supported / len(sents), 2)


def llm_faithfulness(summary: str, sources: list[str]) -> float:
    sents = _sentences(summary)
    if not sents:
        return 0.0
    claims = "\n".join(f"{i}: {s}" for i, s in enumerate(sents))
    prompt = ("SOURCES :\n" + "\n".join(f"- {s}" for s in sources) +
              f"\n\nAFFIRMATIONS :\n{claims}\n\n"
              "Pour chaque affirmation, réponds 1 si elle est soutenue par les sources, 0 sinon.\n"
              'Format : {"0": 1, "1": 0, ...}')
    verdicts = llm.ask_json(prompt, temperature=0)
    return round(sum(int(verdicts.get(str(i), 0)) for i in range(len(sents))) / len(sents), 2)


def evaluate_summary(summary: str, cluster: list[dict], use_llm: bool = True) -> dict:
    sources = [f"{a['title']}. {a.get('summary', '')}" for a in cluster]
    scores = {"faithfulness_lexical": lexical_faithfulness(summary, sources)}
    if use_llm:
        try:
            scores["faithfulness_llm"] = llm_faithfulness(summary, sources)
        except Exception as e:
            print(f"[evaluation] juge LLM indisponible : {e}")
    return scores


def answer_relevancy(question: str, answer: str) -> float:
    """Similarité cosinus entre la question et la réponse (embeddings)."""
    from src.embeddings import embed
    v = embed([question, answer])
    return round(float(v[0] @ v[1]), 2)
