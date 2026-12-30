"""Configuration centrale du projet (lue depuis le fichier .env s'il existe)."""
import os
from dotenv import load_dotenv

BASE = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(BASE, ".env"))

# Fournisseur du LLM : "ollama" (gratuit, local), "openai", "anthropic" ou "none" (sans LLM)
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "ollama").lower()

OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen2.5:3b")

# La clé Gemini se colle aussi directement dans le site. Le deuxième modèle sert si le premier a atteint sa limite.
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODELS = os.getenv("GEMINI_MODELS", "gemini-3.8-flash,gemini-3.5-flash-lite").split(",")

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")

ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
ANTHROPIC_MODEL = os.getenv("ANTHROPIC_MODEL", "claude-haiku-5-5")

# Modèle d'embeddings multilingue (Transformer, 384 dimensions). "hachage" = repli sans modèle.
EMBEDDING_MODEL = os.getenv(
    "EMBEDDING_MODEL", "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2")

CATEGORIES = ["Technologie", "Économie", "Politique", "Science", "Société", "Culture", "Sport"]

# Similarité cosinus minimale pour dire que deux articles parlent du même événement
SIMILARITY_THRESHOLD = float(os.getenv("SIMILARITY_THRESHOLD", "0.42"))

MAX_ARTICLES = int(os.getenv("MAX_ARTICLES", "30"))
PORT = int(os.getenv("PORT", "8000"))

# Flux généraux ajoutés à la recherche (seuls les articles du sujet sont gardés)
FLUX = [u for u in os.getenv("FLUX", ",".join([
    "https://www.francetvinfo.fr/titres.rss",
    "https://www.lemonde.fr/rss/une.xml",
    "https://www.20minutes.fr/feeds/rss-une.xml",
])).split(",") if u]

DB_FILE = os.getenv("DB_FILE", os.path.join(BASE, "data", "memoire.db"))
SAMPLE_FILE = os.path.join(BASE, "data", "sample_articles.json")
STATIC_DIR = os.path.join(BASE, "static")
