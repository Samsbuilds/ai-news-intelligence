"""Tests rapides, sans Internet ni LLM.  Lancement : python -m pytest tests -q"""
import os
import tempfile

os.environ.update(LLM_PROVIDER="none", EMBEDDING_MODEL="hachage",
                  DB_FILE=os.path.join(tempfile.mkdtemp(), "test.db"))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from src import classifier, collector, evaluation, memoire, pipeline, rag  # noqa: E402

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
    assert len(memoire.articles()) == n == 48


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


def test_serveur():
    from serveur import app
    c = TestClient(app)
    assert len(c.get("/api/etat").json()["articles"]) == 48
    assert '"type": "sources"' in c.get("/api/question", params={"q": "puces"}).text
    assert "AI News Intelligence" in c.get("/").text
