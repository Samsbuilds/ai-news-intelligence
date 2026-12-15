"""Ajout : analyse du sentiment / ton de chaque article, puis agrégation par source."""
from collections import defaultdict
from src import llm

POSITIVE = ["succès", "hausse", "progrès", "record", "innovation", "salue", "opportunité", "améliore",
            "croissance", "réussite", "positif", "avancée", "bénéfice", "optimisme", "soutien"]
NEGATIVE = ["crise", "baisse", "menace", "risque", "critique", "inquiétude", "échec", "danger",
            "polémique", "chute", "dénonce", "pertes", "colère", "alerte", "scandale", "inquiète"]


def _lexicon_score(text: str) -> float:
    text = text.lower()
    pos = sum(text.count(w) for w in POSITIVE)
    neg = sum(text.count(w) for w in NEGATIVE)
    return 0.0 if pos + neg == 0 else (pos - neg) / (pos + neg)


def _label(score: float) -> str:
    return "positif" if score > 0.2 else "négatif" if score < -0.2 else "neutre"


def analyze(articles: list[dict], use_llm: bool = True) -> list[dict]:
    """Ajoute 'sentiment' (positif/négatif/neutre) et 'sentiment_score' (-1 à 1) à chaque article."""
    scores = None
    if use_llm:
        try:
            lines = "\n".join(f"{a['id']}: {a['title']}. {a.get('summary', '')[:200]}" for a in articles)
            prompt = ("Donne le ton de chaque article avec un score entre -1 (très négatif) "
                      "et 1 (très positif), 0 = neutre/factuel.\n\n"
                      f"{lines}\n\n" 'Format : {"0": 0.3, "1": -0.5, ...}')
            result = llm.ask_json(prompt)
            scores = [float(result.get(str(a["id"]), 0)) for a in articles]
        except Exception as e:
            print(f"[sentiment] repli lexique : {e}")
    if scores is None:
        scores = [_lexicon_score(a["title"] + " " + a.get("summary", "")) for a in articles]
    for a, s in zip(articles, scores):
        a["sentiment_score"] = round(max(-1.0, min(1.0, s)), 2)
        a["sentiment"] = _label(a["sentiment_score"])
    return articles


def by_source(articles: list[dict]) -> list[dict]:
    """Ton moyen de chaque source."""
    groups = defaultdict(list)
    for a in articles:
        groups[a["source"]].append(a["sentiment_score"])
    rows = [{"source": s, "articles": len(v), "score_moyen": round(sum(v) / len(v), 2),
             "ton": _label(sum(v) / len(v))} for s, v in groups.items()]
    return sorted(rows, key=lambda r: r["score_moyen"])
