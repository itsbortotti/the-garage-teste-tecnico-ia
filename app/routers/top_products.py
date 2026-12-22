"""Endpoint dos produtos mais vendidos no último mês."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas import TopProductsResponse
from app.services.analytics import top_products_last_month

router = APIRouter(tags=["produtos"])


@router.get("/top-products", response_model=TopProductsResponse)
def get_top_products(session: Session = Depends(get_db)) -> TopProductsResponse:
    """Retorna os 5 produtos mais vendidos no último mês.

    O "último mês" são os 30 dias até a data de referência
    (REFERENCE_DATE ou a venda mais recente).
    """
    return top_products_last_month(session, limit=5)
