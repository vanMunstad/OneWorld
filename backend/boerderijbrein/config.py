"""Configuratie via omgevingsvariabelen. Geen geheimen in code of logbestanden."""
from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Settings:
    database_url: str
    raw_dir: Path
    demo_now: datetime | None   # vaste demoklok; None = echte klok
    llm_provider: str           # "off" (standaard) | "fake" (alleen tests)
    run_worker_in_api: bool


def load_settings() -> Settings:
    demo_now = os.environ.get("DEMO_NOW", "2026-11-30T09:00:00+01:00")
    return Settings(
        database_url=os.environ.get("DATABASE_URL", "postgresql://boer@localhost:55432/boerderijbrein"),
        raw_dir=Path(os.environ.get("RAW_DIR", str(ROOT / ".data" / "raw"))),
        demo_now=datetime.fromisoformat(demo_now) if demo_now and demo_now != "off" else None,
        llm_provider=os.environ.get("LLM_PROVIDER", "off"),
        run_worker_in_api=os.environ.get("RUN_WORKER_IN_API", "1") == "1",
    )


settings = load_settings()


def reload() -> Settings:
    global settings
    settings = load_settings()
    return settings
