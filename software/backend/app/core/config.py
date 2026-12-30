"""Typed application settings loaded from environment and repository `.env`."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# software/backend/app/core/config.py -> repo root is 4 parents up
REPO_ROOT = Path(__file__).resolve().parents[4]

RuntimeMode = Literal["hybrid", "simulation", "hardware"]
AudioInputMode = Literal["browser", "esp32"]
AudioOutputMode = Literal["browser", "esp32", "both"]


class Settings(BaseSettings):
    """Canonical PROTO-X-ROVA v2 runtime configuration."""

    model_config = SettingsConfigDict(
        env_file=str(REPO_ROOT / ".env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # 1. Google Gemini API (used in Phase 2; strictly server-side)
    # Supports comma-separated keys for automatic rate-limit / quota failover!
    gemini_api_key: str = ""
    gemini_api_keys: str = ""
    gemini_live_model: str = "gemini-4-live"
    gemini_fallback_models: str = "gemini-live-1,gemini-4-live"
    gemini_voice_name: str = "Fola"

    # 2. Runtime Mode
    rova_mode: RuntimeMode = "hybrid"

    # 3. Web Server & Security
    web_host: str = "0.0.0.0"
    web_port: int = Field(default=8080, ge=1, le=65535)
    rova_api_token: str = ""
    ssl_cert_file: str = ""
    ssl_key_file: str = ""

    # 4. Multimodal Audio & Vision Routing
    audio_input: AudioInputMode = "browser"
    audio_output: AudioOutputMode = "both"
    camera_source: str = "browser"
    camera_index: int = Field(default=0, ge=0)
    vision_enabled_default: bool = True
    vision_frame_fps: float = Field(default=1.0, gt=0.0, le=30.0)
    vision_max_width: int = Field(default=640, ge=64, le=1920)
    autonomous_max_step_ms: int = Field(default=2500, ge=200, le=5000)

    # 5. ESP32 Hardware TCP Bridges
    chassis_tcp_host: str = "0.0.0.0"
    chassis_tcp_port: int = Field(default=4000, ge=0, le=65535)
    arm_tcp_host: str = "0.0.0.0"
    arm_tcp_port: int = Field(default=4001, ge=0, le=65535)
    rotation_360_ms: int = Field(default=3200, ge=500, le=20000)

    # 6. Robot Identity & Data
    robot_profile_path: str = "software/config/robot_profile.txt"
    reminders_file: str = "software/config/reminders.json"

    @property
    def resolved_api_keys(self) -> list[str]:
        """Return deduplicated, non-placeholder Gemini API keys in priority order."""
        raw_parts: list[str] = []
        for field in (self.gemini_api_key, self.gemini_api_keys):
            if field:
                raw_parts.extend(field.split(","))
        keys: list[str] = []
        seen: set[str] = set()
        for part in raw_parts:
            cleaned = part.strip()
            if not cleaned or cleaned.lower().startswith("your_gemini_api_key"):
                continue
            if cleaned not in seen:
                seen.add(cleaned)
                keys.append(cleaned)
        return keys

    @property
    def resolved_live_models(self) -> list[str]:
        """Return ordered deduplicated Gemini Live models: [primary, *fallbacks]."""
        raw_parts = [self.gemini_live_model, *self.gemini_fallback_models.split(",")]
        models: list[str] = []
        seen: set[str] = set()
        for part in raw_parts:
            cleaned = part.strip()
            if cleaned and cleaned not in seen:
                seen.add(cleaned)
                models.append(cleaned)
        return models or ["gemini-4-live"]

    @property
    def auth_required(self) -> bool:
        return bool(self.rova_api_token.strip())

    @property
    def frontend_dist_dir(self) -> Path:
        return REPO_ROOT / "software" / "frontend" / "dist"

    def resolve_path(self, path_str: str) -> Path:
        path = Path(path_str)
        return path if path.is_absolute() else (REPO_ROOT / path)
