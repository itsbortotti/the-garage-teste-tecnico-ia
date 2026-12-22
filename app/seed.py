"""Carga do script original em SQLite e verificação de banco vazio.

O dump usa SERIAL e sintaxe PostgreSQL. No SQLite as tabelas são criadas
pelos modelos SQLAlchemy e os INSERT do script são reaplicados.
"""

from __future__ import annotations

import re
from pathlib import Path

from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.models import Base

DUMP_PATH = Path(__file__).resolve().parent.parent / "db" / "script_dump_banco.sql"

_INSERT_RE = re.compile(
    r"INSERT INTO\s+(products|customers|sales)\s*\(([^)]+)\)\s*VALUES\s*\((.+)\);",
    re.IGNORECASE,
)


def dump_path() -> Path:
    return DUMP_PATH


def database_has_sales(engine: Engine) -> bool:
    inspector = inspect(engine)
    if "sales" not in inspector.get_table_names():
        return False
    with engine.connect() as connection:
        count = connection.execute(text("SELECT COUNT(*) FROM sales")).scalar()
    return bool(count)


def prepare_database(engine: Engine) -> None:
    """Garante schema e dados quando o banco ainda está vazio.

    No PostgreSQL o script oficial deve ter sido aplicado antes (docker-compose
    ou psql). Se as tabelas existirem e sales estiver vazia, os INSERT do dump
    são carregados. No SQLite o schema é criado pelos modelos.
    """
    dialect = engine.dialect.name
    if dialect == "sqlite":
        Base.metadata.create_all(engine)

    if database_has_sales(engine):
        return

    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    if not {"products", "customers", "sales"}.issubset(tables):
        if dialect == "sqlite":
            Base.metadata.create_all(engine)
        else:
            raise RuntimeError(
                "Tabelas products/customers/sales não encontradas. "
                "Aplique db/script_dump_banco.sql no PostgreSQL antes de subir a API."
            )

    load_dump_inserts(engine)


def load_dump_inserts(engine: Engine) -> None:
    """Executa apenas os INSERT do dump, na ordem do arquivo."""
    sql_text = DUMP_PATH.read_text(encoding="utf-8")
    statements = [match.group(0) for match in _INSERT_RE.finditer(sql_text)]
    if not statements:
        raise RuntimeError(f"Nenhum INSERT encontrado em {DUMP_PATH}")

    with engine.begin() as connection:
        for statement in statements:
            connection.execute(text(statement))


def count_rows(session: Session) -> dict[str, int]:
    return {
        "products": session.execute(text("SELECT COUNT(*) FROM products")).scalar() or 0,
        "customers": session.execute(text("SELECT COUNT(*) FROM customers")).scalar() or 0,
        "sales": session.execute(text("SELECT COUNT(*) FROM sales")).scalar() or 0,
    }
