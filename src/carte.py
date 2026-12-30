"""La carte 3D : passe des vecteurs (384 dimensions) à des positions x, y, z."""
import numpy as np
from sklearn.decomposition import PCA
from sklearn.manifold import TSNE

RAYON = 60


def positions(vecteurs: np.ndarray) -> np.ndarray:
    """t-SNE en 3 dimensions : deux articles de sens proche restent voisins sur la carte."""
    n = len(vecteurs)
    if n < 4:
        return np.array([[i * 20.0, 0, 0] for i in range(n)]).reshape(n, 3)
    if n < 12:
        xyz = PCA(3, random_state=0).fit_transform(vecteurs)
    else:
        # Petit pas d'apprentissage quand il y a peu d'articles, sinon les groupes éclatent
        xyz = TSNE(3, metric="cosine", init="random", perplexity=min(30, max(3, n / 12)),
                   learning_rate=min(200, max(10, n / 5)), max_iter=1500,
                   random_state=7).fit_transform(vecteurs)
    xyz = xyz - xyz.mean(axis=0)
    # Même échelle sur chaque axe, puis taille fixe pour l'écran
    xyz = xyz / (xyz.std(axis=0) + 1e-9)
    return xyz * RAYON / np.percentile(np.linalg.norm(xyz, axis=1), 95)


def voisins(vecteurs: np.ndarray, k: int = 4) -> list[list[tuple[int, float]]]:
    """Les k articles les plus proches de chaque article (indice, similarité cosinus)."""
    sim = vecteurs @ vecteurs.T
    np.fill_diagonal(sim, -1)
    ordre = np.argsort(-sim, axis=1)[:, :min(k, max(len(vecteurs) - 1, 0))]
    return [[(int(j), round(float(sim[i, j]), 2)) for j in ordre[i]] for i in range(len(vecteurs))]
