"""Ponto de entrada da API FastAPI."""

from fastapi import FastAPI

app = FastAPI(
    title="API de insights de vendas",
    description=(
        "Consulta dados de vendas e responde perguntas em linguagem natural "
        "com recuperação obrigatória no banco."
    ),
    version="1.0.0",
)


@app.get("/health")
def health() -> dict[str, str]:
    """Verificação simples de disponibilidade."""
    return {"status": "ok"}
