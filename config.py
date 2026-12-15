"""Configuration centrale du projet (lue depuis le fichier .env)."""
import os
from dotenv import load_dotenv

load_dotenv()

# Fournisseur du LLM : "ollama" (gratuit, local), "openai", "anthropic" ou "none" (sans LLM)
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "ollama").lower()

OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen2.5:3b")

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")

ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
ANTHROPIC_MODEL = os.getenv("ANTHROPIC_MODEL", "claude-haiku-5-5")

# Modèle d'embeddings (multilingue, marche en français)
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "paraphrase-multilingual-MiniLM-L12-v2")

# Catégories pour la classification
CATEGORIES = ["Technologie", "Économie", "Politique", "Science", "Société", "Culture", "Sport"]

# Seuil de similarité cosinus pour dire que deux articles parlent du même événement
SIMILARITY_THRESHOLD = float(os.getenv("SIMILARITY_THRESHOLD", "0.55"))

MAX_ARTICLES = int(os.getenv("MAX_ARTICLES", "30"))
REPORTS_DIR = os.path.join(os.path.dirname(__file__), "reports")
SAMPLE_FILE = os.path.join(os.path.dirname(__file__), "data", "sample_articles.json")
