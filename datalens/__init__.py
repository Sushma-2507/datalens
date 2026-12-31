"""DataLens application package."""

from config import Config


def create_app(config_class=Config):
    """Create and configure the Flask application.

    Flask is imported inside the factory so the core analysis package can be
    imported and tested without loading the web framework.
    """
    from flask import Flask, render_template

    from .api import register_api

    app = Flask(__name__)
    app.config.from_object(config_class)
    register_api(app)

    @app.get("/")
    def index():
        """Render the DataLens upload and audit dashboard shell."""
        return render_template("index.html")

    return app
