import logging
from pythonjsonlogger import jsonlogger
from flask import Flask
from flask_cors import CORS
from .config import Config
from .models import db

def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)

    # JSON Ausgabe nicht sortieren (für bessere Lesbarkeit)
    app.json.sort_keys = False

    # Setup Extensions
    CORS(app)
    db.init_app(app)

    logHandler = logging.StreamHandler()
    # Formatierung als JSON für Elastic/Kibana Kompatibilität
    formatter = jsonlogger.JsonFormatter(
        '%(asctime)s %(levelname)s %(name)s %(message)s'
    )
    logHandler.setFormatter(formatter)
    app.logger.addHandler(logHandler)
    app.logger.setLevel(app.config['LOG_LEVEL'])

    # Datenbank erstellen (nur für lokale Dev, in Prod via Migrationen)
    with app.app_context():
        db.create_all()

    # Blueprints/Routes registrieren
    from .routes import main_bp
    app.register_blueprint(main_bp)

    return app