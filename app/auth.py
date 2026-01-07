import jwt
import os
from functools import wraps
from flask import request, jsonify, current_app

def require_auth(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        token = None
        
        # 1. Token aus Header extrahieren
        if 'Authorization' in request.headers:
            auth_header = request.headers['Authorization']
            if auth_header.startswith("Bearer "):
                token = auth_header.split(" ")[1]
        
        if not token:
            return jsonify({"errors": [{"code": "not_authorized", "message": "Token missing"}]}), 401

        try:
            # 2. Token validieren
            # HINWEIS: In der echten Umgebung (GitLab Pipeline) muss der Public Key
            # via ENV 'JWT_PUBLIC_KEY' bereitgestellt werden.
            public_key = current_app.config.get('JWT_PUBLIC_KEY')
            
            if public_key:
                # Echte Validierung mit Signatur
                payload = jwt.decode(token, public_key, algorithms=["RS256"])
            else:
                # Fallback für lokale Tests ohne Key (nur Decode, keine Verify)
                # ACHTUNG: Nur für Entwicklung!
                payload = jwt.decode(token, options={"verify_signature": False})
            
            # User ID für Audit Logging speichern
            request.user_id = payload.get('sub') or payload.get('preferred_username') or 'unknown'

        except jwt.ExpiredSignatureError:
            return jsonify({"errors": [{"code": "not_authorized", "message": "Token expired"}]}), 401
        except jwt.InvalidTokenError:
            return jsonify({"errors": [{"code": "not_authorized", "message": "Invalid token"}]}), 401

        return f(*args, **kwargs)
    return decorated