from __future__ import annotations

from savesense.core.types import Payload


def field(payload: Payload, name: str, limit: int, required: bool = False) -> str:
    value = payload.get(name, "")
    if not isinstance(value, str) or len(value.strip()) > limit:
        raise ValueError(f"{name.capitalize()} must be at most {limit} characters.")
    value = value.strip()
    if required and not value:
        raise ValueError(f"Enter a {name}.")
    return value
