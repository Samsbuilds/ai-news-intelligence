"""Ajout : chat avec les actualités (RAG) avec citation des sources.

1. Recherche hybride : lexicale (TF-IDF, proche de BM25) + sémantique (embeddings)
2. Fusion des deux classements avec Reciprocal Rank Fusion (RRF)
3. Le LLM répond uniquement à partir des articles retrouvés et les cite [1], [2]...
"""
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer

from src import llm
from src.embeddings import embed, article_text


def _rank(scores: np.ndarray) -> np.ndarray:
    """Position de chaque document dans le classement (0 = meilleur)."""
    order = np.argsort(-scores)
    ranks = np.empty_like(order)
    ranks[order] = np.arange(len(scores))
    return ranks


def hybrid_search(question: str, articles: list[dict], k: int = 5) -> list[dict]:
    texts = [article_text(a) for a in articles]

    # Recherche lexicale (mots exacts)
    tfidf = TfidfVectorizer().fit(texts + [question])
    lexical = (tfidf.transform(texts) @ tfidf.transform([question]).T).toarray().ravel()

    # Recherche sémantique (sens)
    vectors = embed(texts + [question])
    semantic = vectors[:-1] @ vectors[-1]

    # Reciprocal Rank Fusion : score = somme de 1 / (60 + rang)
    rrf = 1 / (60 + _rank(lexical)) + 1 / (60 + _rank(semantic))
    best = np.argsort(-rrf)[:k]
    return [articles[i] for i in best]


def answer(question: str, articles: list[dict], k: int = 5, use_llm: bool = True) -> dict:
    docs = hybrid_search(question, articles, k)
    context = "\n".join(f"[{i + 1}] ({d['source']}) {article_text(d)}" for i, d in enumerate(docs))
    if use_llm:
        try:
            prompt = (f"Articles :\n{context}\n\nQuestion : {question}\n\n"
                      "Réponds en utilisant UNIQUEMENT ces articles et cite-les avec [1], [2]... "
                      "Si l'information n'y est pas, dis-le.")
            return {"answer": llm.ask(prompt), "sources": docs}
        except Exception as e:
            print(f"[rag] repli : {e}")
    text = "Mode sans LLM : voici les articles les plus pertinents.\n" + "\n".join(
        f"[{i + 1}] {d['title']} ({d['source']})" for i, d in enumerate(docs))
    return {"answer": text, "sources": docs}
