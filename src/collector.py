"""Collecte des actualités (flux RSS) et du texte complet des articles."""
import html
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor, TimeoutError, as_completed
from datetime import date, datetime
from urllib.parse import parse_qs, quote, urlparse

import feedparser
import requests
import trafilatura

import config
from src.nettoyage import nettoyer

ENTETES = {"User-Agent": "Mozilla/5.0 (projet etudiant; lecture de flux RSS)"}

# Pages de résultats et banques d'images que Bing glisse parmi les articles
PAS_UN_ARTICLE = re.compile(r"afficher les résultats photos|toutes les actualités et articles récents autour|banque d.images"
                            r"|toute l.actu en direct|actualités? en direct \||stock (?:illustrations|photos)|libres? de droits?", re.I)


def clean_html(texte: str) -> str:
    texte = re.sub(r"<[^>]+>", " ", texte or "")
    return re.sub(r"\s+", " ", html.unescape(texte)).strip()


def _bing(sujet: str) -> str:
    return f"https://www.bing.com/news/search?q={quote(sujet)}&format=rss&setlang=fr&cc=FR"


def _google(sujet: str) -> str:
    # when:30d : seulement les 30 derniers jours
    return f"https://news.google.com/rss/search?q={quote(sujet + ' when:30d')}&hl=fr&gl=FR&ceid=FR:fr"


def _lien_direct(lien: str) -> str:
    """Bing enveloppe le lien du journal dans un paramètre `url` : on le récupère."""
    return parse_qs(urlparse(lien).query).get("url", [lien])[0]


def fetch_feed(url: str, limit: int = 30) -> list[dict]:
    if url.startswith("http"):
        page = _telecharger(url, 12, html_seulement=False)
        if not page:
            raise requests.Timeout("flux trop lent")
        feed = feedparser.parse(page)
    else:
        feed = feedparser.parse(url)
    resultat = []
    for e in feed.entries[:limit]:
        source = e.get("source", {}).get("title") or e.get("news_source") or feed.feed.get("title", "Inconnu")
        titre = clean_html(e.get("title", ""))
        if titre.endswith(f" - {source}"):  # Google News ajoute le nom du journal au titre
            titre = titre[: -len(source) - 3]
        t = e.get("published_parsed")
        jour = date(*t[:3]).isoformat() if t else date.today().isoformat()
        resume = clean_html(e.get("summary", ""))
        # Le « résumé » de Google News répète seulement le titre : on ne le garde pas
        if resume.lower().startswith(titre.lower()):
            resume = ""
        resultat.append({"title": titre, "summary": resume, "content": "", "source": clean_html(source),
                         "link": _lien_direct(e.get("link", "")), "published": e.get("published", ""),
                         "day": jour})
    return resultat


def wikipedia(sujet: str) -> list[dict]:
    """Secours quand la presse parle peu d'un sujet : les introductions des pages Wikipédia les plus proches."""
    try:
        r = requests.get("https://fr.wikipedia.org/w/api.php", headers=ENTETES, timeout=8, params={
            "action": "query", "generator": "search", "gsrsearch": sujet, "gsrlimit": 3, "prop": "extracts|info",
            "exintro": 1, "explaintext": 1, "exlimit": 3, "inprop": "url", "format": "json"})
        r.raise_for_status()
        pages = sorted(r.json().get("query", {}).get("pages", {}).values(), key=lambda p: p.get("index", 0))
    except (requests.RequestException, ValueError):
        return []
    return [{"title": p["title"], "summary": " ".join(re.split(r"(?<=[.!?])\s+", p["extract"].strip())[:2])[:400],
             "content": p["extract"].strip()[:12000], "source": "Wikipédia", "link": p["fullurl"],
             "published": p.get("touched", ""), "day": p.get("touched", "")[:10] or date.today().isoformat()}
            for p in pages if p.get("extract", "").strip()]


def texte_complet(article: dict) -> str:
    """Télécharge la page de l'article et garde seulement son texte (sans menus ni publicités)."""
    if "news.google.com" in article["link"]:
        return ""  # Google cache le vrai lien : on garde seulement le titre
    try:
        page = _telecharger(article["link"])
        return nettoyer(trafilatura.extract(page, include_comments=False) or "")[:12000] if page else ""
    except Exception:
        return ""


