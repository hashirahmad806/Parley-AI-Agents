"""Configuration from environment variables (see .env.example)."""

import os
from dataclasses import dataclass
from typing import Literal, get_args

from parley.agents.contracts import Brains
from parley.llm.claude import Effort, claude_brains, claude_model
from parley.llm.groq import groq_brains, groq_model
from parley.llm.scripted import scripted_brains

DEFAULT_MODELS = {"claude": "claude-opus-5-6", "groq": "openai/gpt-oss-120b"}
GROQ_JUDGE = "openai/gpt-oss-20b"  # a second model has its own free daily limit


@dataclass(frozen=True)
class Settings:
    brains: Literal["scripted", "claude", "groq"] = "scripted"
    model: str = ""  # empty: the provider's default
    judge_model: str = ""  # Groq only: the Referee's model
    effort: Effort = "low"
    database_url: str = ""
    deals_db: str = ""  # co-pilot deals file; empty keeps them in memory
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
            brains=choice("PARLEY_BRAINS", defaults.brains, ("scripted", "claude", "groq")),
            model=os.getenv("PARLEY_MODEL", ""),
            judge_model=os.getenv("PARLEY_JUDGE_MODEL", ""),
            effort=choice("PARLEY_EFFORT", defaults.effort, get_args(Effort)),
            database_url=os.getenv("DATABASE_URL", ""),
            # Vercel's disk is read-only: there, deals need the database.
            deals_db=os.getenv("PARLEY_DEALS_DB", "" if os.getenv("VERCEL") else ".parley/deals.db"),
            cors_origins=tuple(origins.split(",")) if origins else defaults.cors_origins,
            max_rooms=int(os.getenv("PARLEY_MAX_ROOMS") or defaults.max_rooms),
        )

    @property
    def model_name(self) -> str:
        return self.model or DEFAULT_MODELS.get(self.brains, "")

    @property
    def recorded_with(self) -> str:
        """What a recording is labelled with, so the website can name it."""
        match self.brains:
            case "claude":
                return self.model_name
            case "groq":
                return f"{self.model_name.removeprefix('openai/')} on Groq"
            case _:
                return "scripted"


def make_brains(settings: Settings) -> Brains:
    match settings.brains:
        case "claude":
            return claude_brains(claude_model(settings.model_name, settings.effort))
        case "groq":
            model = groq_model(settings.model_name, settings.effort)
            judge = groq_model(settings.judge_model or GROQ_JUDGE, settings.effort)
            return groq_brains(model, judge)
        case _:
            return scripted_brains()
