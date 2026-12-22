"""Consultas analíticas feitas com SQLAlchemy, sem LLM."""

from decimal import Decimal

from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.models import Product, Sale
from app.schemas import TopProductItem, TopProductsResponse
from app.services.period import LAST_MONTH_DAYS, last_month_bounds, resolve_reference_date


def top_products_last_month(session: Session, limit: int = 5) -> TopProductsResponse:
    """Os N produtos com maior quantidade vendida no último mês.

    Empate em quantidade é desempatado pela receita e, depois, pelo id.
    """
    reference = resolve_reference_date(session)
    start, end = last_month_bounds(reference)

    quantity_sold = func.coalesce(func.sum(Sale.quantity), 0).label("quantity_sold")
    revenue = func.coalesce(func.sum(Sale.total_amount), 0).label("revenue")

    stmt = (
        select(
            Product.id,
            Product.sku,
            Product.name,
            Product.category,
            quantity_sold,
            revenue,
        )
        .join(Sale, Sale.product_id == Product.id)
        .where(Sale.sale_date >= start, Sale.sale_date <= end)
        .group_by(Product.id, Product.sku, Product.name, Product.category)
        .order_by(desc(quantity_sold), desc(revenue), Product.id)
        .limit(limit)
    )

    rows = session.execute(stmt).all()
    products = [
        TopProductItem(
            rank=index,
            product_id=row.id,
            sku=row.sku,
            name=row.name,
            category=row.category,
            quantity_sold=int(row.quantity_sold),
            revenue=Decimal(row.revenue).quantize(Decimal("0.01")),
        )
        for index, row in enumerate(rows, start=1)
    ]

    return TopProductsResponse(
        reference_date=reference,
        period_start=start,
        period_end=end,
        period_days=LAST_MONTH_DAYS,
        ranking_metric="quantity",
        products=products,
    )
