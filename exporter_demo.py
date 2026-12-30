"""Fabrique static/demo/etat.json : la version de démonstration qui marche sans serveur."""
import json
import os
import tempfile

os.environ["DB_FILE"] = os.path.join(tempfile.mkdtemp(), "demo.db")
os.environ["LLM_PROVIDER"] = "none"

import config  # noqa: E402
from src import agents, pipeline  # noqa: E402

for etape in pipeline.collecter("", demo=True):
    print("-", etape)
chemin = os.path.join(config.STATIC_DIR, "demo", "etat.json")
os.makedirs(os.path.dirname(chemin), exist_ok=True)
with open(chemin, "w", encoding="utf-8") as f:
    # La séance de rédaction est enregistrée telle quelle, puis rejouée par la démonstration
    json.dump({**pipeline.etat(), "redaction": list(agents.preparer_journal())}, f, ensure_ascii=False)
print("Écrit :", chemin)
