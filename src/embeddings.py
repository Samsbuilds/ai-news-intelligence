"""Transformation des textes en vecteurs (embeddings).

Modèle principal : un Transformer multilingue (type BERT, 384 dimensions), exécuté par
fastembed (ONNX, sans PyTorch). S'il ne peut pas être téléchargé, repli sur un
« hachage » de n-grammes de caractères : il compare les mots, pas vraiment le sens.
"""
import os
import re

import numpy as np

import config

_modele = None
VIDES = set("le la les un une des de du et ou à au aux en dans sur pour par avec est sont a ont qui que "
            "ce cette ces son sa ses leur leurs il elle ils elles on se ne pas plus d l s n qu c".split())


def _charger():
    global _modele
    if _modele is None:
        _modele = "hachage"
        if config.EMBEDDING_MODEL != "hachage":
            try:
                from fastembed import TextEmbedding
                _modele = TextEmbedding(config.EMBEDDING_MODEL, cache_dir=os.path.join(config.BASE, "data", "modele"))
            except Exception as e:
                print(f"[embeddings] modèle indisponible ({type(e).__name__}) : repli sur le hachage")
    return _modele


def is_fallback() -> bool:
    return _charger() == "hachage"


def nom() -> str:
    return "hachage de n-grammes" if is_fallback() else config.EMBEDDING_MODEL.split("/")[-1]


def embed(textes: list[str]) -> np.ndarray:
    """Renvoie une matrice (n_textes, dim) de vecteurs normalisés."""
    modele = _charger()
    if not textes:
        return np.zeros((0, 2048 if modele == "hachage" else 384), dtype=np.float32)
    if modele == "hachage":
        from sklearn.feature_extraction.text import HashingVectorizer
        propres = [" ".join(m for m in re.findall(r"\w+", t.lower()) if m not in VIDES) for t in textes]
        v = HashingVectorizer(analyzer="char_wb", ngram_range=(3, 5), n_features=2048).transform(propres).toarray()
    else:
        v = np.array(list(modele.embed(textes)))
    normes = np.linalg.norm(v, axis=1, keepdims=True)
    return (v / np.clip(normes, 1e-9, None)).astype(np.float32)


def article_text(a: dict) -> str:
    return f"{a['title']}. {a.get('summary', '')}"
