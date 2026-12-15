from functools import wraps
from flask import request, jsonify
import jwt
import os

JWT_SECRET_ENV = "AI_BOS_JWT_SECRET"
JWT_SECRET_MIN_LENGTH = 32


def configured_jwt_secret():
    secret = os.environ.get(JWT_SECRET_ENV)
    if not secret or len(secret) < JWT_SECRET_MIN_LENGTH:
        return None
    return secret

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