def _telecharger(lien: str, duree: float = 8, taille: int = 3_000_000, html_seulement: bool = True) -> bytes:
    """Une page web, avec une limite de temps et de taille : une vidéo ou un site lent ne bloque pas la collecte."""
    fin, morceaux, total = time.monotonic() + duree, [], 0
    with requests.get(lien, headers=ENTETES, timeout=5, stream=True) as r:
        r.raise_for_status()
        if html_seulement and "html" not in r.headers.get("Content-Type", "html"):
            return b""
        for m in r.iter_content(65536):
            morceaux.append(m)
            total += len(m)
            if time.monotonic() > fin or total > taille:
                return b""
    return b"".join(morceaux)


def _lire_textes(articles: list[dict], budget: float, log):
    """Lit les pages en parallèle. Après `budget` secondes, on continue avec ce qui est arrivé."""
    pool = ThreadPoolExecutor(8)
    taches = {pool.submit(texte_complet, a): a for a in articles if not a["content"]}
    faits = 0
    try:
        for t in as_completed(taches, timeout=budget):
            taches[t]["content"] = t.result()
            faits += 1
            if faits % 5 == 0:
                log(f"{faits} pages lues sur {len(taches)}")
    except TimeoutError:
        log("Certains sites sont trop lents : je continue sans leur texte complet")
    pool.shutdown(wait=False, cancel_futures=True)


def collect(sujet: str, limit: int = config.MAX_ARTICLES, log=print, rapide: bool = False,
            connus: set = frozenset()) -> list[dict]:
    """Articles du sujet, sans doublons, avec leur texte complet quand il est accessible.

    connus : liens déjà en mémoire. On garde d'abord les articles nouveaux, s'il y en a."""
    mots = [m.lower() for m in sujet.split() if len(m) > 2]
    trouves, en_panne = [], 0
    flux = [(_bing(sujet), False), (_google(sujet), False)]
    if not rapide:
        flux += [(u, True) for u in config.FLUX]

    def lire(url):
        try:
            return fetch_feed(url, limit)
        except Exception:
            return None

    with ThreadPoolExecutor(8) as pool:
        lots = list(pool.map(lire, [u for u, _ in flux]))
    for (url, filtrer), lot in zip(flux, lots):
        if lot is None:
            en_panne += 1
            log(f"Flux inaccessible : {urlparse(url).netloc}")
            continue
        if filtrer:
            lot = [a for a in lot if any(re.search(rf"\b{re.escape(m)}", f"{a['title']} {a['summary']}".lower()) for m in mots)]
        trouves += lot
    if len(trouves) < 4 and en_panne < len(flux):  # sujet rare : on accepte aussi les articles plus anciens
        trouves += lire(_google(sujet).replace(quote(" when:30d"), "")) or []
    if len(trouves) < 4:
        encyclopedie = wikipedia(sujet)
        if encyclopedie:
            log("Peu d'articles de presse : je complète avec Wikipédia")
        trouves += encyclopedie
    if en_panne == len(flux) and not trouves:
        raise RuntimeError("Aucun flux n'est accessible. Vérifie ta connexion Internet.")
    vus, uniques = set(), []
    for a in trouves:
        cle = re.sub(r"\W+", "", a["title"].lower())
        if PAS_UN_ARTICLE.search(f"{a['title']} {a['summary']}"):
            continue
        if cle and a["link"] and cle not in vus:
            vus.add(cle)
            uniques.append({**a, "topic": sujet})
    uniques = ([a for a in uniques if a["link"] not in connus] or uniques)[:limit]
    log(f"{len(uniques)} articles trouvés, lecture de leurs pages")
    _lire_textes(uniques, 9 if rapide else 20, log)
    for a in uniques:
        if not a["summary"]:
            a["summary"] = " ".join(re.split(r"(?<=[.!?])\s+", a["content"])[:2])[:400]
    return uniques


def load_sample() -> list[dict]:
    """Articles d'exemple (fictifs) pour la démonstration sans Internet."""
    with open(config.SAMPLE_FILE, encoding="utf-8") as f:
        return [{**a, "day": a["published"], "topic": "démonstration"} for a in json.load(f)]


def jour_lisible(iso: str) -> str:
    return datetime.fromisoformat(iso).strftime("%d/%m/%Y")
