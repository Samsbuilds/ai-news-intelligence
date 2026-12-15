# 📰 AI News Intelligence

Projet d'**IA générative textuelle** : le système collecte les actualités d'un sujet,
les classe, regroupe celles qui parlent du même événement, écrit un résumé par
événement, repère les divergences entre journaux, analyse le ton de chaque source,
**mesure la fidélité** de ses propres résumés et permet de **discuter avec les actualités (RAG)**.
Il produit un **rapport quotidien** en Markdown.

---

## 🚀 Comment le faire fonctionner (pas à pas)

### Étape 1 : installer Python
Installe **Python 3.10 ou plus** depuis https://www.python.org/downloads/
(sous Windows, coche bien **« Add Python to PATH »** pendant l'installation).

### Étape 2 : ouvrir un terminal dans le dossier du projet
- Windows : ouvre le dossier `ai_news_intelligence`, clique dans la barre d'adresse, tape `cmd` puis Entrée.
- Mac / Linux : ouvre un terminal puis `cd chemin/vers/ai_news_intelligence`.

### Étape 3 : installer les bibliothèques
```bash
python -m venv venv
# Windows :
venv\Scripts\activate
# Mac / Linux :
source venv/bin/activate

pip install -r requirements.txt
```
(La première fois, ça peut prendre quelques minutes.)

### Étape 4 : choisir le LLM

**Option A, gratuit (recommandé) : Ollama, le LLM tourne sur ton PC**
1. Installe Ollama : https://ollama.com/download
2. Dans un terminal : `ollama pull qwen2.5:3b` (modèle léger, environ 2 Go)
3. Copie le fichier `.env.example` et renomme la copie en `.env` (rien à changer).

**Option B : avec une clé API (OpenAI ou Claude)**
1. Copie `.env.example` en `.env`
2. Dans `.env`, mets `LLM_PROVIDER=openai` et ta clé dans `OPENAI_API_KEY=...`
   (ou `LLM_PROVIDER=anthropic` et `ANTHROPIC_API_KEY=...`)
3. Installe la bibliothèque : `pip install openai` (ou `pip install anthropic`)

**Option C : juste tester sans LLM** : mets `LLM_PROVIDER=none` dans `.env`.
Tout marche, mais avec des méthodes simples (résumé extractif, mots-clés).

### Étape 5 : lancer l'application
```bash
streamlit run app.py
```
Le navigateur s'ouvre sur http://localhost:8501. Écris un sujet (ex. *intelligence artificielle*)
et clique sur **Générer le rapport**.
Pas d'Internet ? Coche **« Mode hors-ligne »** : le projet utilise des articles d'exemple
(fictifs) dans `data/sample_articles.json`.

### Autres commandes utiles
```bash
python main.py "intelligence artificielle"                     # rapport en ligne de commande
python main.py "intelligence artificielle" --offline           # avec les articles d'exemple
python main.py "intelligence artificielle" --ask "Que dit la presse sur la régulation ?"
python -m pytest tests -q                                      # lancer les tests
```
Les rapports sont enregistrés dans le dossier `reports/`.

### Problèmes fréquents
| Problème | Solution |
|---|---|
| « LLM indisponible » dans la barre latérale | Ollama n'est pas lancé : ouvre l'application Ollama, ou vérifie ta clé dans `.env` |
| « Aucun article trouvé » | Vérifie ta connexion Internet ou essaie un autre sujet ; sinon coche le mode hors-ligne |
| C'est lent | Normal avec Ollama sur un PC sans GPU ; baisse `MAX_ARTICLES` dans `.env` |
| `streamlit` introuvable | Tu as oublié d'activer l'environnement (`venv\Scripts\activate`) |

---

## 🏗️ Architecture

```
Flux RSS (Google News)
        │
        ▼
 1. Collecte ──► 2. Classification ──► 3. Sentiment
                                            │
                                            ▼
                             4. Embeddings + Clustering
                                (articles similaires)
                                            │
                     ┌──────────────────────┼─────────────────────┐
                     ▼                      ▼                     ▼
          5a. Résumé multi-docs   5b. Divergences        5c. Évaluation (fidélité)
                     └──────────────────────┼─────────────────────┘
                                            ▼
                                6. Rapport quotidien (.md)
                                            │
             Chat RAG : recherche hybride + réponse avec citations
```

| Fichier | Rôle |
|---|---|
| `config.py` | Paramètres (LLM, modèle d'embeddings, seuils) lus depuis `.env` |
| `src/collector.py` | Collecte RSS avec `feedparser`, nettoyage, suppression des doublons |
| `src/llm.py` | Appel au LLM (Ollama, OpenAI ou Claude) + lecture des réponses JSON |
| `src/embeddings.py` | Vecteurs des textes (Sentence-Transformers multilingue) |
| `src/classifier.py` | Classification en catégories |
| `src/clustering.py` | Regroupement des articles similaires |
| `src/summarizer.py` | Résumé multi-documents et détection des divergences |
| `src/sentiment.py` | Ton de chaque article et moyenne par source |
| `src/evaluation.py` | Score de fidélité des résumés, pertinence des réponses |
| `src/rag.py` | Recherche hybride et chat avec citations |
| `src/report.py` | Rapport Markdown |
| `src/pipeline.py` | Enchaîne toutes les étapes |
| `app.py` | Interface Streamlit |
| `main.py` | Version ligne de commande |
