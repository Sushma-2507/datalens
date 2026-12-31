"""DataLens application package."""

from flask import Flask, render_template

from config import Config


def create_app(config_class=Config):
    """Create and configure the Flask application."""
    app = Flask(__name__)
    app.config.from_object(config_class)

    @app.get("/")
    def index():
        """Render the placeholder page for milestone M0."""
        return render_template("index.html")

    return app
