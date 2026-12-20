"""Load project settings with optional private credentials and env overrides."""
import os
from pathlib import Path

import yaml


def load_config():
    directory = Path(__file__).resolve().parent
    config_path = directory / "config.yml"
    local_path = directory / "config.local.yml"
    config = {}
    for path in (config_path, local_path):
        if path.is_file():
            with path.open(encoding="utf-8") as handle:
                values = yaml.safe_load(handle) or {}
            if not isinstance(values, dict):
                raise ValueError(f"{path.name} must contain a YAML mapping")
            config.update(values)

    for setting, variable in (("USERNAME", "QFNU_USER"), ("PASSWORD", "QFNU_PASS")):
        value = os.environ.get(variable) or config.get(setting) or ""
        config[setting] = str(value)
    return config
