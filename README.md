# AI News Intelligence

Une **galaxie 3D des actualités** pour un projet d'IA générative textuelle. Chaque étoile est un
article de presse. Les articles de sens proche se regroupent, et quand on pose une question,
les étoiles qui servent à répondre s'allument.

> **Version 2 en construction.** Fait : galaxie, questions avec sources, historique, articles complets.
> À venir : agents visibles en direct, Labo du cours, journal audio.

## Lancer le projet

**Windows** : installe [Python](https://www.python.org/downloads/) (coche « Add Python to PATH »),
puis double-clique sur `lancer.bat`. Le navigateur s'ouvre tout seul.

**Mac / Linux**
```bash
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
python serveur.py
```

Clique ensuite sur « Articles d'exemple » (fictifs, sans Internet) ou lance une vraie collecte.

**Ajouter un LLM (facultatif)** : installe [Ollama](https://ollama.com/download), puis
`ollama pull qwen2.5:3b`. Il est détecté tout seul. Pour OpenAI ou Claude, copie `.env.example`
en `.env`, mets ta clé, puis `pip install openai` ou `pip install anthropic`.
Sans LLM, les réponses sont des extraits exacts des articles.

## Comment ça marche

```
Flux RSS ─► texte complet ─► thème et ton ─► passages + vecteurs ─► mémoire (SQLite)
                                                                        │
              question ─► BM25 + vecteurs ─► fusion RRF ─► réponse citée┤
                                                                        │
                       galaxie 3D ◄── t-SNE + regroupement ◄────────────┘
```

| Fichier | Rôle |
|---|---|
| `serveur.py` | Serveur web (FastAPI), réponses envoyées en direct |
| `src/collector.py` | Flux RSS et texte complet des articles |
| `src/memoire.py` | Base vectorielle faite maison : SQLite + similarité cosinus avec NumPy |
| `src/embeddings.py` | Vecteurs des textes (Transformer multilingue, 384 dimensions) |
| `src/carte.py` | Passage de 384 à 3 dimensions avec t-SNE, voisins les plus proches |
| `src/clustering.py` | Regroupement des articles qui parlent du même événement |
| `src/rag.py` | Recherche hybride (BM25 + vecteurs + RRF) et réponse avec citations |
| `src/classifier.py`, `src/sentiment.py` | Thème et ton des articles |
| `src/summarizer.py`, `src/evaluation.py` | Résumés, divergences, score de fidélité |
| `src/llm.py` | Ollama, OpenAI ou Claude |
| `static/` | L'interface (Three.js) |

## Limites

- Si le modèle d'embeddings ne peut pas être téléchargé, le projet compare les mots (hachage de n-grammes)
  et non le sens. `static/demo/etat.json` a été calculé avec ce repli.
- Les liens Google News cachent l'adresse du journal : ces articles gardent seulement leur titre.
- t-SNE garde les voisinages, mais les grandes distances entre groupes ne veulent rien dire.

## Tests

```bash
pip install pytest httpx
python -m pytest tests -q
```
