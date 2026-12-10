"""Flask 应用工厂。"""

from flask import Flask

from app.api import register_blueprints
from app.config import Config


def create_app() -> Flask:
    app = Flask(__name__)
    app.config.from_object(Config)
    register_blueprints(app)
    return app
