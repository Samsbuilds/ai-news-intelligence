"""Serveur web du projet.  Lancement : python serveur.py  puis http://localhost:8000"""
import json
import mimetypes
import sys
import threading
import webbrowser

from fastapi import Body, FastAPI
from fastapi.responses import Response, StreamingResponse
from fastapi.staticfiles import StaticFiles

import config
from src import agents, embeddings, pipeline, rag, rapport

# Sur certains Windows, .js est déclaré « texte » et le navigateur refuse alors les modules
mimetypes.add_type("text/javascript", ".js")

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
    return flux(rag.repondre_a_tout(q[:500], pipeline.collecter))


@app.get("/api/collecte")
def collecte(sujet: str = "", demo: bool = False):
    return flux(t if isinstance(t, dict) else {"type": "etape", "texte": t} for t in pipeline.collecter(sujet[:100], demo))


@app.get("/api/redaction")
def redaction():
    return flux(agents.preparer_journal())


@app.post("/api/pdf")
def pdf(journal: dict = Body(...)):
    nom = f"journal-{journal['date']}.pdf"
    return Response(rapport.journal_pdf(journal), media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{nom}"'})


app.mount("/", StaticFiles(directory=config.STATIC_DIR, html=True))


if __name__ == "__main__":
    import uvicorn
    print("Préparation du modèle de langue (environ 240 Mo à télécharger la première fois)...")
    print("Modèle prêt :", embeddings.nom())
    if "--sans-navigateur" not in sys.argv:
        threading.Timer(2, webbrowser.open, [f"http://localhost:{config.PORT}"]).start()
    print(f"\n  AI News Intelligence : http://localhost:{config.PORT}\n  (Ctrl+C pour arrêter)\n")
    uvicorn.run(app, host="127.0.0.1", port=config.PORT, log_level="warning")
