"""Tests rapides, sans Internet ni LLM.  Lancement : python -m pytest tests -q"""
import http.server
import json
import os
import re
import socket
import tempfile
import threading
import time

os.environ.update(LLM_PROVIDER="none", EMBEDDING_MODEL="hachage",
                  DB_FILE=os.path.join(tempfile.mkdtemp(), "test.db"))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import config  # noqa: E402
import serveur  # noqa: E402
from src import agents, classifier, collector, ecriture, evaluation, llm, memoire, pipeline, rag  # noqa: E402
from src.nettoyage import phrases_utiles  # noqa: E402
from src.summarizer import chiffres_opposes  # noqa: E402

RSS = """<?xml version="1.0"?><rss version="2.0"><channel><title>Flux test</title>
<item><title>Titre A - Le Journal</title><description>&lt;b&gt;Résumé&lt;/b&gt; A</description>
<link>http://www.bing.com/news/apiclick.aspx?url=https%3a%2f%2fjournal.fr%2fa&amp;c=1</link>
<pubDate>Mon, 14 Dec 2026 10:00:00 GMT</pubDate><source url="https://x">Le Journal</source></item>
</channel></rss>"""


@pytest.fixture(scope="module", autouse=True)
def memoire_remplie():
    list(pipeline.collecter("", demo=True))


def test_lecture_rss(tmp_path):
    f = tmp_path / "feed.xml"
    f.write_text(RSS, encoding="utf-8")
    a = collector.fetch_feed(str(f))[0]
    assert (a["title"], a["source"], a["summary"]) == ("Titre A", "Le Journal", "Résumé A")
    assert a["link"] == "https://journal.fr/a" and a["day"] == "2026-12-14"


def test_pas_de_doublons():
    n = len(memoire.articles())
    assert memoire.ajouter(collector.load_sample()) == 0
    assert len(memoire.articles()) == n == 52


def test_decoupage_garde_tout_le_texte():
    texte = " ".join(f"Phrase numéro {i}." for i in range(200))
    passages = memoire.decouper(texte, 300)
    assert " ".join(passages) == texte and max(map(len, passages)) <= 320


def test_galaxie():
    e = pipeline.etat()
    assert all(len(a["pos"]) == 3 for a in e["articles"])
    assert sorted(i for ev in e["evenements"] for i in ev["articles"]) == sorted(a["id"] for a in e["articles"])
    # Les voisins d'un article du sujet « inondations » parlent aussi des inondations
    a = next(a for a in e["articles"] if a["title"].startswith("Inondations : des milliers"))
    titres = {x["id"]: x["title"] + x["summary"] for x in e["articles"]}
    assert "inondation" in titres[a["voisins"][0][0]].lower()


def test_recherche_et_reponse():
    evts = list(rag.repondre("Combien d'habitants ont été évacués ?"))
    assert "évacués" in evts[0]["sources"][0]["title"]
    assert "[" in evts[1]["texte"] and evts[-1]["type"] == "fin"


def test_classification_sans_llm():
    a = [{"id": 0, "title": "Le championnat de football reprend", "summary": ""},
         {"id": 1, "title": "Un assistant IA pour tous", "summary": ""}]
    assert [x["category"] for x in classifier.classify(a, use_llm=False)] == ["Sport", "Technologie"]


def test_fidelite():
    src = ["La start-up a levé 500 millions d'euros pour un modèle de langage."]
    assert evaluation.lexical_faithfulness("La start-up a levé 500 millions d'euros.", src) == 1.0
    assert evaluation.lexical_faithfulness("Le président visite la Lune demain matin.", src) == 0.0


def test_serveur(monkeypatch):
    from serveur import app

    def sans_internet(sujet, rapide=False):
        raise RuntimeError("Aucun flux n'est accessible.")
        yield

    monkeypatch.setattr(pipeline, "collecter", sans_internet)
    c = TestClient(app)
    assert len(c.get("/api/etat").json()["articles"]) == 52
    reponse = c.get("/api/question", params={"q": "puces"}).text
    assert '"type": "alerte"' in reponse and '"type": "sources"' in reponse  # répond quand même, avec la mémoire
    assert "AI News Intelligence" in c.get("/").text


