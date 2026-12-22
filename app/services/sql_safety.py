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
    # Um UNION pode começar com "(" quando cada SELECT está entre parênteses.
    candidate = lowered.lstrip("(").lstrip()
    if not (candidate.startswith("select") or lowered.startswith("with")):
        raise UnsafeSQLError("Somente consultas SELECT são permitidas.")

    if lowered.startswith("with") and "select" not in lowered:
        raise UnsafeSQLError("CTE sem SELECT não é permitida.")

    tables = referenced_tables(sql)
    if not tables:
        raise UnsafeSQLError("A consulta precisa ler ao menos uma tabela do domínio.")

    cte_names = _cte_names(sql)
    unknown = [
        table for table in tables
        if table not in ALLOWED_TABLES and table not in cte_names
    ]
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


CTE_NAME = re.compile(
    r"(?:\bwith\b|,)\s+([a-zA-Z_][\w]*)\s+as\s*\(",
    re.IGNORECASE,
)
UNION_SPLIT = re.compile(r"\bunion(?:\s+all)?\b", re.IGNORECASE)


def _cte_names(sql: str) -> set[str]:
    if not sql.lstrip().lower().startswith("with"):
        return set()
    return {match.group(1).lower() for match in CTE_NAME.finditer(sql)}


def prepare_sqlite_sql(sql: str) -> str:
    """Coloca em subconsulta o lado do UNION que tem ORDER BY ou LIMIT.

    O SQLite não aceita ORDER BY nem LIMIT antes de UNION. O último SELECT
    só é envolvido quando o LIMIT dele pertence àquele lado, e não ao
    resultado inteiro.
    """
    branches = _split_unions(sql)
    if len(branches) < 2:
        return sql

    earlier_has_limit = False
    pieces: list[str] = []
    for index, (branch, connector) in enumerate(branches):
        raw = branch.strip()
        piece = _unwrap(raw)
        is_last = index == len(branches) - 1
        wrap = _should_wrap_union_branch(
            piece,
            is_last=is_last,
            was_wrapped=_is_wrapped(raw),
            earlier_has_limit=earlier_has_limit,
        )
        if not is_last and _has_order_or_limit(piece):
            earlier_has_limit = True
        if wrap:
            piece = f"SELECT * FROM ({piece})"
        pieces.append(piece)
        if connector:
            pieces.append(connector)
    return " ".join(pieces)


def _should_wrap_union_branch(
    piece: str,
    is_last: bool,
    was_wrapped: bool,
    earlier_has_limit: bool,
) -> bool:
    if piece.lower().startswith("select * from ("):
        return False
    if not _has_order_or_limit(piece):
        return False
    if not is_last:
        return True
    return (was_wrapped or earlier_has_limit) and _has_order_by(piece)


def _has_order_by(sql: str) -> bool:
    return bool(re.search(r"\border\s+by\b", sql, re.IGNORECASE))


def _unwrap(sql: str) -> str:
    text = sql.strip()
    if text.startswith("(") and text.endswith(")"):
        return text[1:-1].strip()
    return text


def _has_order_or_limit(sql: str) -> bool:
    return bool(re.search(r"\b(order\s+by|limit)\b", sql, re.IGNORECASE))


def _is_wrapped(sql: str) -> bool:
    return sql.startswith("(") and sql.endswith(")")


def _split_unions(sql: str) -> list[tuple[str, str]]:
    """Separa os SELECTs de um UNION, ignorando texto dentro de aspas ou parênteses."""
    parts: list[tuple[str, str]] = []
    start = 0
    depth = 0
    quote = ""
    index = 0
    while index < len(sql):
        char = sql[index]
        if quote:
            if char == quote:
                quote = ""
            index += 1
            continue
        if char in ("'", '"'):
            quote = char
            index += 1
            continue
        if char == "(":
            depth += 1
            index += 1
            continue
        if char == ")":
            depth = max(0, depth - 1)
            index += 1
            continue
        if depth == 0:
            match = UNION_SPLIT.match(sql, index)
            if match and (index == 0 or not sql[index - 1].isalnum()):
                parts.append((sql[start:index], match.group(0)))
                index = match.end()
                start = index
                continue
        index += 1
    parts.append((sql[start:], ""))
    return parts
