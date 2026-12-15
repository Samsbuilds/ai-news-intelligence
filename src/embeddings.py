"""Transformation des textes en vecteurs (embeddings)."""
import numpy as np
import config

_model = None


def _load_model():
    global _model
    if _model is None:
        try:
            from sentence_transformers import SentenceTransformer
            _model = SentenceTransformer(config.EMBEDDING_MODEL)
        except Exception as e:
            print(f"[embeddings] sentence-transformers indisponible ({e}) -> repli TF-IDF")
            _model = "tfidf"
    return _model


def embed(texts: list[str]) -> np.ndarray:
    """Renvoie une matrice (n_textes, dim) de vecteurs normalisés."""
    model = _load_model()
    if model == "tfidf":
        from sklearn.feature_extraction.text import TfidfVectorizer
        # n-grammes de caractères : plus robuste au français (pluriels, accords)
        vectors = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5),
                                  sublinear_tf=True).fit_transform(texts).toarray()
    else:
        vectors = model.encode(texts, show_progress_bar=False)
    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
    return vectors / np.clip(norms, 1e-9, None)


def is_tfidf() -> bool:
    """Vrai si on utilise le repli TF-IDF (scores de similarité plus bas)."""
    return _load_model() == "tfidf"


def article_text(a: dict) -> str:
    return f"{a['title']}. {a.get('summary', '')}"
