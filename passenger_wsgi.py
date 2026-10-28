"""Entry point for cPanel/Phusion Passenger.

Passenger specifically looks for a file named passenger_wsgi.py at the
application root, exposing a WSGI callable named `application`. This is a
thin adapter over the real app factory in wsgi.py/app.py so the same
create_app() is used across every deployment target (gunicorn, Passenger).
"""
from app import create_app

application = create_app()
