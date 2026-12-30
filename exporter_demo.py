"""Fabrique static/demo/etat.json : la version de démonstration qui marche sans serveur."""
import json
import os
import tempfile

os.environ["DB_FILE"] = os.path.join(tempfile.mkdtemp(), "demo.db")
os.environ["LLM_PROVIDER"] = "none"

import config  # noqa: E402
from src import pipeline  # noqa: E402

for etape in pipeline.collecter("", demo=True):
    print("-", etape)
chemin = os.path.join(config.STATIC_DIR, "demo", "etat.json")
os.makedirs(os.path.dirname(chemin), exist_ok=True)
with open(chemin, "w", encoding="utf-8") as f:
    json.dump(pipeline.etat(), f, ensure_ascii=False)
print("Écrit :", chemin)
