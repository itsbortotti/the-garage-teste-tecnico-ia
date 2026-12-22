"""Validação do SQL gerado pelo modelo antes da execução.

Somente leitura, uma instrução, tabelas do domínio e limite de linhas.
"""

from __future__ import annotations

import re

ALLOWED_TABLES = {"products", "customers", "sales"}

FORBIDDEN = re.compile(
    r"\b(insert|update|delete|drop|alter|create|truncate|grant|revoke|"
    r"copy|execute|call|merge|attach|detach|pragma|vacuum|into|pg_sleep|"
    r"lo_import|dblink)\b",
    re.IGNORECASE,
)

TABLE_REF = re.compile(r"\b(?:from|join)\s+([a-zA-Z_][\w]*)", re.IGNORECASE)
LIMIT_RE = re.compile(r"\blimit\s+(\d+)\b", re.IGNORECASE)


class UnsafeSQLError(ValueError):
    """SQL recusado pelas regras de segurança."""


def extract_sql(raw: str) -> str:
    """Remove cercas de markdown e texto ao redor da consulta."""
    text = raw.strip()
    fenced = re.search(r"```(?:sql)?\s*(.*?)```", text, re.IGNORECASE | re.DOTALL)
    if fenced:
        text = fenced.group(1).strip()

    # Alguns modelos prefixam "SQLQuery:".
    text = re.sub(r"^(sqlquery|sql)\s*:\s*", "", text, flags=re.IGNORECASE).strip()
    return text.rstrip(";").strip()


def referenced_tables(sql: str) -> list[str]:
    found: list[str] = []
    for match in TABLE_REF.finditer(sql):
        name = match.group(1).lower()
        if name not in found:
            found.append(name)
    return found


def validate_select(sql: str, row_limit: int) -> str:
    """Devolve um SELECT seguro ou levanta UnsafeSQLError."""
    if not sql:
        raise UnsafeSQLError("O modelo não gerou uma consulta SQL.")

    if ";" in sql:
        raise UnsafeSQLError("A consulta deve ter uma única instrução.")

    if FORBIDDEN.search(sql):
        raise UnsafeSQLError("A consulta contém operação que não é somente leitura.")

    lowered = sql.lstrip().lower()
    if not (lowered.startswith("select") or lowered.startswith("with")):
        raise UnsafeSQLError("Somente consultas SELECT são permitidas.")

    if lowered.startswith("with") and "select" not in lowered:
        raise UnsafeSQLError("CTE sem SELECT não é permitida.")

    tables = referenced_tables(sql)
    if not tables:
        raise UnsafeSQLError("A consulta precisa ler ao menos uma tabela do domínio.")

    unknown = [table for table in tables if table not in ALLOWED_TABLES]
    if unknown:
        raise UnsafeSQLError(
            "A consulta referencia tabelas fora do domínio: " + ", ".join(unknown)
        )

    limit_match = LIMIT_RE.search(sql)
    if limit_match:
        current = int(limit_match.group(1))
        if current > row_limit:
            sql = LIMIT_RE.sub(f"LIMIT {row_limit}", sql, count=1)
    else:
        sql = f"{sql} LIMIT {row_limit}"

    return sql
