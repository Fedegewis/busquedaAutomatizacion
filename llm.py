"""Punto único de acceso a la API de Claude: modelo, llamada y costo.

El modelo se puede cambiar con CLAUDE_MODEL en .env (p.ej. claude-sonnet-5-5
o claude-haiku-5-5 para abaratar). Por defecto usa claude-opus-5-5, que respeta
mucho mejor las reglas largas del prompt (no inventar, verbos, idioma).
"""
import os

from anthropic import Anthropic

DEFAULT_MODEL = "claude-opus-5-5"

# USD por millón de tokens (input, output). Si el modelo no está acá, el costo
# se muestra como "desconocido" en vez de inventar un número.
PRICES = {
    "claude-opus-5-5": (4.00, 20.00),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-sonnet-5": (2.00, 10.00),
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-haiku-4-5": (1.00, 5.00),
}

# Modelos que aceptan el fallback del lado del servidor ante una negativa.
_FALLBACK_MODELS = {"claude-opus-5-5", "claude-sonnet-5-5"}

_client = None


def model() -> str:
    return os.getenv("CLAUDE_MODEL", "").strip() or DEFAULT_MODEL


def _get_client() -> Anthropic:
    global _client
    if _client is None:
        _client = Anthropic()
    return _client


def ask(messages: list, max_tokens: int = 16000, label: str = "") -> str:
    """Manda `messages` a Claude y devuelve el texto de la respuesta.
    Imprime tokens y costo. Lanza RuntimeError si el modelo se niega o si la
    respuesta se cortó por max_tokens."""
    name = model()
    kwargs = dict(model=name, max_tokens=max_tokens, messages=messages)
    client = _get_client()
    if name in _FALLBACK_MODELS:
        response = client.beta.messages.create(
            betas=["server-side-fallback-2026-07-01"], fallbacks="default", **kwargs
        )
    else:
        response = client.messages.create(**kwargs)

    if response.stop_reason == "refusal":
        raise RuntimeError("Claude se negó a responder esta solicitud.")
    if response.stop_reason == "max_tokens":
        raise RuntimeError("La respuesta de Claude se cortó (max_tokens). Reintentá.")

    _print_cost(response, label)
    return "\n".join(
        block.text for block in response.content
        if getattr(block, "type", None) == "text" and block.text
    ).strip()


def _print_cost(response, label: str) -> None:
    tin, tout = response.usage.input_tokens, response.usage.output_tokens
    served_by = getattr(response, "model", None) or model()
    price = PRICES.get(served_by) or PRICES.get(model())
    cost = f"${(tin * price[0] + tout * price[1]) / 1_000_000:.4f} USD" if price else "desconocido"
    prefix = f"{label} — " if label else ""
    print(f"  {prefix}Tokens: {tin} in / {tout} out — Costo: {cost} ({served_by})")
