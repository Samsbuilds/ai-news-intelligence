"""Petite couche d'abstraction pour appeler un LLM (Ollama, OpenAI ou Claude)."""
import json
import re
import requests
import config


class LLMError(Exception):
    pass


def is_available() -> bool:
    """Vrai si un LLM est configuré et joignable."""
    if config.LLM_PROVIDER == "none":
        return False
    if config.LLM_PROVIDER == "ollama":
        try:
            requests.get(f"{config.OLLAMA_URL}/api/tags", timeout=2)
            return True
        except requests.RequestException:
            return False
    if config.LLM_PROVIDER == "openai":
        return bool(config.OPENAI_API_KEY)
    if config.LLM_PROVIDER == "anthropic":
        return bool(config.ANTHROPIC_API_KEY)
    return False


def ask(prompt: str, system: str = "Tu es un assistant d'analyse de presse. Réponds en français.",
        temperature: float = 0.2) -> str:
    """Envoie un prompt au LLM choisi et renvoie le texte de la réponse."""
    provider = config.LLM_PROVIDER
    try:
        if provider == "ollama":
            r = requests.post(f"{config.OLLAMA_URL}/api/chat", timeout=180, json={
                "model": config.OLLAMA_MODEL,
                "messages": [{"role": "system", "content": system},
                             {"role": "user", "content": prompt}],
                "stream": False,
                "options": {"temperature": temperature},
            })
            r.raise_for_status()
            return r.json()["message"]["content"].strip()

        if provider == "openai":
            from openai import OpenAI
            client = OpenAI(api_key=config.OPENAI_API_KEY)
            resp = client.chat.completions.create(
                model=config.OPENAI_MODEL, temperature=temperature,
                messages=[{"role": "system", "content": system},
                          {"role": "user", "content": prompt}])
            return resp.choices[0].message.content.strip()

        if provider == "anthropic":
            import anthropic
            client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)
            resp = client.messages.create(
                model=config.ANTHROPIC_MODEL, max_tokens=1500, temperature=temperature,
                system=system, messages=[{"role": "user", "content": prompt}])
            return resp.content[0].text.strip()
    except Exception as e:  # on remonte une erreur claire
        raise LLMError(f"Erreur LLM ({provider}) : {e}") from e
    raise LLMError(f"Fournisseur LLM inconnu ou désactivé : {provider}")


def ask_json(prompt: str, **kwargs):
    """Demande une réponse JSON au LLM et la parse (tolère du texte autour)."""
    text = ask(prompt + "\n\nRéponds UNIQUEMENT avec du JSON valide.", **kwargs)
    match = re.search(r"(\{.*\}|\[.*\])", text, re.DOTALL)
    if not match:
        raise LLMError(f"Pas de JSON dans la réponse : {text[:200]}")
    return json.loads(match.group(1))
