"""Tests rapides, sans Internet ni LLM.  Lancement : python -m pytest tests -q"""
import os
os.environ["LLM_PROVIDER"] = "none"

from src import collector, pipeline, rag, evaluation  # noqa: E402

RSS = """<?xml version="1.0"?><rss version="2.0"><channel><title>Flux test</title>
<item><title>Titre A - Le Journal</title><description>&lt;b&gt;Résumé&lt;/b&gt; A</description>
<link>https://x/a</link><source url="https://x">Le Journal</source></item>
</channel></rss>"""


def test_rss_parsing(tmp_path):
    f = tmp_path / "feed.xml"
    f.write_text(RSS, encoding="utf-8")
    arts = collector.fetch_feed(str(f))
    assert arts[0]["title"] == "Titre A"
    assert arts[0]["source"] == "Le Journal"
    assert arts[0]["summary"] == "Résumé A"


def test_pipeline_offline():
    result = pipeline.run("intelligence artificielle", offline=True, log=lambda *_: None)
    assert result["events"] and os.path.exists(result["report_path"])
    assert any(e["divergences"] for e in result["events"])
    assert all("sentiment" in a for a in result["articles"])


def test_rag_finds_relevant_article():
    arts = collector.load_sample()
    docs = rag.hybrid_search("levée de fonds start-up", arts, k=3)
    assert any("fonds" in d["title"] or "lève" in d["title"] for d in docs)


def test_faithfulness():
    src = ["La start-up a levé 500 millions d'euros pour un modèle de langage."]
    assert evaluation.lexical_faithfulness("La start-up a levé 500 millions d'euros.", src) == 1.0
    assert evaluation.lexical_faithfulness("Le président visite la Lune demain matin.", src) == 0.0
