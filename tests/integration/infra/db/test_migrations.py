import subprocess
import sys

from app.config import Settings


def test_migrations_match_models(settings: Settings):
    # Run in a fresh process so app imports cannot mask missing model registration.
    subprocess.run([sys.executable, "-m", "alembic", "check"], check=True)
