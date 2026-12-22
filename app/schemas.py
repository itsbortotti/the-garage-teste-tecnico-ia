"""Contratos de resposta da API."""

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field


class TopProductItem(BaseModel):
    rank: int
    product_id: int
    sku: str
    name: str
    category: str | None
    quantity_sold: int
    revenue: Decimal


class TopProductsResponse(BaseModel):
    reference_date: datetime
    period_start: datetime
    period_end: datetime
    period_days: int = 30
    ranking_metric: str = "quantity"
    products: list[TopProductItem]


class InsightEvidence(BaseModel):
    reference_date: datetime | None = None
    sql: str | None = None
    row_count: int = 0
    rows: list[dict] = Field(default_factory=list)
    tables: list[str] = Field(default_factory=list)


class SalesInsightResponse(BaseModel):
    question: str
    answer: str
    refused: bool
    refusal_reason: str | None = None
    evidence: InsightEvidence
    llm_provider: str
