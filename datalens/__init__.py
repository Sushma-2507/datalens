"""DataLens application package."""

from config import Config


def create_app(config_class=Config):
    """Create and configure the Flask application.

    Flask is imported inside the factory so the core analysis package can be
    imported and tested without loading the web framework.
    """
    from flask import Flask, render_template

    app = Flask(__name__)
    app.config.from_object(config_class)

    @app.get("/")
    def index():
        """Render the placeholder page for milestone M0."""
        return render_template("index.html")

    return app
