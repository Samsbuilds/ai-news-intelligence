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

ATTENTE = 20      # secondes, quand la limite gratuite par minute est atteinte
_pause = 0.0      # Gemini est laissé de côté jusqu'à cette heure
_vu = (0.0, "", [])   # derniers modèles Ollama trouvés
alerte = ""       # dernier problème, en une phrase pour l'utilisateur


class LLMError(Exception):
    pass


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
    return {"gemini": config.GEMINI_MODELS[0], "ollama": (modele_local() or "").removesuffix(":latest"), "openai": config.OPENAI_MODEL,
            "anthropic": config.ANTHROPIC_MODEL}.get(p, "aucun")


# ---------- Appels ----------
def _gemini(messages, temperature, la_cle):
    """API compatible OpenAI de Gemini. Limite atteinte sur un modèle : on essaie le suivant, plus léger."""
    global _pause, alerte
    for tour, modele in enumerate(config.GEMINI_MODELS * 2):
        if tour == len(config.GEMINI_MODELS):  # tous ont refusé : limite par minute, on attend un peu une seule fois
            if r.status_code != 429 or re.search(r"per.?day", detail, re.I):
                break
            time.sleep(ATTENTE)
        with requests.post(GEMINI_URL, timeout=(10, 90), stream=True, headers={"Authorization": f"Bearer {la_cle}"}, json={
                "model": modele, "messages": messages, "temperature": temperature, "stream": True, "reasoning_effort": "low"}) as r:
            if r.status_code == 200:
                r.encoding = "utf-8"
                for ligne in r.iter_lines(decode_unicode=True):
                    if ligne.startswith("data: ") and ligne != "data: [DONE]":
                        choix = json.loads(ligne[6:]).get("choices") or [{}]
                        if texte := (choix[0].get("delta") or {}).get("content"):
                            yield texte
                return
            detail = r.text
            if r.status_code in (400, 401, 403) and re.search(r"api.?key|permission|credential", detail, re.I):
                alerte = "La clé Gemini n'est pas acceptée par Google."
                raise LLMError(alerte)
            if r.status_code not in (404, 429, 500, 503):
                break
    if r.status_code == 429:
        jour = bool(re.search(r"per.?day", detail, re.I))
        _pause = time.time() + (3600 if jour else 60)
        alerte = f"La limite gratuite de Gemini est atteinte. Réessaie {'demain' if jour else 'dans une minute'}."
    else:
        alerte = f"Gemini ne répond pas pour le moment (erreur {r.status_code})."
    raise LLMError(alerte)


def _appeler(provider, messages, temperature):
    if provider == "gemini":
        yield from _gemini(messages, temperature, cle())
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


def stream(prompt: str, system: str = SYSTEME, temperature: float = 0.2):
    """Envoie un prompt et renvoie la réponse morceau par morceau. Si un LLM échoue avant d'écrire, on passe au suivant."""
    global _pause, alerte
    messages, erreur = [{"role": "system", "content": system}, {"role": "user", "content": prompt}], None
    for provider in fournisseurs():
        commence = False
        try:
            for bout in _appeler(provider, messages, temperature):
                commence = commence or bool(bout)
                yield bout
            if commence:
                if provider == "gemini":
                    alerte = ""
                return
            erreur = LLMError("Réponse vide")
        except Exception as e:  # on remonte une erreur claire
            erreur = e if isinstance(e, LLMError) else LLMError(f"Erreur LLM ({provider}) : {e}")
            if provider == "gemini" and not isinstance(e, LLMError):
                alerte, _pause = "Gemini est injoignable. Vérifie ta connexion Internet.", time.time() + 30
            print(f"[llm] {erreur}")
            if commence:
                break
    raise erreur or LLMError("Aucun LLM n'est branché")


def ask(prompt: str, **kwargs) -> str:
    """Réponse complète, en une seule fois."""
    texte = "".join(stream(prompt, **kwargs)).strip()
    if not texte:
        raise LLMError("Réponse vide")
    return texte


def ask_json(prompt: str, **kwargs):
    """Demande une réponse JSON au LLM et la lit (tolère du texte autour)."""
    texte = ask(prompt + "\n\nRéponds UNIQUEMENT avec du JSON valide.", **kwargs)
    match = re.search(r"(\{.*\}|\[.*\])", texte, re.DOTALL)
    if not match:
        raise LLMError(f"Pas de JSON dans la réponse : {texte[:200]}")
    try:
        return json.loads(match.group(1))
    except ValueError as e:
        raise LLMError(f"JSON invalide : {e}") from e
