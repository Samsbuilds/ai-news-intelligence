"""Orchestration : enchaîne toutes les étapes du projet."""
from collections import Counter

import config
from src import llm, collector, classifier, clustering, summarizer, sentiment, evaluation, report


def run(topic: str, offline: bool = False, max_clusters: int = 8, log=print) -> dict:
    use_llm = llm.is_available()
    log(f"LLM : {config.LLM_PROVIDER if use_llm else 'aucun (mode sans LLM)'}")

    log("1/6 Collecte des articles...")
    articles = collector.load_sample() if offline else collector.collect(topic)
    if not articles:
        raise RuntimeError("Aucun article trouvé (vérifie ta connexion ou le sujet).")
    log(f"    {len(articles)} articles")

    log("2/6 Classification...")
    classifier.classify(articles, use_llm)

    log("3/6 Analyse du sentiment...")
    sentiment.analyze(articles, use_llm)

    log("4/6 Regroupement des articles similaires...")
    clusters = clustering.cluster_articles(articles)
    log(f"    {len(clusters)} groupes")

    log("5/6 Résumés, divergences et évaluation...")
    events = []
    for cluster in clusters[:max_clusters]:
        s = summarizer.summarize_cluster(cluster, use_llm)
        events.append({
            "title": s.get("title", cluster[0]["title"]),
            "summary": s.get("summary", ""),
            "category": Counter(a["category"] for a in cluster).most_common(1)[0][0],
            "articles": cluster,
            "divergences": summarizer.find_divergences(cluster, use_llm),
            "evaluation": evaluation.evaluate_summary(s.get("summary", ""), cluster, use_llm),
        })

    faith = [e["evaluation"].get("faithfulness_llm", e["evaluation"]["faithfulness_lexical"]) for e in events]
    result = {
        "topic": topic, "articles": articles, "events": events,
        "sentiment_by_source": sentiment.by_source(articles),
        "avg_faithfulness": round(sum(faith) / len(faith), 2) if faith else 0,
        "llm": config.LLM_PROVIDER if use_llm else "aucun",
    }

    log("6/6 Rapport quotidien...")
    result["report"] = report.build_report(result)
    result["report_path"] = report.save_report(result["report"], topic)
    log(f"    Rapport : {result['report_path']}")
    return result
