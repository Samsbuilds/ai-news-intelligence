"""Étape 3 : détection des informations similaires (regroupement par embeddings)."""
import numpy as np
from sklearn.cluster import AgglomerativeClustering

import config
from src.embeddings import embed, article_text, is_tfidf


def cluster_articles(articles: list[dict], threshold: float | None = None) -> list[list[dict]]:
    """Regroupe les articles qui parlent du même événement.

    Méthode : embeddings + clustering hiérarchique avec la distance cosinus.
    Deux articles sont dans le même groupe si leur similarité >= threshold.
    """
    if len(articles) < 2:
        return [articles]
    if threshold is None:
        # Le repli TF-IDF donne des similarités plus faibles que les embeddings neuronaux
        threshold = 0.2 if is_tfidf() else config.SIMILARITY_THRESHOLD
    vectors = embed([article_text(a) for a in articles])
    model = AgglomerativeClustering(
        n_clusters=None, metric="cosine", linkage="average",
        distance_threshold=1 - threshold)
    labels = model.fit_predict(vectors)

    clusters = {}
    for a, label in zip(articles, labels):
        a["cluster"] = int(label)
        clusters.setdefault(int(label), []).append(a)
    # Les groupes les plus gros (événements les plus couverts) en premier
    return sorted(clusters.values(), key=len, reverse=True)


def similarity_matrix(articles: list[dict]) -> np.ndarray:
    vectors = embed([article_text(a) for a in articles])
    return vectors @ vectors.T
