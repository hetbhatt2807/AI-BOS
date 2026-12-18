from functools import wraps
from flask import request, jsonify
import jwt
import os
import secrets
from pathlib import Path

JWT_SECRET_ENV = "AI_BOS_JWT_SECRET"
JWT_SECRET_MIN_LENGTH = 32


def configured_jwt_secret():
    secret = os.environ.get(JWT_SECRET_ENV)
    if not secret or len(secret) < JWT_SECRET_MIN_LENGTH:
        return None
    return secret


def configure_local_development_secret(secret_path=None):
    """Load or create a persistent local-only key when no deployment key exists.

    Tests and production continue to use explicit environment configuration.
    A local key is persisted so app restarts do not invalidate login tokens.
    """
    configured = os.environ.get(JWT_SECRET_ENV)
    if configured:
        return len(configured) >= JWT_SECRET_MIN_LENGTH
    if os.environ.get("AI_BOS_ENV", "development").strip().lower() != "development":
        return False

    path = Path(secret_path) if secret_path else Path(__file__).resolve().parents[3] / "instance" / "jwt_secret.key"
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists():
            secret = path.read_text(encoding="utf-8").strip()
            if len(secret) < JWT_SECRET_MIN_LENGTH:
                return False
        else:
            secret = secrets.token_urlsafe(48)
            try:
                with path.open("x", encoding="utf-8") as secret_file:
                    secret_file.write(secret)
            except FileExistsError:
                secret = path.read_text(encoding="utf-8").strip()
                if len(secret) < JWT_SECRET_MIN_LENGTH:
                    return False
        os.environ[JWT_SECRET_ENV] = secret
        return True
    except OSError:
        return False

def token_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        secret = configured_jwt_secret()
        if secret is None:
            return jsonify({"error": "Authentication service is unavailable"}), 503

        token = None

        # get token from header
        if "Authorization" in request.headers:
            parts = request.headers["Authorization"].split()
            if len(parts) == 2 and parts[0].lower() == "bearer":
                token = parts[1]

        if not token:
            return jsonify({"error": "Token is missing"}), 401

        try:
            data = jwt.decode(token, secret, algorithms=["HS256"])
            request.user = data  # attach user info
        except jwt.InvalidTokenError:
            return jsonify({"error": "Invalid or expired token"}), 401

        return f(*args, **kwargs)

    return decorated
