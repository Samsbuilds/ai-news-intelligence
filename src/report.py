"""Étape 6 : génération du rapport quotidien en Markdown."""
import os
from collections import Counter
from datetime import date

import config


def build_report(result: dict) -> str:
    topic, articles, events = result["topic"], result["articles"], result["events"]
    lines = [f"# Rapport quotidien : {topic}",
             f"*{date.today().strftime('%d/%m/%Y')} · {len(articles)} articles · "
             f"{len({a['source'] for a in articles})} sources · {len(events)} événements*", ""]

    lines += ["## Répartition par catégorie", ""]
    for cat, n in Counter(a["category"] for a in articles).most_common():
        lines.append(f"- **{cat}** : {n} article(s)")
    lines.append("")

    lines += ["## Événements du jour", ""]
    for i, ev in enumerate(events, 1):
        scores = ", ".join(f"{k} = {v}" for k, v in ev["evaluation"].items())
        lines += [f"### {i}. {ev['title']}",
                  f"*{len(ev['articles'])} article(s) · catégorie : {ev['category']} · fidélité : {scores}*", "",
                  ev["summary"], ""]
        if ev["divergences"]:
            lines.append("**Divergences entre sources :**")
            lines += [f"- {d}" for d in ev["divergences"]]
            lines.append("")
        lines.append("**Sources :**")
        lines += [f"{j}. [{a['title']}]({a['link']}) ({a['source']}, ton {a['sentiment']})"
                  for j, a in enumerate(ev["articles"], 1)]
        lines.append("")

    lines += ["## Ton par source", "", "| Source | Articles | Score moyen | Ton |", "|---|---|---|---|"]
    lines += [f"| {r['source']} | {r['articles']} | {r['score_moyen']} | {r['ton']} |"
              for r in result["sentiment_by_source"]]
    lines += ["", "## Évaluation globale", "",
              f"- Fidélité moyenne des résumés : {result['avg_faithfulness']}",
              f"- Mode LLM : {result['llm']}"]
    return "\n".join(lines)


def save_report(markdown: str, topic: str) -> str:
    os.makedirs(config.REPORTS_DIR, exist_ok=True)
    name = f"rapport_{date.today().isoformat()}_{topic.replace(' ', '_')[:30]}.md"
    path = os.path.join(config.REPORTS_DIR, name)
    with open(path, "w", encoding="utf-8") as f:
        f.write(markdown)
    return path
