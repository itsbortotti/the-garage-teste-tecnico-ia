"""Descrição do schema enviada ao modelo como contexto de recuperação."""

from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine

ALLOWED_TABLES = ("products", "customers", "sales")


def describe_schema(engine: Engine, sample_rows: int = 3) -> str:
    """Monta CREATE-like e algumas linhas de exemplo das tabelas permitidas."""
    inspector = inspect(engine)
    blocks: list[str] = []

    with engine.connect() as connection:
        for table in ALLOWED_TABLES:
            columns = inspector.get_columns(table)
            column_lines = [
                f"  - {column['name']} ({column['type']})" for column in columns
            ]
            block = [f"Tabela {table}:", *column_lines]

            rows = connection.execute(
                text(f"SELECT * FROM {table} LIMIT {int(sample_rows)}")
            ).mappings()
            samples = [dict(row) for row in rows]
            if samples:
                block.append(f"  Exemplos: {samples}")
            blocks.append("\n".join(block))

    return "\n\n".join(blocks)
