"""Cadeia LangChain de text-to-SQL com resposta ancorada no resultado.

O modelo não recebe liberdade para responder de memória: primeiro a pergunta
vira SQL, o SQL é validado e executado, e só então o modelo redige a resposta
usando exclusivamente as linhas devolvidas.
"""

from __future__ import annotations

import json
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import get_settings
from app.rag.schema import describe_schema
from app.schemas import InsightEvidence, SalesInsightResponse
from app.services.guardrails import validate_question
from app.services.period import last_month_bounds, last_week_bounds, resolve_reference_date
from app.services.sql_safety import UnsafeSQLError, extract_sql, referenced_tables, validate_select

SQL_PROMPT = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "Você gera SQL somente leitura para um banco de vendas. "
            "Responda apenas com a consulta, sem markdown e sem explicação. "
            "Use somente as tabelas products, customers e sales. "
            "Não use NOW(), CURRENT_DATE nem CURRENT_TIMESTAMP. "
            "Para períodos relativos, use exatamente as datas informadas no contexto.",
        ),
        (
            "human",
            "TAREFA: gerar_sql\n"
            "Dialeto: {dialect}\n"
            "Data de referência: {reference_date}\n"
            "Início da última semana: {week_start}\n"
            "Início do último mês: {month_start}\n"
            "Fim dos períodos: {reference_date}\n"
            "Schema:\n{schema}\n\n"
            "Pergunta: {question}\n"
            "SQL:",
        ),
    ]
)

ANSWER_PROMPT = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "Você responde em português, de forma objetiva. "
            "Use somente o resultado SQL fornecido. "
            "Não invente números, nomes ou períodos. "
            "Se o resultado estiver vazio ou não sustentar a resposta, diga isso claramente "
            "e não complete com conhecimento externo.",
        ),
        (
            "human",
            "TAREFA: responder\n"
            "Pergunta: {question}\n"
            "Data de referência: {reference_date}\n"
            "SQL executado: {sql}\n"
            "Quantidade de linhas: {row_count}\n"
            "Resultado JSON: {rows_json}\n"
            "Resposta:",
        ),
    ]
)


def answer_question(
    session: Session,
    llm: BaseChatModel,
    question: str,
) -> SalesInsightResponse:
    settings = get_settings()
    provider = settings.llm_provider.strip().lower()

    guard = validate_question(question, max_length=settings.question_max_length)
    if not guard.allowed:
        return _refusal(question, guard.reason or "Pergunta recusada.", provider)

    reference = resolve_reference_date(session)
    week_start, _ = last_week_bounds(reference)
    month_start, _ = last_month_bounds(reference)
    engine = session.get_bind()
    schema = describe_schema(engine)
    dialect = engine.dialect.name

    sql_chain = SQL_PROMPT | llm | StrOutputParser()
    raw_sql = sql_chain.invoke(
        {
            "dialect": dialect,
            "reference_date": _fmt(reference),
            "week_start": _fmt(week_start),
            "month_start": _fmt(month_start),
            "schema": schema,
            "question": question.strip(),
        }
    )

    try:
        sql = validate_select(extract_sql(raw_sql), settings.sql_row_limit)
    except UnsafeSQLError as exc:
        return _refusal(
            question,
            f"A consulta gerada foi recusada: {exc}",
            provider,
            reference=reference,
            sql=extract_sql(raw_sql) or None,
        )

    try:
        rows = _execute(session, sql)
    except Exception as exc:  # noqa: BLE001 - a falha vira recusa auditável
        return _refusal(
            question,
            f"Não foi possível executar a consulta no banco: {exc}",
            provider,
            reference=reference,
            sql=sql,
            tables=referenced_tables(sql),
        )

    evidence = InsightEvidence(
        reference_date=reference,
        sql=sql,
        row_count=len(rows),
        rows=rows,
        tables=referenced_tables(sql),
    )

    if not rows:
        return SalesInsightResponse(
            question=question.strip(),
            answer=(
                "Não há dados no banco que sustentem uma resposta para essa pergunta "
                "no período consultado."
            ),
            refused=True,
            refusal_reason="A consulta não retornou linhas.",
            evidence=evidence,
            llm_provider=provider,
        )

    answer_chain = ANSWER_PROMPT | llm | StrOutputParser()
    answer = answer_chain.invoke(
        {
            "question": question.strip(),
            "reference_date": _fmt(reference),
            "sql": sql,
            "row_count": len(rows),
            "rows_json": json.dumps(rows, ensure_ascii=False),
        }
    ).strip()

    if not answer:
        answer = "Os dados foram consultados, mas o modelo não produziu uma resposta."

    return SalesInsightResponse(
        question=question.strip(),
        answer=answer,
        refused=False,
        refusal_reason=None,
        evidence=evidence,
        llm_provider=provider,
    )


def _execute(session: Session, sql: str) -> list[dict[str, Any]]:
    result = session.execute(text(sql))
    rows = []
    for mapping in result.mappings():
        rows.append({key: _jsonable(value) for key, value in mapping.items()})
    return rows


def _jsonable(value: Any) -> Any:
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, datetime):
        return value.isoformat(sep=" ")
    if isinstance(value, date):
        return value.isoformat()
    return value


def _fmt(value: datetime) -> str:
    return value.isoformat(sep=" ")


def _refusal(
    question: str,
    reason: str,
    provider: str,
    reference: datetime | None = None,
    sql: str | None = None,
    tables: list[str] | None = None,
) -> SalesInsightResponse:
    return SalesInsightResponse(
        question=(question or "").strip(),
        answer=reason,
        refused=True,
        refusal_reason=reason,
        evidence=InsightEvidence(
            reference_date=reference,
            sql=sql,
            row_count=0,
            rows=[],
            tables=tables or [],
        ),
        llm_provider=provider,
    )
