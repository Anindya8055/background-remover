"""Gunicorn production server config.

IMPORTANT: JOBS is tracked in in-process memory (see app.py). That state is
NOT shared across worker processes, so running with workers > 1 will cause
/api/preview and /api/download to randomly 404 depending on which worker
handled /api/upload. Scale concurrency via threads, not workers, until that
state is moved to Redis/SQLite.
"""
import os

bind = f"0.0.0.0:{os.environ.get('PORT', '8001')}"
workers = int(os.environ.get("GUNICORN_WORKERS", "1"))
threads = int(os.environ.get("GUNICORN_THREADS", "4"))
timeout = int(os.environ.get("GUNICORN_TIMEOUT", "120"))
worker_class = "gthread"
accesslog = "-"
errorlog = "-"
