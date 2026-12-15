"""Étape 1 : collecte des actualités via des flux RSS."""
import html
import json
import re
from urllib.parse import quote

import feedparser
import config


def clean_html(text: str) -> str:
    text = re.sub(r"<[^>]+>", " ", text or "")
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def google_news_feed(topic: str, lang: str = "fr") -> str:
    """URL du flux RSS Google News pour un sujet (regroupe beaucoup de journaux)."""
    country = "FR" if lang == "fr" else "US"
    return (f"https://news.google.com/rss/search?q={quote(topic)}"
            f"&hl={lang}&gl={country}&ceid={country}:{lang}")


def fetch_feed(url: str, limit: int = 30) -> list[dict]:
    feed = feedparser.parse(url)
    articles = []
    for entry in feed.entries[:limit]:
        source = entry.get("source", {}).get("title") or feed.feed.get("title", "Inconnu")
        title = clean_html(entry.get("title", ""))
        # Google News ajoute " - Nom du journal" à la fin du titre
        if source and title.endswith(f" - {source}"):
            title = title[: -len(source) - 3]
        articles.append({
            "title": title,
            "summary": clean_html(entry.get("summary", "")),
            "source": source,
            "link": entry.get("link", ""),
            "published": entry.get("published", ""),
        })
    return articles


def collect(topic: str, extra_feeds: list[str] | None = None, lang: str = "fr",
            limit: int = config.MAX_ARTICLES) -> list[dict]:
    """Récupère les articles du sujet (Google News + flux optionnels), sans doublons."""
    articles = fetch_feed(google_news_feed(topic, lang), limit)
    for url in extra_feeds or []:
        # Pour un flux général (Le Monde, BBC...), on garde seulement les articles du sujet
        words = [w.lower() for w in topic.split() if len(w) > 2]
        for a in fetch_feed(url, limit):
            text = (a["title"] + " " + a["summary"]).lower()
            if any(w in text for w in words):
                articles.append(a)

    seen, unique = set(), []
    for a in articles:
        key = a["title"].lower()
        if a["title"] and key not in seen:
            seen.add(key)
            unique.append(a)
    for i, a in enumerate(unique[:limit]):
        a["id"] = i
    return unique[:limit]


def load_sample() -> list[dict]:
    """Articles d'exemple (fictifs) pour tester le projet sans Internet."""
    with open(config.SAMPLE_FILE, encoding="utf-8") as f:
        articles = json.load(f)
    for i, a in enumerate(articles):
        a["id"] = i
    return articles
