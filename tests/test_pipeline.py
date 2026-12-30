"""Tests rapides, sans Internet ni LLM.  Lancement : python -m pytest tests -q"""
import os
import tempfile

os.environ.update(LLM_PROVIDER="none", EMBEDDING_MODEL="hachage",
                  DB_FILE=os.path.join(tempfile.mkdtemp(), "test.db"))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from src import agents, classifier, collector, evaluation, memoire, pipeline, rag  # noqa: E402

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
    pipeline._cache = None
    assert not [a for a in pipeline.etat()["articles"] if "example.com" in a["link"]]
