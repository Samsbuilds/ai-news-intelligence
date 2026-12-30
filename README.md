# AI News Intelligence

Une **salle de rédaction IA** pour un projet d'IA générative textuelle, en cinq espaces :

- **Galaxie** : chaque étoile est un article. Tape ou dicte n'importe quel sujet : le projet cherche de vrais
  articles, les place par sens, puis l'IA écrit un article complet avec ses sources.
- **Rédaction** : quatre agents (chef, reporter, rédacteur, vérificateur) préparent sous tes yeux le journal
  du sujet que tu choisis. Le vérificateur renvoie les phrases sans preuve.
- **Collectes** : tes dossiers personnels. Tu leur donnes un nom et tu y ranges les articles écrits par l'IA.
- **Historique** : tous les sujets cherchés et tous les textes déjà préparés.
- **Labo** : tokens, embeddings, positions, attention, température, top-p et LoRA, calculés en direct
  par un mini-Transformer codé et entraîné pour ce projet.

## Ce que tu peux faire avec un article

- Choisir le **style** (détaillé, court, « explique-moi simplement », post Instagram) et la **langue** (français, arabe, anglais).
- **Comparer** deux sujets côte à côte.
- L'**écouter**, le télécharger en **PDF**, le ranger dans une **collecte**.
- Le **modifier avec l'IA** (« plus court », « ajoute une conclusion »), et revenir à la version d'avant.
- **Sélectionner un mot** pour que l'IA l'explique, et poser des questions sur le sujet.

## Lancer le projet

