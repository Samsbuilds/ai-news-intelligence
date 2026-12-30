"""Petite couche d'abstraction pour appeler un LLM (Gemini, Ollama, OpenAI ou Claude), en streaming.

Une clé Gemini se colle dans le site : elle est gardée dans data/ia.json, sur cet ordinateur, jamais dans Git.
Si Gemini atteint sa limite gratuite, on passe au LLM local (Ollama) s'il est là, sinon aux extraits sans LLM.
"""
import json
import os
import re
import time

import requests

import config

SYSTEME = "Tu es un assistant d'analyse de presse. Réponds en français."
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"

# Le modèle le plus fort est parfois saturé avec l'offre gratuite : il se tait plus d'une minute. On change vite de modèle.
SECOURS = ["gemini-3.6-flash", "gemini-3.1-flash-lite"]  # essayés après ceux de config.py
DELAI, PATIENCE = 15, 45               # secondes : silence maximum d'un modèle, puis durée totale des essais
DELAI_LEGER, PATIENCE_LEGERE = 10, 20  # petites tâches (thème, ton, vérification) : les règles sans IA prennent le relais
_ecartes = {}     # modèle lent, saturé ou à sa limite : heure à laquelle on le réessaie en premier
ATTENTE = 20      # secondes, quand la limite gratuite par minute est atteinte
_pause = 0.0      # Gemini est laissé de côté jusqu'à cette heure
_vu = (0.0, "", [])   # derniers modèles Ollama trouvés
alerte = ""       # dernier problème, en une phrase pour l'utilisateur


class LLMError(Exception):
    pass


class Coupure(LLMError):
    """La réponse s'est arrêtée après avoir commencé."""


class Refus(Exception):
    """Un appel à Gemini qui n'a pas abouti : code HTTP ou nature de la panne."""
    def __init__(self, statut, detail, genre=""):
        super().__init__(detail)
        self.statut, self.detail, self.genre = statut, detail, genre
        self.par_jour = bool(re.search(r"per.?day", detail, re.I))


# ---------- Clé Gemini ----------
def _fichier() -> str:
    return os.path.join(os.path.dirname(config.DB_FILE), "ia.json")


def cle() -> str:
    try:
        with open(_fichier(), encoding="utf-8") as f:
            return json.load(f).get("gemini", "") or config.GEMINI_API_KEY
    except (OSError, ValueError):
        return config.GEMINI_API_KEY


