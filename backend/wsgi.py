# wsgi.py
from app import create_app
from app.api_public import warm_public_stats

app = create_app()
warm_public_stats()