**Windows**
1. Installe [Python](https://www.python.org/downloads/) (3.10 ou plus) et coche « Add Python to PATH ».
2. Dézippe le dossier (clic droit, « Extraire tout »).
3. Double-clique sur `lancer.bat`. La première fois, l'installation prend quelques minutes.
   Le navigateur s'ouvre ensuite tout seul sur http://localhost:8000.

**Mac / Linux**
```bash
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
python serveur.py
```

Au premier lancement, le modèle d'embeddings (environ 240 Mo) se télécharge une seule fois.

## Brancher une IA

Dans le site, clique sur « Brancher une IA ».

1. **Gemini (conseillé, gratuit)** : crée une clé sur [Google AI Studio](https://aistudio.google.com/apikey)
   et colle-la dans le site. Elle reste sur ton ordinateur (`data/ia.json`, jamais envoyé sur GitHub).
   Si un modèle Gemini est saturé, le site passe au suivant après 15 secondes. Le gratuit a une limite par jour, et Google peut utiliser les textes envoyés pour améliorer ses produits.
2. **Ollama (sans Internet, plus lent)** : installe [Ollama](https://ollama.com/download), puis tape
   `ollama pull qwen2.5:3b` dans un terminal. Il est détecté tout seul et prend le relais si Gemini ne répond pas.
   Ce petit modèle ne sait pas écrire l'arabe correctement : l'arabe demande Gemini.

Pour OpenAI ou Claude : copie `.env.example` en `.env`, mets ta clé, puis
`venv\Scripts\python -m pip install openai` (ou `anthropic`).
Sans LLM, tout marche aussi : les textes sont alors des phrases exactes des articles.
Les styles, l'anglais, l'arabe et « modifier avec l'IA » demandent une IA.

## Le cours dans le projet

| Notion | Où la voir | Code |
|---|---|---|
| Tokenisation BPE | Labo | `labo/bpe.py` |
| Embeddings | Labo, Galaxie | `src/embeddings.py` |
| Positions : sinus et RoPE | Labo | `labo/modele.py`, `static/js/labo.js` |
| Attention à plusieurs têtes, masque causal | Labo | `labo/modele.py`, `static/js/modele.js` |
| Transformer (type GPT) et entraînement | Labo | `labo/entrainer.py` |
| Température et top-p | Labo | `static/js/modele.js` |
| Fine-tuning LoRA | Labo | `labo/modele.py`, `labo/entrainer.py` |
| Classification zero-shot | Couleurs des étoiles | `src/classifier.py` |
| Similarité, clustering, t-SNE | Galaxie | `src/clustering.py`, `src/carte.py` |
| Base vectorielle et RAG hybride (BM25 + vecteurs + RRF) | Réponses avec sources | `src/memoire.py`, `src/rag.py` |
| Prompts, sorties JSON, streaming | Rédaction | `src/llm.py`, `src/agents.py` |
| Agents et outils | Rédaction | `src/agents.py` |
| Résumé de plusieurs documents, divergences | Édition du jour | `src/agents.py`, `src/summarizer.py` |
| Génération guidée par le style, traduction, réécriture | Articles | `src/ecriture.py`, `src/dossier.py` |
| Évaluation et hallucinations | Vérificateur, score de fidélité | `src/evaluation.py` |
| Analyse de sentiment | Fiche d'un article | `src/sentiment.py` |

## Comment ça marche

```
Sujet ─► Bing News + Google News + flux RSS ─► texte des articles ─► thème, ton, vecteurs ─► mémoire SQLite
                                                                                                  │
 Galaxie 3D  ◄── t-SNE + regroupement ◄───────────────────────────────────────────────────────────┤
 Réponse     ◄── LLM ou extraits ◄── fusion RRF ◄── BM25 + vecteurs ◄── question ─────────────────┤
 Journal     ◄── vérificateur ⇄ rédacteur ◄── reporter ◄── chef ◄─────────────────────────────────┘
```

## Le mini-Transformer

| | |
|---|---|
| Architecture | type GPT : 4 couches, 6 têtes, 192 dimensions, RoPE, RMSNorm |
| Paramètres | 2 164 416, plus 36 864 pour LoRA (1,7 %) |
| Vocabulaire | 2 048 tokens, BPE appris par nous |
| Textes | 35 663 phrases : UD French-GSD, Sequoia, PUD et un extrait d'Europarl |
| Erreur de validation | 7,66 au départ, 3,24 après 3 830 pas (26 minutes sur processeur) |
| LoRA | 3,62 avant, 3,48 après, sur deux événements jamais vus à l'entraînement (meilleur point gardé) |

Les calculs du navigateur (`static/js/modele.js`) donnent les mêmes scores que PyTorch sur la phrase de contrôle.

Pour le réentraîner : `pip install torch numpy` puis `python labo/entrainer.py`
(`--lora-seul` refait seulement l'adaptation), ou avec un GPU gratuit :
[ouvrir dans Google Colab](https://colab.research.google.com/github/Samsbuilds/ai-news-intelligence/blob/v2/labo/entrainer_colab.ipynb).

## N'importe quel sujet ?

Essai du 30 décembre 2026 avec de vrais flux : 88 sujets variés (noms, questions, fautes de frappe, arabe, japonais,
sujets rares). Tous ont donné des articles, et environ 85 étaient bien dans le sujet. Ratés connus : « C'est quoi un
Transformer en IA ? » (compris comme le verbe), « coup d'afrique », et « inflasion » (articles en espagnol).
Si la presse a moins de 4 articles, le projet complète avec Wikipédia. Sans Internet, il le dit et n'invente rien.

## Limites

- Les 52 articles de départ sont **fictifs**. Ils disparaissent dès que de vrais articles arrivent.
- Certains journaux bloquent la lecture de leurs pages : on garde alors le titre et le résumé.
  Les liens Google News cachent l'adresse du journal : ces articles gardent souvent leur titre seul.
- L'écoute utilise les voix de l'appareil : pour l'arabe, il faut une voix arabe installée dans Windows.
- La dictée marche dans Chrome et Edge, avec Internet et l'autorisation du micro.
- L'IA peut se tromper malgré le vérificateur : relis avant de rendre.
- Sans LLM, le vérificateur compare les mots avec les sources : il peut se tromper sur une reformulation.
- t-SNE garde les voisinages, mais la distance entre deux groupes éloignés ne veut rien dire.
- Le mini-Transformer est tout petit : il imite la forme du français, il n'informe pas.

## Tests

```bash
pip install pytest httpx
python -m pytest tests -q
```
Les tests n'utilisent ni Internet ni vrai LLM (de faux serveurs Ollama et Gemini vérifient les échanges).
Un test du masque causal est ignoré si PyTorch n'est pas installé.
