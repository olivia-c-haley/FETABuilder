"""
Entry point for the FETABuilder wizard.

The wizard's Flask app and all its routes live in builder_app.py; this file
just exists so `python app.py` works as the documented, conventional way
to start it (matching the run instructions generated apps give users, e.g.
`python flask_render.py`).
"""
from builder_app import app  # noqa: F401
import builder_app

if __name__ == "__main__":
    builder_app.main()
