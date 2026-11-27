import time

import ollama
import requests

from config import (
    get_ollama_base_url,
    get_text_provider,
    get_gemini_api_key,
    get_gemini_text_model,
    get_nanobanana2_api_base_url,
)

_selected_model: str | None = None


def _client() -> ollama.Client:
    return ollama.Client(host=get_ollama_base_url())


def list_models() -> list[str]:
    """
    Lists all models available on the local Ollama server.

    Returns:
        models (list[str]): Sorted list of model names.
    """
    response = _client().list()
    return sorted(m.model for m in response.models)


def select_model(model: str) -> None:
    """
    Sets the model to use for all subsequent generate_text calls.

    Args:
        model (str): An Ollama model name (must be already pulled).
    """
    global _selected_model
    _selected_model = model


def get_active_model() -> str | None:
    """
    Returns the currently selected model, or None if none has been selected.
    """
    return _selected_model


def gemini_generate(prompt: str, retries: int = 3) -> str | None:
    """
    Generates text with the Gemini API (free text tier).

    Args:
        prompt (str): User prompt
        retries (int): Attempts on rate limits / temporary errors

    Returns:
        response (str | None): Generated text, or None if Gemini is unavailable.
    """
    api_key = get_gemini_api_key()
    if not api_key:
        return None

    endpoint = (
        f"{get_nanobanana2_api_base_url().rstrip('/')}"
        f"/models/{get_gemini_text_model()}:generateContent"
    )
    for attempt in range(retries):
        try:
            response = requests.post(
                endpoint,
                headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
                json={"contents": [{"parts": [{"text": prompt}]}]},
                timeout=120,
            )
            if response.status_code in (429, 500, 503) and attempt < retries - 1:
                time.sleep(10 * (attempt + 1))
                continue
            response.raise_for_status()
            parts = response.json()["candidates"][0]["content"]["parts"]
            text = "".join(part.get("text", "") for part in parts).strip()
            if text:
                return text
        except Exception as e:
            print(f"Gemini text request failed: {e}")
    return None


def generate_text(prompt: str, model_name: str = None, use_gemini: bool = True) -> str:
    """
    Generates text. Uses Gemini when text_provider is "gemini" (falling back
    to Ollama if Gemini is unavailable), otherwise the local Ollama server.

    Args:
        prompt (str): User prompt
        model_name (str): Optional Ollama model name override
        use_gemini (bool): Set False to force Ollama

    Returns:
        response (str): Generated text
    """
    if use_gemini and not model_name and get_text_provider() == "gemini":
        text = gemini_generate(prompt)
        if text is not None:
            return text
        print("Gemini unavailable, falling back to the local Ollama model.")

    model = model_name or _selected_model
    if not model:
        raise RuntimeError(
            "No Ollama model selected. Call select_model() first or pass model_name."
        )

    response = _client().chat(
        model=model,
        messages=[{"role": "user", "content": prompt}],
    )

    return response["message"]["content"].strip()
