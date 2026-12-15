"""Where the real model lives. Every preset is an OpenAI-compatible endpoint."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Preset:
    base_url: str
    key_env: str
    default_model: str | None
    note: str = ""
    pace_seconds: float = 0.0  # gap between upstream calls, to stay under free-tier requests-per-minute


PRESETS: dict[str, Preset] = {
    "cerebras": Preset("https://api.cerebras.ai/v1", "CEREBRAS_API_KEY", "gpt-oss-120b",
                       "free trial: 5 requests/min, 30K uncached tokens/min; Rehearsal paces calls 15s apart",
                       pace_seconds=15.0),
    "groq": Preset("https://api.groq.com/openai/v1", "GROQ_API_KEY", "openai/gpt-oss-20b",
                   "gpt-oss-20b is the open model Cortensor's network serves; Groq's FREE tier allows 8K tokens/min, "
                   "below one OpenMinion turn (~10K), so it needs a paid (Dev) tier"),
    "cortensor-portal": Preset("https://api.cortensor.app/v1", "CORTENSOR_API_KEY", "oss-20b",
                               "Cortensor's hosted gateway; access is coordinated in the Cortensor Discord"),
    "gemini": Preset("https://generativelanguage.googleapis.com/v1beta/openai", "GEMINI_API_KEY", None,
                     "pass --model with a current Gemini model id", pace_seconds=6.5),
    "openrouter": Preset("https://openrouter.ai/api/v1", "OPENROUTER_API_KEY", None),
    "openai": Preset("https://api.openai.com/v1", "OPENAI_API_KEY", None),
    "custom": Preset("", "REHEARSAL_API_KEY", None, "pass --base-url and --model"),
}


@dataclass(frozen=True)
class Target:
    provider: str
    base_url: str
    model: str
    api_key: str
    pace_seconds: float = 0.0


def load_dotenv(path: str | Path = ".env") -> None:
    """Minimal .env reader: KEY=VALUE lines, existing environment wins, values never printed."""
    p = Path(path)
    if not p.is_file():
        return
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        value = value.strip().strip('"').strip("'")
        if value and key.strip() not in os.environ:
            os.environ[key.strip()] = value


def resolve(provider: str, *, model: str | None, base_url: str | None, pace: float | None = None) -> Target:
    if provider not in PRESETS:
        raise ValueError(f"unknown provider {provider!r}; choose from {', '.join(PRESETS)}")
    preset = PRESETS[provider]
    url = (base_url or preset.base_url).rstrip("/")
    chosen = model or preset.default_model
    if not url:
        raise ValueError(f"--base-url is required for provider {provider!r}")
    if not chosen:
        raise ValueError(f"--model is required for provider {provider!r}" + (f" ({preset.note})" if preset.note else ""))
    key = os.environ.get(preset.key_env, "").strip()
    if not key:
        raise ValueError(f"set {preset.key_env} in your environment or in .env (see .env.example)")
    return Target(provider=provider, base_url=url, model=chosen, api_key=key,
                  pace_seconds=preset.pace_seconds if pace is None else max(0.0, pace))
