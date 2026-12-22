"""Endpoint de perguntas em linguagem natural sobre as vendas."""

from fastapi import APIRouter, Depends, HTTPException, Query
from langchain_core.language_models.chat_models import BaseChatModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.rag.chain import answer_question
from app.rag.llm import LLMConfigurationError, get_llm
from app.schemas import SalesInsightResponse

router = APIRouter(tags=["insights"])


@router.get("/sales-insights", response_model=SalesInsightResponse)
def get_sales_insights(
    question: str = Query(..., min_length=1, description="Pergunta em linguagem natural"),
    session: Session = Depends(get_db),
    llm: BaseChatModel = Depends(get_llm),
) -> SalesInsightResponse:
    """Responde a pergunta somente depois de consultar o banco.

    Perguntas fora do domínio, ou sem dados que sustentem a resposta,
    voltam com refused=true e a evidência disponível.
    """
    try:
        return answer_question(session, llm, question)
    except LLMConfigurationError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
