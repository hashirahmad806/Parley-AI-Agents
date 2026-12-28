"""Configuration from environment variables (see .env.example)."""

import os
from dataclasses import dataclass
from typing import Literal, get_args

from parley.agents.contracts import Brains
from parley.llm.claude import Effort, claude_brains, claude_model
from parley.llm.scripted import scripted_brains


@dataclass(frozen=True)
class Settings:
    brains: Literal["scripted", "claude"] = "scripted"
    model: str = "claude-opus-5-6"
    effort: Effort = "low"
    database_url: str = ""
    cors_origins: tuple[str, ...] = ("http://localhost:4321", "http://127.0.0.1:4321")
    max_rooms: int = 200  # oldest rooms are deleted beyond this, so memory stays bounded

    @classmethod
    def from_env(cls) -> "Settings":
        def choice[T: str](name: str, default: T, allowed: tuple[T, ...]) -> T:
            value = os.getenv(name) or default
            if value not in allowed:
                raise ValueError(f"{name} must be one of {allowed}, not {value!r}")
            return value  # type: ignore[return-value]

        defaults = cls()
        origins = os.getenv("PARLEY_CORS_ORIGINS")
        return cls(
            brains=choice("PARLEY_BRAINS", defaults.brains, ("scripted", "claude")),
            model=os.getenv("PARLEY_MODEL") or defaults.model,
            effort=choice("PARLEY_EFFORT", defaults.effort, get_args(Effort)),
            database_url=os.getenv("DATABASE_URL", ""),
            cors_origins=tuple(origins.split(",")) if origins else defaults.cors_origins,
            max_rooms=int(os.getenv("PARLEY_MAX_ROOMS") or defaults.max_rooms),
        )


def make_brains(settings: Settings) -> Brains:
    if settings.brains == "claude":
        return claude_brains(claude_model(settings.model, settings.effort))
    return scripted_brains()