def test_agents():
    evts = list(agents.preparer_journal())
    journal = evts[-1]
    assert len(journal["articles"]) == 3 and journal["audio"]
    # Le vérificateur a bien renvoyé au moins un article, et la correction cite l'autre chiffre
    assert any(e["type"] == "verdict" and not all(p["ok"] for p in e["phrases"]) for e in evts)
    corriges = [a for a in journal["articles"] if a["corrections"]]
    assert corriges and all("varie selon les journaux" in a["texte"] for a in corriges)


def test_verificateur_refuse_une_invention():
    source = [{"id": 1, "source": "A", "title": "Pluie", "summary": "Il pleut depuis trois jours.", "content": ""}]
    verdict = list(agents.verifier("Il pleut depuis trois jours. [1] Un dragon attaque la mairie. [1]", source, False))[-1]
    assert [p["ok"] for p in verdict["phrases"]] == [True, False]


def test_question_sur_un_theme():
    themes = {a["id"]: a["category"] for a in memoire.articles()}
    assert all(themes[s["id"]] == "Sport" for s in rag.chercher("Sport", 4))


def test_texte_complet_sans_menus(tmp_path):
    """Une page d'article servie en local : on garde le texte, pas le menu."""
    import functools
    import http.server
    import threading
    paragraphes = "".join(f"<p>Le conseil municipal a voté le point numéro {i} après un long débat public.</p>" for i in range(8))
    (tmp_path / "a.html").write_text(
        "<html><head><title>Vote</title></head><body><nav><a href='/'>Accueil Abonnement Connexion</a></nav>"
        f"<article><h1>Vote du conseil</h1>{paragraphes}</article><footer>Mentions légales</footer></body></html>",
        encoding="utf-8")
    gestion = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(tmp_path))
    serveur = http.server.ThreadingHTTPServer(("127.0.0.1", 0), gestion)
    threading.Thread(target=serveur.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{serveur.server_port}"
    texte = collector.texte_complet({"link": f"{base}/a.html"})
    absent = collector.texte_complet({"link": f"{base}/absent.html"})
    serveur.shutdown()
    assert "point numéro 7" in texte and "Abonnement" not in texte and absent == ""


def test_labo_tokenisation_et_masque():
    """Le découpage BPE ne perd aucune lettre, et un mot futur ne change pas le calcul des mots précédents."""
    import sys
    sys.path.insert(0, "labo")
    from bpe import Tokeniseur, entrainer
    vocab, fusions = entrainer(["le chat dort", "le chien dort", "le chat mange"] * 5, 40)
    tok = Tokeniseur(vocab, fusions)
    ids = tok.coder("le chat dort")
    assert "".join(vocab[i] for i in ids) == "le chat dort" and len(ids) < len("le chat dort")
    torch = pytest.importorskip("torch")
    from modele import MiniGPT
    m = MiniGPT(50).eval()
    a, b = torch.tensor([[1, 2, 3, 4]]), torch.tensor([[1, 2, 3, 9]])
    with torch.no_grad():
        assert torch.allclose(m(a)[0, :3], m(b)[0, :3], atol=1e-5)


def test_journal_avec_un_llm_simule(monkeypatch):
    """Un faux serveur Ollama : on vérifie les échanges avec un LLM, sans juger la qualité de ses textes."""
    import http.server
    import json
    import threading

    import config
    demandes = []

    class FauxOllama(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            self._envoyer([{"models": [{"name": "faux:latest"}]}])

        def do_POST(self):
            prompt = json.loads(self.rfile.read(int(self.headers["Content-Length"])))["messages"][-1]["content"]
            demandes.append(prompt)
            if '"recherches"' in prompt:
                texte = '{"recherches": ["chiffres", "réactions"]}'
            elif '"voix"' in prompt:
                texte = '[{"voix": 0, "texte": "Bonjour."}, {"voix": 1, "texte": "Au revoir."}]'
            elif "PHRASES :" in prompt:
                texte = '{"1": "Rien de tel dans les sources."}' if "Un dragon" in prompt else "{}"
            else:
                texte = "Voici une phrase tirée de la source. [1] Un dragon attaque la mairie. [1]"
            self._envoyer([{"message": {"content": m + " "}} for m in texte.split(" ")])

        def _envoyer(self, lignes):
            self.send_response(200)
            self.end_headers()
            for x in lignes:
                self.wfile.write((json.dumps(x) + "\n").encode())

    serveur = http.server.ThreadingHTTPServer(("127.0.0.1", 0), FauxOllama)
    threading.Thread(target=serveur.serve_forever, daemon=True).start()
    monkeypatch.setattr(config, "LLM_PROVIDER", "ollama")
    monkeypatch.setattr(config, "OLLAMA_MODEL", "faux")
    monkeypatch.setattr(llm, "lent", lambda: False)  # un LLM rapide : il enquête et vérifie aussi
    monkeypatch.setattr(config, "OLLAMA_URL", f"http://127.0.0.1:{serveur.server_port}")
    evts = list(agents.preparer_journal())
    reponse = list(rag.repondre("Que disent les articles sur les puces ?"))
    serveur.shutdown()
    journal = evts[-1]
    assert evts[0]["mode"] == "faux" and journal["audio"][0]["texte"] == "Bonjour."
    assert any(e["type"] == "verdict" and not all(p["ok"] for p in e["phrases"]) for e in evts)
    # Le LLM simulé s'obstine : la phrase inventée ne doit jamais être publiée
    assert journal["articles"] and all("dragon" not in a["texte"] for a in journal["articles"])
    assert reponse[-1]["mode"] == "faux" and any("SOURCES" in d for d in demandes)


def test_presse_vide_puis_wikipedia(monkeypatch):
    """Si la presse n'a rien, on complète avec Wikipédia ; si tout est coupé, on le dit sans rien inventer."""
    class Reponse:
        content = b"<rss><channel></channel></rss>"

        def raise_for_status(self):
            pass

        def json(self):
            return {"query": {"pages": {"1": {"title": "Zythologie", "index": 1, "touched": "2026-11-02T08:00:00Z",
                    "fullurl": "https://fr.wikipedia.org/wiki/Zythologie",
                    "extract": "La zythologie est l'étude de la bière. Elle décrit sa fabrication."}}}}

    monkeypatch.setattr(collector.requests, "get", lambda *a, **k: Reponse())
    a = collector.collect("zythologie", rapide=True, log=lambda t: None)
    assert [(x["source"], x["day"]) for x in a] == [("Wikipédia", "2026-11-02")] and "bière" in a[0]["summary"]

    def coupe(*a, **k):
        raise collector.requests.ConnectionError("coupé")

    monkeypatch.setattr(collector.requests, "get", coupe)
    evts = list(rag.repondre_a_tout("xylophone moldave", pipeline.collecter))
    assert any(e["type"] == "alerte" for e in evts)
    assert [e["sources"] for e in evts if e["type"] == "sources"] == [[]]


def test_faute_de_frappe():
    """Les articles trouvés à l'instant passent devant, même si le mot est mal écrit."""
    memoire.ajouter([{"title": "Kylian Mbappé marque deux buts", "summary": "Le Real gagne.", "content": "",
                      "source": "A", "link": "https://journal.fr/m", "published": "", "day": "2026-12-20", "topic": "Mbapé",
                      "category": "Sport", "sentiment": "neutre", "sentiment_score": 0.0}])
    assert "Mbappé" in rag.chercher("Mbapé", 3, sujet="Mbapé")[0]["title"]


def _article(titre, lien, resume=""):
    return {"title": titre, "summary": resume, "content": "", "source": "Le Journal", "link": lien, "published": "",
            "day": "2026-12-20", "topic": "essai", "category": "Culture", "sentiment": "neutre", "sentiment_score": 0.0}


def test_collectes_successives(monkeypatch):
    """Chaque collecte s'ajoute aux précédentes, et le bilan dit exactement ce qui est nouveau."""
    lot = {"a": 3, "b": 2}
    monkeypatch.setattr(pipeline.collector, "collect", lambda sujet, **k: [
        _article(f"Sujet {sujet} numéro {i}", f"https://journal.fr/{sujet}{i}") for i in range(lot[sujet])])
    avant = len([a for a in memoire.articles() if "example.com" not in a["link"]])
    bilans = [list(pipeline.collecter(s))[-1] for s in ("a", "b", "a")]
    assert [b["nouveaux"] for b in bilans] == [3, 2, 0]
    assert [b["total"] for b in bilans] == [avant + 3, avant + 5, avant + 5]
    assert [len(b["ids"]) for b in bilans] == [3, 2, 3]  # rien de nouveau : on montre ceux déjà là
    with pytest.raises(RuntimeError):
        list(pipeline.collecter("", demo=True))  # pas d'exemples fictifs au milieu des vrais


def test_journal_avec_des_titres_seuls():
    """Des sources réduites à leur titre donnent quand même un article cité, jamais une feuille vide."""
    sources = [{**_article("Un polybag LEGO arrive : que contient-il ? Réponse", "https://j.fr/1"), "id": 1}]
    texte = "".join(agents.rediger("LEGO", sources, False)).strip()
    assert "Un polybag LEGO arrive" in texte and texte.endswith("[1]")
    assert all(p["ok"] for p in list(agents.verifier(texte, sources, False))[-1]["phrases"])
    parasite = {**sources[0], "summary": "Pour sauvegarder un article vous devez être connecté à votre compte."}
    assert "connecté" not in "".join(agents.rediger("LEGO", [parasite], False))


def test_rapport_pdf():
    from serveur import app
    journal = {"date": "2026-12-30", "mode": None, "articles": [{
        "titre": "L'économie « circulaire » décolle… à 100 €", "categorie": "Économie", "texte": "Un œuf coûte 1 €. [1]",
        "corrections": 1, "fidelite": 1.0, "sources": [
            {"id": 1, "title": "المغرب", "source": "日本", "link": "https://j.fr/1", "day": "2026-12-20"}]}]}
    r = TestClient(app).post("/api/pdf", json=journal)
    assert r.status_code == 200 and r.content.startswith(b"%PDF") and len(r.content) > 5000


def test_site_qui_ne_repond_jamais_jusqu_au_bout(monkeypatch):
    """Un site qui envoie sa page au compte-gouttes ne bloque pas la collecte."""
    import time

    monkeypatch.setattr(collector, "texte_complet", lambda a: time.sleep(3) or "tard" if "lent" in a["link"] else "Texte lu.")
    messages, articles = [], [_article("A", "https://j.fr/a"), _article("B", "https://j.fr/lent")]
    debut = time.monotonic()
    collector._lire_textes(articles, 0.5, messages.append)
    assert time.monotonic() - debut < 1.5 and [a["content"] for a in articles] == ["Texte lu.", ""]
    assert "trop lents" in messages[-1]


def test_exemples_melanges_nettoyes():
    """Une mémoire où des exemples fictifs côtoient de vrais articles est réparée au chargement."""
    memoire.ajouter([{**_article("Faux", "https://example.com/faux")}, _article("Vrai", "https://journal.fr/vrai")])
    pipeline.oublier_le_calcul()
    assert not [a for a in pipeline.etat()["articles"] if "example.com" in a["link"]]


def _faux_gemini(monkeypatch, repondre):
    """Un faux service Gemini : `repondre(modele, prompt)` donne (statut, texte)."""
    demandes = []

    class Faux(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_POST(self):
            d = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            demandes.append((d["model"], self.headers["Authorization"]))
            statut, texte = repondre(d["model"], d["messages"][-1]["content"])
            self.send_response(statut)
            self.end_headers()
            if statut == 200:
                for m in re.findall(r"\S+\s*", texte):
                    self.wfile.write(f"data: {json.dumps({'choices': [{'delta': {'content': m}}]})}\n\n".encode())
                self.wfile.write(b"data: [DONE]\n\n")
            else:
                self.wfile.write(texte.encode())

    serveur = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Faux)
    threading.Thread(target=serveur.serve_forever, daemon=True).start()
    monkeypatch.setattr(llm, "GEMINI_URL", f"http://127.0.0.1:{serveur.server_port}/")
    monkeypatch.setattr(llm, "_pause", 0.0)
    monkeypatch.setattr(llm, "ATTENTE", 0)
    monkeypatch.setattr(llm, "alerte", "")
    llm._ecartes.clear()
    return demandes


def test_cle_gemini_et_limite_gratuite(monkeypatch, vrais_articles):
    client, etat = vrais_articles, {"statut": 400, "texte": '{"message": "Please pass a valid API key"}'}
    demandes = _faux_gemini(monkeypatch, lambda m, p: (etat["statut"], etat["texte"]))
    try:
        r = client.post("/api/ia", json={"cle": "mauvaise"})
        assert r.status_code == 400 and "pas acceptée" in r.json()["detail"] and not llm.cle()
        etat.update(statut=200, texte="Les puces manquent. [1]")
        r = client.post("/api/ia", json={"cle": "secret-123"})
        assert r.json()["nom"] == "gemini-3.8-flash" and "secret" not in r.text and demandes[-1][1] == "Bearer secret-123"
        assert list(rag.repondre("Que disent les amateurs de football ?"))[-1]["mode"] == "gemini-3.8-flash"
        # Limite atteinte sur les deux modèles : la réponse arrive quand même, sans LLM, et on le dit
        etat.update(statut=429, texte='{"message": "Quota exceeded per day"}')
        assert list(rag.repondre("Que disent les amateurs de football ?"))[-1]["mode"] == "extraits, sans LLM"
        assert "limite gratuite" in client.get("/api/ia").json()["alerte"] and not llm.is_available()
    finally:
        client.delete("/api/ia")
    assert not llm.cle()


def test_phrases_pratiques_et_dates_ecartees():
    a = {"title": "La meilleure pizza est à Londres", "summary": "", "content":
         "La meilleure pizza est à Londres Le classement a livré son verdict hier soir depuis Naples devant les chefs.\n"
         "Voir cette publication sur Instagram - 61, rue des Martyrs - Horaires - lundi 12h - 14h30, 19h - 22h30.\n"
         "De l'arrivée du gouvernement aux inondations, en passant par les tensions et les performanc ..."}
    assert phrases_utiles(a) == ["Le classement a livré son verdict hier soir depuis Naples devant les chefs."]
    sources = [{"source": s, "summary": t, "content": "", "title": ""} for s, t in [
        ("A", "La finale aura lieu le 3 décembre à Rabat."), ("B", "La banque a annoncé le 28 décembre un prix."),
        ("C", "Le séisme a fait 12 morts dans la région."), ("D", "Le séisme a fait 15 morts dans la région.")]]
    assert [(o["a"]["source"], o["b"]["source"]) for o in chiffres_opposes(sources)] == [("C", "D")]


@pytest.fixture
def vrais_articles(monkeypatch):
    """Deux sujets collectés, « Pizza » puis « Football », dans une mémoire à part."""
    monkeypatch.setattr(config, "DB_FILE", os.path.join(tempfile.mkdtemp(), "vrai.db"))
    pipeline.oublier_le_calcul()
    base = {"content": "", "published": "2026-12-28", "day": "2026-12-28", "category": "Sport", "sentiment": "neutre", "sentiment_score": 0.0}
    memoire.ajouter([{**base, "id": i, "topic": t, "title": f"{t} : nouvelle numéro {i} de la semaine", "source": f"Journal {i}",
                      "link": f"https://journal.fr/{t}/{i}", "summary": f"Les amateurs de {t} suivent la nouvelle numéro {i} avec une grande attention."}
                     for t in ("Pizza", "Football") for i in range(12)])
    monkeypatch.setattr(pipeline, "collecter", lambda *a, **k: iter(()))
    monkeypatch.setattr(pipeline, "enrichir", lambda *a: 0)
    yield TestClient(serveur.app)
    pipeline.oublier_le_calcul()


def _evenements(r):
    return [json.loads(x[6:]) for x in r.text.split("\n") if x.startswith("data: ")]


def test_journal_et_dossier_sur_un_seul_sujet_puis_historique(vrais_articles):
    client = vrais_articles
    journal = _evenements(client.get("/api/redaction", params={"sujet": "Football"}))[-1]
    assert journal["type"] == "journal" and journal["articles"] and journal["sujet"] == "Football"
    assert all("Football" in s["title"] for a in journal["articles"] for s in a["sources"])
    dossier = _evenements(client.get("/api/dossier", params={"sujet": "Pizza"}))[-1]["dossier"]
    assert all("Pizza" in s["title"] for a in dossier["articles"] for s in a["sources"])
    for doc in (journal, dossier):
        assert client.post("/api/pdf", json=doc).content[:5] == b"%PDF-"

    lignes = {x["nom"]: x for x in client.get("/api/historique").json()}
    assert [len(lignes[n]["documents"]) for n in ("Football", "Pizza")] == [1, 1] and lignes["Pizza"]["articles"] == 12
    numero = lignes["Football"]["documents"][0]["id"]
    assert client.get(f"/api/document/{numero}").json()["contenu"]["sujet"] == "Football"
    client.delete(f"/api/document/{numero}")
    assert client.get(f"/api/document/{numero}").status_code == 404
    client.delete("/api/sujet/pizza")
    assert {a["topic"] for a in client.get("/api/etat").json()["articles"]} == {"Football"}


def test_collecte_malgre_des_sites_muets(monkeypatch):
    """Des sites acceptent la connexion mais ne répondent jamais : la collecte garde les titres et finit vite."""
    muet = socket.create_server(("127.0.0.1", 0), backlog=50)
    port = muet.getsockname()[1]
    arts = [{"title": f"Volcan {i} en éruption", "summary": "", "content": "", "source": f"S{i}", "link": f"http://127.0.0.1:{port}/{i}",
             "published": "2026-12-28", "day": "2026-12-28"} for i in range(12)]
    monkeypatch.setattr(collector, "fetch_feed", lambda u, *a, **k: [dict(a) for a in arts])
    debut = time.monotonic()
    trouves = collector.collect("volcan", log=lambda t: None)
    muet.close()
    assert len(trouves) == 12 and time.monotonic() - debut < 25


def test_collectes_comparaison_et_modification(monkeypatch, vrais_articles):
    client = vrais_articles
    # Une collecte se crée tout de suite, sans doublon de nom, et garde ce qu'on y range
    c = client.post("/api/collectes", json={"nom": "Réseaux sociaux"}).json()["id"]
    assert client.post("/api/collectes", json={"nom": " reseaux  sociaux "}).json()["id"] == c
    assert client.post("/api/collectes", json={"nom": "  "}).status_code == 400
    duo = _evenements(client.get("/api/dossier", params={"sujet": "Pizza", "contre": "Football"}))[-1]["dossier"]
    assert [a["titre"] for a in duo["articles"]] == ["Pizza", "Football"] and [x["articles"] for x in duo["chiffres"]] == [12, 12]
    corps = {"type": "dossier", "titre": duo["titre"], "contenu": duo}
    assert client.post(f"/api/collectes/{c}", json=corps).json()["nouveau"]
    assert not client.post(f"/api/collectes/{c}", json=corps).json()["nouveau"]
    range_ = client.get("/api/collectes").json()[0]["articles"][0]["id"]
    assert client.get(f"/api/collectes/article/{range_}").json()["contenu"] == duo
    assert client.post("/api/pdf", json=duo).content[:5] == b"%PDF-"
    client.delete(f"/api/collectes/{c}")
    assert client.get("/api/collectes").json() == [] and client.get(f"/api/collectes/article/{range_}").status_code == 404

    # Sans IA, modifier est refusé avec une explication
    assert "Branche une IA" in _evenements(client.post("/api/modifier", json={"doc": duo, "consigne": "plus court"}))[-1]["texte"]
    monkeypatch.setattr(llm, "ATTENTE", 0)
    reponses = {"radio": "[]", "JSON": "{}", "Traduis": "جديد كرة القدم هذا الأسبوع", "arabe": "يتابع عشاق كرة القدم الخبر باهتمام كبير. [1]"}
    _faux_gemini(monkeypatch, lambda m, p: (200, next((r for k, r in reponses.items() if k in p), "Les amateurs suivent la nouvelle. [1]")))
    try:
        client.post("/api/ia", json={"cle": "k"})
        ar = _evenements(client.get("/api/dossier", params={"sujet": "Football", "style": "courte", "langue": "ar"}))[-1]["dossier"]
        assert ar["langue"] == "ar" and "كرة" in ar["articles"][0]["texte"] and "كرة" in ar["articles"][0]["titre"]
        assert client.post("/api/pdf", json=ar).content[:5] == b"%PDF-"
        fr = _evenements(client.post("/api/modifier", json={"doc": ar, "consigne": "remets-le en français"}))[-1]["dossier"]
        assert fr["langue"] == "fr" and fr["articles"][0]["texte"].startswith("Les amateurs")
        post = _evenements(client.get("/api/dossier", params={"sujet": "Football", "style": "instagram"}))[-1]["dossier"]
        assert len(post["articles"]) == 1 and "#Football" in post["articles"][0]["texte"]
    finally:
        client.delete("/api/ia")


def test_une_ia_qui_ne_prouve_rien_ne_bloque_pas_le_journal(monkeypatch, vrais_articles):
    client = vrais_articles
    for reponse in ("Les martiens ont gagné 987 matchs contre Atlantis. [1]", "[1]", "..."):
        _faux_gemini(monkeypatch, lambda m, p: (200, "{}" if "JSON" in p else reponse))
        monkeypatch.setattr(llm, "lent", lambda: True)
        try:
            client.post("/api/ia", json={"cle": "k"})
            fin = _evenements(client.get("/api/redaction", params={"sujet": "Football"}))[-1]
            assert fin["type"] == "journal" and fin["articles"] and all(a["mode"] is None for a in fin["articles"])
            fin = _evenements(client.get("/api/dossier", params={"sujet": "Football"}))[-1]
            assert fin["dossier"]["articles"]
        finally:
            client.delete("/api/ia")


def test_mise_en_forme_des_petits_modeles():
    assert ecriture.propre("[1] Le volcan fume. [2] La lave coule.") == "Le volcan fume. [1] La lave coule. [2]"
    assert ecriture.propre("**Gras** ici. [1, 2]") == "Gras ici. [1] [2]"
    assert ecriture.bonne_langue("The volcano is in the news", "en") and not ecriture.bonne_langue("Le volcan est dans la presse", "en")
    source = {"id": 1, "title": "Le volcan projette de la lave à 200 mètres", "summary": "Le volcan projette de la lave à 200 mètres.", "content": "", "source": "A"}
    phrases = list(agents.verifier("Le volcan projette de la lave à 200 mètres. [1] Le volcan projette de la lave à 900 mètres. [1] "
                                   "Le volcan projette de la lave comme la tour Eiffel. [1]", [source], False, redige=True))[-1]["phrases"]
    assert [p["ok"] for p in phrases] == [True, False, False]


def test_recherche_pendant_le_calcul_de_la_galaxie(monkeypatch):
    """La page charge pendant qu'une recherche ajoute des articles : la galaxie doit les contenir, sinon les réponses échouent."""
    monkeypatch.setattr(config, "DB_FILE", os.path.join(tempfile.mkdtemp(), "course.db"))
    pipeline.oublier_le_calcul()

    def lot(sujet):
        return [{"title": f"{sujet} : nouvelle {i}", "summary": f"Les amateurs de {sujet} suivent la nouvelle {i}.", "content": "", "source": f"J{i}",
                 "link": f"https://journal.fr/{sujet}/{i}", "published": "2026-12-28", "day": "2026-12-28", "topic": sujet} for i in range(4)]

    monkeypatch.setattr(collector, "collect", lambda sujet, **k: lot(sujet))
    monkeypatch.setattr(llm, "is_available", lambda: False)
    list(pipeline.collecter("Pizza", rapide=True))
    positions, recherches = pipeline.carte.positions, ["Tennis"]

    def positions_lentes(v):
        if recherches:
            list(pipeline.collecter(recherches.pop(), rapide=True))
        return positions(v)

    monkeypatch.setattr(pipeline.carte, "positions", positions_lentes)
    try:
        pipeline.etat()
        carte = {a["id"] for a in pipeline.etat()["articles"]}
        sources = next(rag.repondre("Quelles nouvelles du Tennis ?"))["sources"]
        assert sources and {s["id"] for s in sources} <= carte and len(carte) == 8
    finally:
        pipeline.oublier_le_calcul()


def test_pannes_de_gemini(monkeypatch, vrais_articles):
    """Chaque panne a son message, une coupure est réessayée, un modèle trop lent laisse la place au suivant."""
    from urllib3.exceptions import NameResolutionError
    client, plan, appels = vrais_articles, [], []
    bon = [b'data: {"choices": [{"delta": {"content": "Les amateurs\xe2\x80\xa8suivent. [1]"}}]}', b"data: [DONE]"]

    class Reponse:
        def __init__(self, statut, lignes=(), texte=""):
            self.status_code, self.lignes, self.text = statut, lignes, texte

        def __enter__(self):
            return self

        def __exit__(self, *a):
            pass

        def iter_lines(self, **k):
            for x in self.lignes:
                if isinstance(x, Exception):
                    raise x
                yield x

    def post(url, json=None, **k):
        appels.append(json["model"])
        quoi = plan.pop(0) if plan else Reponse(200, bon)
        if isinstance(quoi, Exception):
            raise quoi
        return quoi

    exc = llm.requests.exceptions
    monkeypatch.setattr(llm.requests, "post", post)
    monkeypatch.setattr(llm, "ATTENTE", 0)
    monkeypatch.setattr(llm, "_pause", 0.0)
    monkeypatch.setattr(llm, "alerte", "")
    llm._ecartes.clear()
    rapide, leger = config.GEMINI_MODELS

    def essai(*pannes, fonction=llm.ask):
        plan[:], appels[:] = pannes, []
        llm._pause = 0.0
        llm._ecartes.clear()
        try:
            return "".join(fonction("Question"))
        except llm.LLMError as e:
            return e

    try:
        client.post("/api/ia", json={"cle": "k"})
        assert "suivent" in essai()  # un séparateur de ligne rare dans un article ne casse plus la lecture
        # Pannes passagères : la réponse arrive quand même et l'alerte s'efface
        llm.alerte = "ancienne alerte"
        assert "suivent" in essai(exc.ChunkedEncodingError("coupé")) and appels == [rapide, rapide] and llm.alerte == ""
        assert "suivent" in essai(Reponse(200, [b"data: {pas du json"])) and appels == [rapide, rapide]
        assert "suivent" in essai(exc.ReadTimeout("Read timed out.")) and appels == [rapide, leger]
        assert "suivent" in essai(Reponse(200, [exc.ConnectionError("Read timed out.")])) and appels == [rapide, leger]
        assert "suivent" in essai(Reponse(200, [b'data: {"error": {"code": 503, "message": "overloaded"}}'])) and appels == [rapide, leger]
        assert "suivent" in essai(Reponse(503), Reponse(503)) and appels == [rapide, leger, llm.SECOURS[0]]
        assert "suivent" in essai(Reponse(200, [bon[0], exc.ChunkedEncodingError("coupé")])) and len(appels) == 2
        # Déjà affiché à l'écran : on ne recommence pas
        assert isinstance(essai(Reponse(200, [bon[0], exc.ChunkedEncodingError("coupé")]), fonction=llm.stream), llm.Coupure) and len(appels) == 1
        # Pannes qui durent : un message pour chacune
        sans_reseau = exc.ConnectionError(NameResolutionError("google", None, OSError("getaddrinfo failed")))
        for panne, message in ((sans_reseau, "connexion Internet"), (exc.SSLError("certificate"), "antivirus"),
                               (exc.ReadTimeout("Read timed out."), "trop de temps"), (exc.ChunkedEncodingError("x"), "coupée"),
                               (Reponse(200, [b"data: {"]), "illisible"), (Reponse(503), "surchargé"), (Reponse(200), "vide")):
            assert message in str(essai(*[panne] * 8)) and message in llm.alerte
            assert message in client.get("/api/ia").json()["alerte"]
        essai()
        assert client.get("/api/ia").json()["alerte"] == ""
        # Un modèle muet est essayé en dernier pendant une demi-heure, et le site affiche le nom de celui qui écrit
        essai(exc.ReadTimeout("Read timed out."))
        appels.clear()
        assert "suivent" in llm.ask("Encore") and appels == [leger] and llm.nom() == leger
        llm._ecartes[rapide] = 0
        assert llm.nom() == rapide
        # Petites tâches : modèle rapide d'abord, et leur échec n'arrête ni l'écriture ni n'affiche d'alerte
        plan[:], appels[:], llm.alerte = [Reponse(503)] * 4, [], ""
        with pytest.raises(llm.LLMError):
            llm.ask_json("Classe")
        assert "lite" in appels[0] and "lite" in appels[1] and len(appels) == 4 and llm.is_available() and llm.alerte == ""
        # Si l'IA écrit mais ne peut pas vérifier, une invention est quand même refusée
        source = {"id": 1, "title": "Le volcan projette de la lave à 200 mètres", "summary": "Le volcan projette de la lave à 200 mètres.", "content": "", "source": "A"}
        monkeypatch.setattr(llm, "ask_json", lambda *a, **k: (_ for _ in ()).throw(llm.LLMError("lent")))
        phrases = list(agents.verifier("Le volcan projette de la lave à 200 mètres. [1] Le volcan projette de la lave à 900 mètres. [1]", [source], True, redige=True))[-1]["phrases"]
        assert [p["ok"] for p in phrases] == [True, False]
    finally:
        client.delete("/api/ia")
