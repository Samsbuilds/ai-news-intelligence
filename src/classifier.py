"""Étape 2 : classification automatique des articles par catégorie."""
import re
import config
from src import llm
from src.embeddings import article_text, embed, is_fallback  # titre + chapeau

# Mots-clés utilisés seulement en mode sans LLM (repli simple)
KEYWORDS = {
    "Technologie": ["logiciel", "numérique", "robots?", "cyber\\w*", "pirates?", "e-mails?", "ordinateurs?",
                    "algorithmes?", "modèles? de langage", "paramètres", "smartphones?"],
    "Économie": ["dollars", "marchés?", "bourse", "entreprises?", "croissance", "investiss\\w*", "levée de fonds",
                 "emplois?", "ventes", "usines?", "fabricants", "production", "électricité", "énergie"],
    "Politique": ["gouvernement", "ministres?", "lois?", "élections?", "parlement", "président", "régulation",
                  "commission", "règlement", "élus", "bruxelles", "sanctions?"],
    "Science": ["chercheurs", "étude", "scientifiques?", "universit\\w*", "découv\\w*", "laboratoire",
                "télescope", "planète", "astronomes", "mathématiques", "cancer", "essai clinique", "médecins"],
    "Société": ["éducation", "écoles?", "lycées?", "élèves", "santé", "citoyens", "salariés", "habitants",
                "inondations?", "secours", "hôpita\\w*", "familles"],
    "Culture": ["films?", "musique", "livres?", "romans?", "littéraires?", "artistes?", "festival", "écrivains?"],
    "Sport": ["matchs?", "football", "jeux olympiques", "équipes?", "championnat", "supporters", "arbitrage", "tennis", "tournois?"],
}


def _classify_with_llm(articles: list[dict]) -> list[str]:
    lines = "\n".join(f"{a['id']}: {a['title']}" for a in articles)
    prompt = (f"Classe chaque article dans UNE catégorie parmi : {', '.join(config.CATEGORIES)}.\n\n"
              f"Articles :\n{lines}\n\n"
              'Format : {"0": "Technologie", "1": "Économie", ...}')
    result = llm.ask_json(prompt)
    return [result.get(str(a["id"]), "Société") for a in articles]


# Sans LLM : chaque thème est décrit par des phrases, et l'article va au thème le plus proche par le sens
DESCRIPTIONS = {
    "Technologie": ["informatique, logiciels, internet et smartphones", "intelligence artificielle et robots", "cybersécurité et piratage"],
    "Économie": ["économie, entreprises et marchés financiers", "emploi, salaires, prix et inflation", "industrie, usines, énergie et commerce"],
    "Politique": ["gouvernement, lois et élections", "diplomatie, relations entre pays et conflits", "président, ministres et parlement"],
    "Science": ["recherche scientifique et découvertes", "espace, planètes et astronomie", "médecine, maladies et climat"],
    "Société": ["école, éducation et vie quotidienne", "faits divers, police, justice et accidents", "météo, catastrophes naturelles et secours"],
    "Culture": ["cinéma, films et séries", "musique, concerts et célébrités", "livres, romans, art et expositions", "cuisine, gastronomie, recettes et restaurants", "pizza, plats et chefs cuisiniers"],
    "Sport": ["football, matchs et championnats", "tennis, cyclisme et jeux olympiques", "joueurs, entraîneurs et clubs sportifs"],
}


def categories(vecteurs) -> list[str]:
    """Le thème le plus proche de chaque vecteur d'article."""
    noms = [c for c, d in DESCRIPTIONS.items() for _ in d]
    themes = embed([d for ds in DESCRIPTIONS.values() for d in ds])
    return [noms[i] for i in (vecteurs @ themes.T).argmax(axis=1)]


def _classify_with_embeddings(articles: list[dict]) -> list[str]:
    return categories(embed([article_text(a) for a in articles]))


def _classify_with_keywords(articles: list[dict]) -> list[str]:
    labels = []
    for a in articles:
        text = article_text(a).lower()
        scores = {cat: sum(len(re.findall(rf"\b{k}\b", text)) for k in kws)
                  for cat, kws in KEYWORDS.items()}
        best = max(scores, key=scores.get)
        labels.append(best if scores[best] > 0 else "Technologie" if re.search(r"\bia\b", text) else "Société")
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
        labels = _classify_with_keywords(articles) if is_fallback() else _classify_with_embeddings(articles)
    for a, label in zip(articles, labels):
        a["category"] = label if label in config.CATEGORIES else "Société"
    return articles
