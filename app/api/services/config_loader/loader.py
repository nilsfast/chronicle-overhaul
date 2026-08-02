import logging
from pathlib import Path

import yaml
from pydantic import ValidationError
from sqlalchemy.orm import Session

from api.services.config_loader.reconciler import ConfigError, apply_config
from api.services.config_loader.schemas import ConfigFile


def load_config_file(path: str) -> ConfigFile | None:
    config_path = Path(path)
    if not config_path.is_file():
        logging.info(f"No config file at {path}, skipping config-driven setup")
        return None

    with config_path.open() as f:
        raw = yaml.safe_load(f) or {}

    try:
        return ConfigFile.model_validate(raw)
    except ValidationError as exc:
        raise ConfigError(f"Invalid config file {path}: {exc}") from exc


def apply_config_file(db: Session, path: str) -> bool:
    """Load and apply `path`. Returns False if no config file exists there."""
    config = load_config_file(path)
    if config is None:
        return False

    apply_config(db, config)
    logging.info(
        f"Applied config file {path}: {len(config.calendars)} calendar(s), "
        f"{len(config.profiles)} profile(s)"
    )
    return True
