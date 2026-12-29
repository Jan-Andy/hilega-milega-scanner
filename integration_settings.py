"""Optional settings for a locally hosted Market Desk."""
from dataclasses import dataclass, field
import os
from pathlib import Path
import tomllib

SETTINGS_PATH = Path.home() / ".market-desk" / "integrations.toml"
DEFAULT_OPENAI_MODEL = "gpt-5.4-mini"


@dataclass(frozen=True)
class ZerodhaSettings:
    api_key: str = field(repr=False)
    api_secret: str = field(repr=False)
    client_id: str = field(repr=False)


def _read_settings():
    try:
        with SETTINGS_PATH.open("rb") as settings:
            return tomllib.load(settings)
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as exc:
        raise ValueError("Check that ~/.market-desk/integrations.toml is readable and valid TOML.") from exc


def _setting(section, name, env):
    value = os.environ.get(env, section.get(name, ""))
    if not isinstance(value, str):
        raise ValueError(f"Use a quoted string for {name} in the integration settings.")
    return value.strip()


def zerodha_settings():
    section = _read_settings().get("zerodha", {})
    if not isinstance(section, dict):
        raise ValueError("Use a [zerodha] section in the integration settings.")
    settings = ZerodhaSettings(
        _setting(section, "api_key", "ZERODHA_API_KEY"),
        _setting(section, "api_secret", "ZERODHA_API_SECRET"),
        _setting(section, "client_id", "ZERODHA_CLIENT_ID").upper(),
    )
    return settings if settings.api_key and settings.api_secret and settings.client_id else None


def openai_settings():
    section = _read_settings().get("openai", {})
    if not isinstance(section, dict):
        raise ValueError("Use an [openai] section in the integration settings.")
    return (
        _setting(section, "api_key", "OPENAI_API_KEY"),
        _setting(section, "model", "OPENAI_MODEL") or DEFAULT_OPENAI_MODEL,
    )
