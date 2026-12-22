"""Cria um banco SQLite local a partir do dump de exemplo.

Uso:
    DATABASE_URL=sqlite:///./sales.db python scripts/load_sqlite.py
"""

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

os.environ.setdefault("DATABASE_URL", "sqlite:///./sales.db")

from app.database import get_engine, reset_engine  # noqa: E402
from app.seed import prepare_database  # noqa: E402


def main() -> None:
    reset_engine()
    engine = get_engine()
    prepare_database(engine)
    print(f"Banco SQLite pronto em {os.environ['DATABASE_URL']}")


if __name__ == "__main__":
    main()
