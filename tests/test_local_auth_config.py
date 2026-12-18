from backend.shared.utils.auth_middleware import (
    JWT_SECRET_ENV,
    configure_local_development_secret,
    configured_jwt_secret,
)


def test_local_development_secret_is_generated_once_and_reused(tmp_path, monkeypatch):
    secret_path = tmp_path / "instance" / "jwt_secret.key"
    monkeypatch.delenv(JWT_SECRET_ENV, raising=False)
    monkeypatch.setenv("AI_BOS_ENV", "development")

    assert configure_local_development_secret(secret_path)
    first = configured_jwt_secret()
    assert first and len(first) >= 32
    monkeypatch.delenv(JWT_SECRET_ENV)

    assert configure_local_development_secret(secret_path)
    assert configured_jwt_secret() == first


def test_secret_generation_stays_disabled_outside_development(tmp_path, monkeypatch):
    monkeypatch.delenv(JWT_SECRET_ENV, raising=False)
    monkeypatch.setenv("AI_BOS_ENV", "production")

    assert configure_local_development_secret(tmp_path / "secret.key") is False
    assert not (tmp_path / "secret.key").exists()
