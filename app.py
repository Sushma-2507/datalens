"""WSGI entry point used by Flask locally and by Gunicorn in deployment."""

from datalens import create_app

app = create_app()
