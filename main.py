"""Kept so that `uvicorn main:app` still works. The usual way is `python -m tuiyanju serve`."""

from pathlib import Path

from tuiyanju.server import create_app

app = create_app(folder=Path("sessions"))
