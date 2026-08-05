"""
__init__.py — creates and configures the Flask application.

This file is the entry point for the flask_app package. Its job is to:
  1. Load configuration (API keys from .env)
  2. Set up the database (create tables, load CSV data)
  3. Register routes (the URL paths the app responds to)
  4. Set up Socket.IO (for real-time chat)
  5. Return the configured app so app.py can run it

WHY A create_app() FUNCTION?
  Wrapping setup in a function (rather than running code at import time)
  is a common Flask pattern. It makes the app easier to test and configure.
  This pattern is called an "application factory".

# QUESTION: What does purge=True do in db.createTables(purge=True)?
#           Try changing it to False, add a row to a CSV, and restart.
#           What happens? Why?
"""

from flask import Flask
from flask_socketio import SocketIO
from dotenv import load_dotenv


socketio = SocketIO()


def create_app():
    """
    Build and return the configured Flask application.

    Returns:
        tuple: (app, socketio) — both are needed to run the server.
    """

    load_dotenv()

    app = Flask(__name__)
    app.secret_key = 'dev-key-change-for-production'

    # Set up the database
    from flask_app.utils.database import database

    db = database()

    print("Setting up database...")
    db.createTables(purge=True)

    # Make the database available through the Flask app
    app.db = db

    print("Database ready.")

    # Connect Socket.IO to the Flask app
    socketio.init_app(app)

    # Register routes and socket events
    with app.app_context():
        from flask_app import routes
        from flask_app.utils import socket_events

    # Prevent browsers from caching old versions during development
    @app.after_request
    def disable_cache(response):
        response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
        response.headers["Pragma"] = "no-cache"
        response.headers["Expires"] = "0"
        return response

    return app, socketio
