"""Configuration loading with safe defaults.

All tunable thresholds live in ``config/inspection_config.json`` so that no
dataset-specific constant is hidden inside the algorithm code.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any, Dict, Optional

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "config" / "inspection_config.json"


def _deep_update(base: Dict[str, Any], override: Dict[str, Any]) -> Dict[str, Any]:
    """Recursively merge ``override`` into ``base`` (returns a new dict)."""
    result = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = _deep_update(result[key], value)
        else:
            result[key] = copy.deepcopy(value)
    return result


def load_config(path: Optional[str | Path] = None,
                overrides: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Load the JSON configuration file and apply optional overrides.

    Raises:
        FileNotFoundError: if the configuration file is missing.
        ValueError: if the file is not valid JSON or thresholds are inconsistent.
    """
    cfg_path = Path(path) if path else DEFAULT_CONFIG_PATH
    if not cfg_path.is_file():
        raise FileNotFoundError(f"Configuration file not found: {cfg_path}")
    try:
        cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON in configuration file {cfg_path}: {exc}") from exc
    if overrides:
        cfg = _deep_update(cfg, overrides)
    validate_config(cfg)
    return cfg


def validate_config(cfg: Dict[str, Any]) -> None:
    """Sanity-check the thresholds that drive the decision logic."""
    p = cfg["presence"]
    if not 0.0 <= p["absent_threshold"] < p["present_threshold"] <= 1.0:
        raise ValueError("Require 0 <= absent_threshold < present_threshold <= 1")
    weights = p["weights"]
    if any(w < 0 for w in weights.values()) or sum(weights.values()) <= 0:
        raise ValueError("Presence weights must be non-negative and not all zero")
    if cfg["processing"]["work_long_side"] < 200:
        raise ValueError("work_long_side is too small for reliable inspection")
