"""Petite couche d'abstraction pour appeler un LLM (Ollama, OpenAI ou Claude), en streaming."""
import json
import re

import requests

import config

SYSTEME = "Tu es un assistant d'analyse de presse. Réponds en français."


class LLMError(Exception):
    pass


def is_available() -> bool:
    """Vrai si un LLM est configuré et joignable."""
    if config.LLM_PROVIDER == "ollama":
        try:
            r = requests.get(f"{config.OLLAMA_URL}/api/tags", timeout=1.5)
            noms = [m["name"] for m in r.json().get("models", [])]
            return any(n.split(":latest")[0] == config.OLLAMA_MODEL for n in noms)
        except (requests.RequestException, ValueError):
            return False
    if config.LLM_PROVIDER == "openai":
        return bool(config.OPENAI_API_KEY)
    if config.LLM_PROVIDER == "anthropic":
        return bool(config.ANTHROPIC_API_KEY)
    return False


def nom() -> str:
    """Nom du modèle utilisé (affiché dans l'interface)."""
    return {"ollama": config.OLLAMA_MODEL, "openai": config.OPENAI_MODEL,
            "anthropic": config.ANTHROPIC_MODEL}.get(config.LLM_PROVIDER, "aucun")


def stream(prompt: str, system: str = SYSTEME, temperature: float = 0.2):
    """Envoie un prompt au LLM et renvoie la réponse morceau par morceau (générateur)."""
    provider = config.LLM_PROVIDER
    messages = [{"role": "system", "content": system}, {"role": "user", "content": prompt}]
    try:
        if provider == "ollama":
            with requests.post(f"{config.OLLAMA_URL}/api/chat", timeout=300, stream=True, json={
                    "model": config.OLLAMA_MODEL, "messages": messages, "stream": True,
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
                    model=config.ANTHROPIC_MODEL, max_tokens=16000, system=system,
                    output_config={"effort": "low"},
                    messages=[{"role": "user", "content": prompt}]) as s:
                yield from s.text_stream
        else:
            raise LLMError(f"Fournisseur LLM inconnu ou désactivé : {provider}")
    except LLMError:
        raise
    except Exception as e:  # on remonte une erreur claire
        raise LLMError(f"Erreur LLM ({provider}) : {e}") from e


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