def brancher(nouvelle: str):
    """Essaie la clé avec une vraie question, et la garde seulement si elle marche."""
    global _pause, alerte
    _ecartes.clear()
    if not "".join(_gemini([{"role": "user", "content": "Réponds juste : ok"}], 0, nouvelle)).strip():
        raise LLMError("Gemini a répondu vide.")
    _pause, alerte = 0.0, ""
    with open(os.open(_fichier(), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
        json.dump({"gemini": nouvelle}, f)


def debrancher():
    if os.path.exists(_fichier()):
        os.remove(_fichier())


# ---------- Quel LLM est prêt ? ----------
def modele_local() -> str | None:
    """Le modèle Ollama choisi dans la configuration, ou à défaut le premier installé."""
    global _vu
    if time.monotonic() - _vu[0] > 5 or _vu[1] != config.OLLAMA_URL:
        try:
            r = requests.get(f"{config.OLLAMA_URL}/api/tags", timeout=1.5)
            noms = [m["name"] for m in r.json().get("models", []) if "embed" not in m["name"]]
        except (requests.RequestException, ValueError):
            noms = []
        _vu = (time.monotonic(), config.OLLAMA_URL, noms)
    return next((n for n in _vu[2] if n.split(":latest")[0] == config.OLLAMA_MODEL), None) or next(iter(_vu[2]), None)


def fournisseurs() -> list[str]:
    """Les LLM utilisables maintenant, dans l'ordre de préférence."""
    prets = ["gemini"] if cle() and time.time() >= _pause else []
    p = config.LLM_PROVIDER
    if (p == "ollama" and modele_local() or p == "openai" and config.OPENAI_API_KEY
            or p == "anthropic" and config.ANTHROPIC_API_KEY):
        prets.append(p)
    return prets


def is_available() -> bool:
    """Vrai si un LLM est configuré et joignable."""
    return bool(fournisseurs())


def lent() -> bool:
    """Un LLM local sur un ordinateur portable est lent : on lui demande seulement d'écrire."""
    return fournisseurs()[:1] == ["ollama"]


def nom() -> str:
    """Nom du modèle utilisé (affiché dans l'interface)."""
    p = next(iter(fournisseurs()), "")
    return {"gemini": modeles()[0], "ollama": (modele_local() or "").removesuffix(":latest"), "openai": config.OPENAI_MODEL,
            "anthropic": config.ANTHROPIC_MODEL}.get(p, "aucun")


# ---------- Appels ----------
def modeles(leger: bool = False) -> list[str]:
    """Les modèles Gemini dans l'ordre d'essai : ceux qui viennent d'échouer passent à la fin."""
    tous = list(dict.fromkeys([m.strip() for m in config.GEMINI_MODELS] + SECOURS))
    return sorted(tous, key=lambda m: (_ecartes.get(m, 0) > time.time(), leger and "lite" not in m))


def _lire(r):
    """Les morceaux de texte d'une réponse en streaming de Gemini."""
    # On lit des octets : en mode texte, requests couperait aussi les lignes sur des caractères rares présents dans certains articles
    for ligne in r.iter_lines():
        if not ligne.startswith(b"data:") or ligne[5:].strip() == b"[DONE]":
            continue
        d = json.loads(ligne[5:])
        d = d[0] if isinstance(d, list) and d else d
        if d.get("error"):  # Google peut annoncer une erreur au milieu d'une réponse acceptée
            raise Refus(d["error"].get("code") or 500, json.dumps(d["error"]))
        choix = d.get("choices") or [{}]
        if texte := (choix[0].get("delta") or {}).get("content"):
            yield texte


def _panne(e: Exception) -> tuple[str, str]:
    """La nature d'une panne, et la phrase à afficher."""
    detail, code = str(e), type(e).__name__
    if isinstance(e, requests.exceptions.SSLError):
        return "injoignable", f"La connexion sécurisée avec Google est bloquée, peut-être par un antivirus ou par le réseau. (code : {code})"
    if isinstance(e, (requests.ConnectTimeout, requests.exceptions.ProxyError)) or re.search(r"NewConnection|NameResolution|getaddrinfo", detail):
        return "injoignable", f"Gemini est injoignable. Vérifie ta connexion Internet. (code : {code})"
    if isinstance(e, requests.Timeout) or "timed out" in detail:
        return "lent", f"Gemini a mis trop de temps à répondre. Réessaie dans un instant. (code : {code})"
    if isinstance(e, requests.RequestException):
        return "coupure", f"La connexion avec Gemini a été coupée. Réessaie. (code : {code})"
    return "illisible", f"Gemini a envoyé une réponse illisible. Réessaie. (code : {code})"


def _gemini(messages, temperature, la_cle, leger=False):
    """API compatible OpenAI de Gemini.

    Coupure avant le premier mot : on réessaie une fois. Modèle trop lent, saturé ou à sa limite : on passe au suivant et on s'en souvient.
    leger : petite tâche, confiée au modèle le plus rapide. Son échec ne bloque pas les autres appels."""
    global _pause, alerte
    probleme, debut = Refus(0, ""), time.monotonic()
    delai, patience = (DELAI_LEGER, PATIENCE_LEGERE) if leger else (DELAI, PATIENCE)
    for tour in range(1 if leger else 2):
        if tour:  # tous les modèles ont échoué : on attend un peu, une seule fois, si cela peut servir
            minute = probleme.statut == 429 and not probleme.par_jour
            if not minute and probleme.statut not in (500, 503):
                break
            time.sleep(ATTENTE if minute else min(ATTENTE, 3))
        for modele in modeles(leger):
            if not tour and time.monotonic() - debut > patience:
                break
            for essai in range(2):
                commence = False
                try:
                    with requests.post(GEMINI_URL, timeout=(10, delai), stream=True, headers={"Authorization": f"Bearer {la_cle}"}, json={
                            "model": modele, "messages": messages, "temperature": temperature, "stream": True, "reasoning_effort": "low"}) as r:
                        if r.status_code != 200:
                            raise Refus(r.status_code, r.text)
                        for texte in _lire(r):
                            if not commence:
                                commence, alerte = True, ""
                                _ecartes.pop(modele, None)
                            yield texte
                    if commence:
                        return
                    probleme = Refus(0, "réponse vide")
                    break
                except Refus as e:
                    probleme = e
                    print(f"[llm] {modele} : erreur {e.statut} {e.detail[:300]}")
                    if e.statut in (404, 429, 500, 503):
                        _ecartes[modele] = time.time() + (3600 if e.statut == 404 or e.par_jour else 60 if e.statut == 429 else 180)
                    if commence:
                        alerte = "Gemini s'est arrêté au milieu de sa réponse. Réessaie."
                        raise Coupure(alerte) from e
                    if e.statut in (400, 401, 403) and re.search(r"api.?key|permission|credential", e.detail, re.I):
                        alerte = "La clé Gemini n'est pas acceptée par Google."
                        raise LLMError(alerte) from e
                    break
                except (requests.RequestException, ValueError, AttributeError, TypeError, KeyError) as e:
                    genre, phrase = _panne(e)
                    print(f"[llm] {modele} : {type(e).__name__} {str(e)[:300]}")
                    probleme = Refus(-1, phrase, genre)
                    if genre == "lent":
                        _ecartes[modele] = time.time() + 1800
                    if commence:
                        alerte = phrase
                        raise Coupure(phrase) from e
                    if genre == "lent":
                        break
                    if not essai:
                        time.sleep(min(ATTENTE, 1))
            if probleme.genre == "injoignable" or probleme.statut > 0 and probleme.statut not in (404, 429, 500, 503):
                break
    pause = 0
    if probleme.statut == 429:
        pause = 3600 if probleme.par_jour else 60
        phrase = f"La limite gratuite de Gemini est atteinte. Réessaie {'demain' if probleme.par_jour else 'dans une minute'}."
    elif probleme.genre:
        phrase = probleme.detail
        pause = 30 if probleme.genre in ("injoignable", "lent") else 0  # inutile de faire attendre chaque paragraphe
    elif probleme.statut:
        phrase = (f"Gemini est surchargé en ce moment. Réessaie dans quelques minutes. (erreur {probleme.statut})" if probleme.statut == 503
                  else f"Gemini ne répond pas pour le moment (erreur {probleme.statut}).")
    else:
        phrase = "Gemini a répondu vide. Réessaie."
    if not leger:
        alerte, _pause = phrase, max(_pause, time.time() + pause)
    raise LLMError(phrase)


def _appeler(provider, messages, temperature, leger=False):
    if provider == "gemini":
        yield from _gemini(messages, temperature, cle(), leger)
    elif provider == "ollama":
        with requests.post(f"{config.OLLAMA_URL}/api/chat", timeout=300, stream=True, json={
                "model": modele_local() or config.OLLAMA_MODEL, "messages": messages, "stream": True,
                # num_ctx : place pour plusieurs articles complets dans le prompt
                "options": {"temperature": temperature, "num_ctx": 8192}}) as r:
            r.raise_for_status()
            for ligne in r.iter_lines():
                if ligne:
                    yield json.loads(ligne).get("message", {}).get("content", "")
    elif provider == "openai":
        from openai import OpenAI
        reponse = OpenAI(api_key=config.OPENAI_API_KEY).chat.completions.create(
            model=config.OPENAI_MODEL, temperature=temperature, messages=messages, stream=True)
        for bout in reponse:
            if bout.choices and bout.choices[0].delta.content:
                yield bout.choices[0].delta.content
    elif provider == "anthropic":
        import anthropic
        # Les modèles Claude récents refusent le paramètre temperature : on ne l'envoie pas.
        with anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY).messages.stream(
                model=config.ANTHROPIC_MODEL, max_tokens=16000, system=messages[0]["content"],
                output_config={"effort": "low"}, messages=messages[1:]) as s:
            yield from s.text_stream


def stream(prompt: str, system: str = SYSTEME, temperature: float = 0.2, leger: bool = False):
    """Envoie un prompt et renvoie la réponse morceau par morceau. Si un LLM échoue avant d'écrire, on passe au suivant."""
    messages, erreur = [{"role": "system", "content": system}, {"role": "user", "content": prompt}], None
    for provider in fournisseurs():
        commence = False
        try:
            for bout in _appeler(provider, messages, temperature, leger):
                commence = commence or bool(bout)
                yield bout
            if commence:
                return
            erreur = LLMError("Réponse vide")
        except Exception as e:  # on remonte une erreur claire
            erreur = e if isinstance(e, LLMError) else LLMError(f"Erreur LLM ({provider}) : {e}")
            print(f"[llm] {erreur}")
            if commence:
                break
    raise erreur or LLMError("Aucun LLM n'est branché")


def ask(prompt: str, **kwargs) -> str:
    """Réponse complète, en une seule fois. Rien n'est affiché avant la fin : après une coupure, on peut recommencer."""
    try:
        texte = "".join(stream(prompt, **kwargs)).strip()
    except Coupure:
        texte = "".join(stream(prompt, **kwargs)).strip()
    if not texte:
        raise LLMError("Réponse vide")
    return texte


def ask_json(prompt: str, **kwargs):
    """Demande une réponse JSON au LLM et la lit (tolère du texte autour)."""
    texte = ask(prompt + "\n\nRéponds UNIQUEMENT avec du JSON valide.", **{"leger": True, **kwargs})
    match = re.search(r"(\{.*\}|\[.*\])", texte, re.DOTALL)
    if not match:
        raise LLMError(f"Pas de JSON dans la réponse : {texte[:200]}")
    try:
        return json.loads(match.group(1))
    except ValueError as e:
        raise LLMError(f"JSON invalide : {e}") from e
