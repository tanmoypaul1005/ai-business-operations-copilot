import json
from functools import lru_cache

from app.core.config import get_settings
from app.core.security import decrypt
from app.llm.base import LLMError, LLMResult, Provider
from app.llm.budget import check_budget
from app.llm.gemini_provider import GeminiProvider
from app.llm.openai_provider import OpenAIProvider
from app.models import Organization, Usage

PROVIDERS: dict[str, type[Provider]] = {"openai": OpenAIProvider, "gemini": GeminiProvider}

# USD per 1M tokens (input, output). Estimates from public price lists, Dec 2026; override with MODEL_PRICES.
PRICES = {
    "gpt-6.3-astra": (8, 40), "gpt-6.2-sol": (2, 10), "gpt-6-luna": (0.1, 0.5),
    "gemini-3.8-flash": (0.75, 3.75), "gemini-flash-latest": (0.75, 3.75),
    "gemini-3.5-flash-lite": (0.3, 2.5), "gemini-3.1-pro-preview": (2, 12),
    "text-embedding-3-small": (0.02, 0), "text-embedding-3-large": (0.13, 0), "gemini-embedding-001": (0.15, 0),
}


def estimate_cost(model: str, input_tokens: int, output_tokens: int) -> float:
    price_in, price_out = get_settings().model_prices.get(model) or PRICES.get(model, (0, 0))
    return (input_tokens * price_in + output_tokens * price_out) / 1_000_000


def api_key(org: Organization, provider: str) -> str:
    if org.provider_keys.get(provider):
        return decrypt(org.provider_keys[provider])
    return getattr(get_settings(), f"{provider}_api_key", "")


@lru_cache(maxsize=64)
def _build(name: str, key: str) -> Provider:
    return PROVIDERS[name](key)


def get_provider(org: Organization, name: str) -> Provider:
    if name not in PROVIDERS:
        raise LLMError(f"Unknown provider '{name}'")
    key = api_key(org, name)
    if not key:
        raise LLMError(f"No API key for {name}. Add one in Settings or set {name.upper()}_API_KEY.")
    return _build(name, key)


def models_for(provider: str) -> list[str]:
    return [m.strip() for m in getattr(get_settings(), f"{provider}_models").split(",") if m.strip()]


def resolve_model(org: Organization, provider: str = "", model: str = "") -> tuple[str, str]:
    provider = provider or org.default_provider
    if not provider:
        provider = next((p for p in PROVIDERS if api_key(org, p)), "gemini")
    if not model:
        model = org.default_model if org.default_provider == provider and org.default_model else models_for(provider)[0]
    return provider, model


async def record_usage(org_id: str, user_id: str, provider: str, model: str, feature: str,
                       input_tokens: int, output_tokens: int = 0) -> float:
    cost = estimate_cost(model, input_tokens, output_tokens)
    await Usage(organization_id=org_id, user_id=user_id, provider=provider, model=model, feature=feature,
                input_tokens=input_tokens, output_tokens=output_tokens, cost=cost).insert()
    return cost


async def complete(org: Organization, user_id: str, feature: str, messages: list[dict], *,
                   provider: str = "", model: str = "", **kwargs) -> LLMResult:
    provider, model = resolve_model(org, provider, model)
    await check_budget(org, user_id)
    result = None
    async for kind, data in get_provider(org, provider).stream(messages, model, **kwargs):
        if kind == "done":
            result = data
    if result is None:
        raise LLMError("The model returned no result")
    await record_usage(str(org.id), user_id, provider, model, feature, result.input_tokens, result.output_tokens)
    return result


async def structured(org: Organization, user_id: str, feature: str, messages: list[dict], schema: dict, **kwargs) -> dict:
    result = await complete(org, user_id, feature, messages, schema=schema, **kwargs)
    try:
        return json.loads(result.text)
    except json.JSONDecodeError as e:
        raise LLMError("The model did not return valid JSON") from e


async def embed(org: Organization, user_id: str, provider: str, model: str, texts: list[str], *, query: bool = False):
    await check_budget(org, user_id)
    vectors, tokens = await get_provider(org, provider).embed(texts, model, get_settings().embedding_dim, query=query)
    await record_usage(str(org.id), user_id, provider, model, "embedding", tokens)
    return vectors
