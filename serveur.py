"""Serveur web du projet.  Lancement : python serveur.py  puis http://localhost:8000"""
import json
import mimetypes
import sys
import threading
import webbrowser

from fastapi import Body, FastAPI, HTTPException
from fastapi.responses import Response, StreamingResponse
from fastapi.staticfiles import StaticFiles

import config
from src import agents, collectes, dossier, ecriture, embeddings, historique, llm, pipeline, rag, rapport

# Sur certains Windows, .js est déclaré « texte » et le navigateur refuse alors les modules
mimetypes.add_type("text/javascript", ".js")

app = FastAPI(title="AI News Intelligence")


@app.middleware("http")
async def toujours_a_jour(requete, suite):
    """Après une mise à jour du projet, le navigateur ne doit pas garder les anciens fichiers."""
    reponse = await suite(requete)
    reponse.headers["Cache-Control"] = "no-cache"
    return reponse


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
def question(q: str, sujet: str = ""):
    if sujet:  # question posée dans un dossier : on répond avec les articles de ce sujet
        return flux(rag.repondre(q[:500], sujet=sujet[:120]))
    historique.noter(rag.mots_cles(q[:500]) if "?" in q else q[:120])
    return flux(rag.repondre_a_tout(q[:500], pipeline.collecter))


@app.get("/api/collecte")
def collecte(sujet: str = "", demo: bool = False):
    if not demo:
        historique.noter(sujet[:100])
    return flux(t if isinstance(t, dict) else {"type": "etape", "texte": t} for t in pipeline.collecter(sujet[:100], demo))


@app.get("/api/redaction")
def redaction(sujet: str = "", style: str = "detaillee", langue: str = "fr"):
    return flux(enregistrer("journal", sujet[:120], agents.preparer_journal(sujet=sujet[:120], style=style, langue=langue)))


@app.get("/api/dossier")
def un_dossier(sujet: str, style: str = "detaillee", langue: str = "fr", contre: str = ""):
    if contre:
        return flux(enregistrer("dossier", f"{sujet[:60]} contre {contre[:60]}", dossier.comparer(sujet[:60], contre[:60], langue)))
    return flux(enregistrer("dossier", sujet[:120], dossier.preparer(sujet[:120], style, langue)))


@app.post("/api/modifier")
def modifier(doc: dict = Body(), consigne: str = Body(max_length=300)):
    return flux(enregistrer("dossier", doc.get("sujet") or doc["titre"][:120], dossier.modifier(doc, consigne)))


@app.post("/api/expliquer")
def expliquer(mot: str = Body(max_length=80), contexte: str = Body(max_length=600), langue: str = Body("fr")):
    try:
        return ecriture.expliquer(mot, contexte, langue if langue in ecriture.LANGUES else "fr")
    except RuntimeError as e:
        raise HTTPException(404, str(e)) from e


def enregistrer(genre, sujet, generateur):
    """Laisse passer les événements, et garde le document final dans l'historique."""
    for e in generateur:
        if e["type"] == genre and e.get("dossier", e)["articles"]:
            historique.garder(genre, sujet, e.get("dossier", e))
        yield e


@app.get("/api/collectes")
def toutes_les_collectes():
    return collectes.liste()


@app.post("/api/collectes")
def creer_collecte(nom: str = Body(embed=True, max_length=60)):
    try:
        return {"id": collectes.creer(nom)}
    except ValueError as e:
        raise HTTPException(400, str(e)) from e


@app.post("/api/collectes/{numero}")
def ranger(numero: int, type: str = Body(max_length=20), titre: str = Body(max_length=400), contenu: dict = Body()):
    try:
        return {"nouveau": collectes.ranger(numero, type, titre, contenu)}
    except ValueError as e:
        raise HTTPException(404, str(e)) from e


@app.get("/api/collectes/article/{numero}")
def lire_range(numero: int):
    d = collectes.lire(numero)
    if not d:
        raise HTTPException(404)
    return d


@app.delete("/api/collectes/article/{numero}")
def retirer(numero: int):
    collectes.retirer(numero)


@app.delete("/api/collectes/{numero}")
def supprimer_collecte(numero: int):
    collectes.supprimer(numero)


@app.get("/api/ia")
def quelle_ia():
    """Quel LLM écrit. La clé elle-même n'est jamais renvoyée."""
    return {"nom": llm.nom() if llm.is_available() else None, "cle": bool(llm.cle()), "local": llm.modele_local(), "lent": llm.lent(), "alerte": llm.alerte}


@app.post("/api/ia")
def brancher_ia(cle: str = Body(embed=True)):
    try:
        llm.brancher(cle.strip())
    except (llm.LLMError, OSError) as e:
        raise HTTPException(400, str(e) if isinstance(e, llm.LLMError) else "Google est injoignable. Vérifie ta connexion Internet.") from e
    return quelle_ia()


@app.delete("/api/ia")
def debrancher_ia():
    llm.debrancher()
    return quelle_ia()


@app.get("/api/historique")
def tout_l_historique():
    return historique.liste()


@app.get("/api/document/{numero}")
def un_document(numero: int):
    d = historique.document(numero)
    if not d:
        raise HTTPException(404)
    return d


@app.delete("/api/document/{numero}")
def supprimer_document(numero: int):
    historique.supprimer_document(numero)


@app.delete("/api/sujet/{cle:path}")
def supprimer_sujet(cle: str):
    historique.supprimer_sujet(cle)
    pipeline.oublier_le_calcul()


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
