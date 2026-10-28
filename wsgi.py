"""Production WSGI entrypoint (gunicorn/waitress target: wsgi:app)."""
from app import create_app

app = create_app()
