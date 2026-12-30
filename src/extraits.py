"""Choisir des phrases qui parlent vraiment du sujet, et mesurer si un texte reste dans le sujet.

Copier une phrase exacte ne suffit pas : elle peut être vraie et hors sujet. On compare donc le sens de chaque
phrase (embeddings) avec le titre et le début de l'article principal.
"""
import re

import numpy as np

from src.embeddings import article_text, embed, is_fallback
from src.evaluation import _words
from src.nettoyage import phrases_utiles

PROCHE = 0.5      # deux articles racontent la même actualité
DANS_SUJET = 0.3  # une phrase parle de cette actualité


def seuil(valeur: float) -> float:
    return valeur / 5 if is_fallback() else valeur  # le repli par hachage donne des similarités bien plus basses


def meme_actualite(sources: list[dict]) -> list[dict]:
    """Garde l'article principal (le premier) et ceux qui racontent la même chose, une seule fois par journal."""
    v = embed([article_text(s) for s in sources])
    gardes, journaux = [], set()
    for s, sim in zip(sources, v @ v[0]):
        nom = re.sub(r"\s+(via|on|sur) MSN$", "", s["source"], flags=re.I).lower()
        if s is sources[0] or sim >= seuil(PROCHE) and nom not in journaux:
            gardes.append(s)
            journaux.add(nom)
    return gardes


def rapport_au_sujet(phrases: list[str], titre: str, principal: dict) -> np.ndarray:
    """Similarité de chaque phrase avec le sujet (0 à 1)."""
    if not phrases:
        return np.zeros(0)
    v = embed([titre, article_text(principal), *phrases])
    return (v[2:] @ v[:2].T).max(axis=1)


def choisir_phrases(titre: str, sources: list[dict], n_principal: int, n_autres: int, minimum: float = DANS_SUJET) -> list[tuple[int, list[str]]]:
    """L'article principal d'abord, dans son ordre, puis ce que les autres journaux ajoutent de nouveau."""
    choix, dits = [], [_words(titre)]
    for i, s in enumerate(sources, 1):
        phrases, gardees = phrases_utiles(s)[:25], []
        for p, note in zip(phrases, rapport_au_sujet(phrases, titre, sources[0])):
            m = _words(p)
            deja = any(len(m & d) > 0.5 * min(len(m), len(d)) for d in dits[1:]) or len(m & dits[0]) >= 0.8 * len(m)
            if note >= seuil(minimum) and not deja and len(gardees) < (n_autres if choix else n_principal):
                gardees.append(p)
                dits.append(m)
        if gardees:
            choix.append((i, gardees))
    return choix


def coherence(texte: str, titre: str, principal: dict) -> float:
    """Part des phrases du texte qui parlent bien du sujet."""
    phrases = [p for p in re.split(r"(?<=[.!?…])\s+|\n+", re.sub(r"\s*\[\d+\]", "", texte)) if len(p) > 15]
    notes = rapport_au_sujet(phrases, titre, principal)
    return round(float((notes >= seuil(DANS_SUJET)).mean()), 2) if len(notes) else 0.0
