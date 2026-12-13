"""Tests for single-file Settings configuration loaded from src/.env."""

from pathlib import Path

from src.config import Settings


def test_settings_loads_comma_separated_and_empty_cors_from_env_file(tmp_path: Path) -> None:
    env_comma = tmp_path / "comma.env"
    env_comma.write_text(
        'CORS_ORIGINS="http://localhost:3000, http://127.0.0.1:3000"\nPORT=5050\n',
        encoding="utf-8",
    )
    cfg_comma = Settings(_env_file=env_comma)
    assert cfg_comma.CORS_ORIGINS == ["http://localhost:3000", "http://127.0.0.1:3000"]
    assert cfg_comma.PORT == 5050

    env_json = tmp_path / "json.env"
    env_json.write_text('CORS_ORIGINS=\'["https://app.example.com"]\'\n', encoding="utf-8")
    cfg_json = Settings(_env_file=env_json)
    assert cfg_json.CORS_ORIGINS == ["https://app.example.com"]

    env_empty = tmp_path / "empty.env"
    env_empty.write_text('CORS_ORIGINS=""\n', encoding="utf-8")
    cfg_empty = Settings(_env_file=env_empty)
    assert cfg_empty.CORS_ORIGINS == ["http://localhost:3000", "http://127.0.0.1:3000"]


def test_settings_reads_workspace_src_env_without_error() -> None:
    cfg = Settings()
    assert isinstance(cfg.CORS_ORIGINS, list)
    assert cfg.model_config.get("env_file") == "src/.env"
