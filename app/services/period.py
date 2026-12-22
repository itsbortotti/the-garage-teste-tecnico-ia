"""Janelas de tempo relativas à data de referência das vendas.

Os dados de exemplo terminam em 2025-03-02. Usar o relógio atual faria
"última semana" e "último mês" voltarem vazios. Por isso a referência padrão
é a sale_date mais recente, e REFERENCE_DATE permite fixar outra data.
"""

from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import Sale

LAST_WEEK_DAYS = 7
LAST_MONTH_DAYS = 30


def parse_reference_date(value: str) -> datetime:
    """Aceita data (YYYY-MM-DD) ou data e hora ISO-8601."""
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1]
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError as exc:
        raise ValueError(
            "REFERENCE_DATE inválida. Use YYYY-MM-DD ou YYYY-MM-DDTHH:MM:SS."
        ) from exc
    if parsed.tzinfo is not None:
        parsed = parsed.replace(tzinfo=None)
    return parsed


def latest_sale_date(session: Session) -> datetime | None:
    return session.scalar(select(func.max(Sale.sale_date)))


def resolve_reference_date(session: Session) -> datetime:
    """Data âncora dos períodos relativos.

    Ordem: REFERENCE_DATE, depois MAX(sale_date), depois o instante atual
    se a tabela estiver vazia.
    """
    configured = get_settings().reference_date.strip()
    if configured:
        return parse_reference_date(configured)

    latest = latest_sale_date(session)
    if latest is not None:
        return latest
    return datetime.now().replace(microsecond=0)


def period_bounds(reference: datetime, days: int) -> tuple[datetime, datetime]:
    """Intervalo fechado [referência - days, referência]."""
    return reference - timedelta(days=days), reference


def last_week_bounds(reference: datetime) -> tuple[datetime, datetime]:
    return period_bounds(reference, LAST_WEEK_DAYS)


def last_month_bounds(reference: datetime) -> tuple[datetime, datetime]:
    return period_bounds(reference, LAST_MONTH_DAYS)
