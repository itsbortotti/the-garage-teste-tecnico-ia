"""Carrega os dados do script original quando o banco ainda está vazio."""

import re
from pathlib import Path

from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine

from app.models import Base

DUMP_PATH = Path(__file__).resolve().parent.parent / "db" / "script_dump_banco.sql"

INSERT_PATTERN = re.compile(
    r"INSERT INTO\s+(products|customers|sales)\s*\(([^)]+)\)\s*VALUES\s*\((.+)\);",
    re.IGNORECASE,
)


def database_has_sales(engine: Engine) -> bool:
    tables = inspect(engine).get_table_names()
    if "sales" not in tables:
        return False

    with engine.connect() as connection:
        count = connection.execute(text("SELECT COUNT(*) FROM sales")).scalar()
    return count > 0


def prepare_database(engine: Engine) -> None:
    """Cria e popula o banco só quando ele ainda não tem vendas."""
    is_sqlite = engine.dialect.name == "sqlite"

    if is_sqlite:
        Base.metadata.create_all(engine)

    if database_has_sales(engine):
        return

    tables = set(inspect(engine).get_table_names())
    required_tables = {"products", "customers", "sales"}
    if not required_tables.issubset(tables):
        raise RuntimeError(
            "Tabelas products, customers e sales não encontradas. "
            "Aplique db/script_dump_banco.sql no PostgreSQL antes de subir a API."
        )

    load_dump_inserts(engine)


def load_dump_inserts(engine: Engine) -> None:
    """Executa só os INSERT do arquivo, na mesma ordem."""
    sql_text = DUMP_PATH.read_text(encoding="utf-8")
    statements = [match.group(0) for match in INSERT_PATTERN.finditer(sql_text)]

    if not statements:
        raise RuntimeError(f"Nenhum INSERT encontrado em {DUMP_PATH}")

    with engine.begin() as connection:
        for statement in statements:
            connection.execute(text(statement))
