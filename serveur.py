"""Serveur web du projet.  Lancement : python serveur.py  puis http://localhost:8000"""
import json
import sys
import threading
import webbrowser

from fastapi import FastAPI
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles

import config
from src import pipeline, rag

app = FastAPI(title="AI News Intelligence")


def flux(generateur):
    """Envoie des événements au navigateur au fur et à mesure (Server-Sent Events)."""
    def lignes():
        try:
            for e in generateur:
                yield f"data: {json.dumps(e, ensure_ascii=False)}\n\n"
        except Exception as e:
            print(f"[serveur] {type(e).__name__} : {e}")
            yield f"data: {json.dumps({'type': 'erreur', 'texte': str(e)}, ensure_ascii=False)}\n\n"
    return StreamingResponse(lignes(), media_type="text/event-stream")


@app.get("/api/etat")
def etat():
    return pipeline.etat()


@app.get("/api/question")
def question(q: str):
    return flux(rag.repondre(q[:500]))


@app.get("/api/collecte")
def collecte(sujet: str = "", demo: bool = False):
    return flux({"type": "etape", "texte": t} for t in pipeline.collecter(sujet[:100], demo))


app.mount("/", StaticFiles(directory=config.STATIC_DIR, html=True))


if __name__ == "__main__":
    import uvicorn
    if "--sans-navigateur" not in sys.argv:
        threading.Timer(2, webbrowser.open, [f"http://localhost:{config.PORT}"]).start()
    print(f"\n  AI News Intelligence : http://localhost:{config.PORT}\n  (Ctrl+C pour arrêter)\n")
    uvicorn.run(app, host="127.0.0.1", port=config.PORT, log_level="warning")
