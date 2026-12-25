"""Default storage locations for a standalone installation."""

from pathlib import Path


def default_home() -> Path:
    return Path.home() / ".living-world"


def model_cache() -> Path:
    return Path.home() / ".cache" / "living-world"
