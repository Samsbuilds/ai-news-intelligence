"""Étape 2 : classification automatique des articles par catégorie."""
import re
import config
from src import llm
from src.embeddings import article_text

# Mots-clés utilisés seulement en mode sans LLM (repli simple)
KEYWORDS = {
    "Technologie": ["ia", "intelligence artificielle", "logiciel", "numérique", "puce", "robot", "tech", "modèle", "données", "cyber"],
    "Économie": ["euros", "dollars", "marché", "bourse", "entreprise", "croissance", "investissement", "prix", "milliards", "emploi"],
    "Politique": ["gouvernement", "ministre", "loi", "élection", "parlement", "président", "régulation", "commission", "règlement"],
    "Science": ["chercheurs", "étude", "recherche", "scientifique", "université", "découverte", "laboratoire"],
    "Société": ["éducation", "école", "santé", "travail", "citoyens", "sondage", "salariés"],
    "Culture": ["film", "musique", "livre", "art", "artistes", "festival"],
    "Sport": ["match", "football", "jeux olympiques", "équipe", "championnat"],
}


def _classify_with_llm(articles: list[dict]) -> list[str]:
    lines = "\n".join(f"{a['id']}: {a['title']}" for a in articles)
    prompt = (f"Classe chaque article dans UNE catégorie parmi : {', '.join(config.CATEGORIES)}.\n\n"
              f"Articles :\n{lines}\n\n"
              'Format : {"0": "Technologie", "1": "Économie", ...}')
    result = llm.ask_json(prompt)
    return [result.get(str(a["id"]), "Société") for a in articles]


def _classify_with_keywords(articles: list[dict]) -> list[str]:
    labels = []
    for a in articles:
        text = article_text(a).lower()
        scores = {cat: sum(len(re.findall(rf"\b{re.escape(k)}\b", text)) for k in kws)
                  for cat, kws in KEYWORDS.items()}
        best = max(scores, key=scores.get)
        labels.append(best if scores[best] > 0 else "Société")
    return labels


def classify(articles: list[dict], use_llm: bool = True) -> list[dict]:
    """Ajoute la clé 'category' à chaque article."""
    labels = None
    if use_llm:
        try:
            labels = _classify_with_llm(articles)
        except Exception as e:
            print(f"[classifier] repli mots-clés : {e}")
    if labels is None:
        labels = _classify_with_keywords(articles)
    for a, label in zip(articles, labels):
        a["category"] = label if label in config.CATEGORIES else "Société"
    return articles
