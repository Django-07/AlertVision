"""Compatibility alias. Normal startup is now python app.py."""
from app import app
from application import serve_application

if __name__ == "__main__":
    serve_application(app)
