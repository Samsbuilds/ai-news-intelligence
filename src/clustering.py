"""Détection des informations similaires (regroupement par embeddings)."""
import numpy as np
from sklearn.cluster import AgglomerativeClustering

import config
from src.embeddings import is_fallback


def seuil() -> float:
    # Le repli par hachage donne des similarités plus faibles que le Transformer
    return 0.17 if is_fallback() else config.SIMILARITY_THRESHOLD


def regrouper(vecteurs: np.ndarray, precision: float = 1) -> list[int]:
    """Numéro de groupe de chaque article.

    Clustering hiérarchique avec la distance cosinus (liaison moyenne) :
    pas besoin de connaître le nombre d'événements à l'avance.
    precision > 1 : groupes plus petits, pour découper un gros événement en sujets.
    """
    if len(vecteurs) < 2:
        return [0] * len(vecteurs)
    modele = AgglomerativeClustering(n_clusters=None, metric="cosine", linkage="average",
                                     distance_threshold=1 - min(seuil() * precision, 0.95))
    return [int(x) for x in modele.fit_predict(vecteurs)]
