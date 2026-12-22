"""Ponto de entrada da API FastAPI."""

from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.database import get_engine
from app.routers.sales_insights import router as sales_insights_router
from app.routers.top_products import router as top_products_router
from app.seed import prepare_database


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # SQLite local e bancos vazios recebem o dump. PostgreSQL já populado só é conferido.
    prepare_database(get_engine())
    yield


app = FastAPI(
    title="API de insights de vendas",
    description=(
        "Consulta dados de vendas e responde perguntas em linguagem natural "
        "com recuperação obrigatória no banco."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

app.include_router(top_products_router)
app.include_router(sales_insights_router)


@app.get("/health")
def health() -> dict[str, str]:
    """Verificação simples de disponibilidade."""
    return {"status": "ok"}
