"""LLM local para desenvolvimento e testes sem chave paga.

O mock ainda passa pelo mesmo pipeline: gera SQL, a consulta roda no banco
e a resposta é montada só com as linhas devolvidas.
"""

from __future__ import annotations

import json
import re
from typing import Any

from langchain_core.callbacks import CallbackManagerForLLMRun
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult


class MockSalesChatModel(BaseChatModel):
    """Modelo determinístico que cobre as perguntas típicas do teste."""

    @property
    def _llm_type(self) -> str:
        return "mock-sales"

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        prompt = "\n".join(_message_text(message) for message in messages)
        if "TAREFA: gerar_sql" in prompt:
            content = _sql_for_prompt(prompt)
        elif "TAREFA: responder" in prompt:
            content = _answer_for_prompt(prompt)
        else:
            content = "Não foi possível processar a solicitação sem o contexto do banco."
        return ChatResult(generations=[ChatGeneration(message=AIMessage(content=content))])


def _message_text(message: BaseMessage) -> str:
    content = message.content
    if isinstance(content, str):
        return content
    return str(content)


def _field(prompt: str, label: str) -> str:
    match = re.search(rf"{label}:\s*(.*)", prompt)
    return match.group(1).strip() if match else ""


def _sql_for_prompt(prompt: str) -> str:
    question = _field(prompt, "Pergunta").lower()
    reference = _field(prompt, "Data de referencia") or _field(prompt, "Data de referência")
    if not reference:
        reference = "2025-03-02 10:00:00"

    week_start = _shift(prompt, "Inicio da ultima semana", "Início da última semana")
    month_start = _shift(prompt, "Inicio do ultimo mes", "Início do último mês")

    if "semana" in question:
        start, end = week_start, reference
    elif "mes" in question or "mês" in question:
        start, end = month_start, reference
    else:
        start, end = None, None

    date_filter = ""
    if start and end:
        date_filter = f" WHERE s.sale_date >= '{start}' AND s.sale_date <= '{end}'"

    if "cliente" in question:
        return (
            "SELECT c.name AS customer_name, SUM(s.quantity) AS quantity_sold, "
            "SUM(s.total_amount) AS revenue "
            "FROM sales s JOIN customers c ON c.id = s.customer_id"
            f"{date_filter} "
            "GROUP BY c.id, c.name "
            "ORDER BY quantity_sold DESC, revenue DESC"
        )

    if "categoria" in question:
        return (
            "SELECT p.category, SUM(s.quantity) AS quantity_sold, "
            "SUM(s.total_amount) AS revenue "
            "FROM sales s JOIN products p ON p.id = s.product_id"
            f"{date_filter} "
            "GROUP BY p.category "
            "ORDER BY quantity_sold DESC, revenue DESC"
        )

    if any(term in question for term in ("faturamento", "receita", "revenue")):
        where = date_filter.replace(" WHERE ", " WHERE ") if date_filter else ""
        return (
            "SELECT SUM(s.total_amount) AS revenue, SUM(s.quantity) AS quantity_sold, "
            "COUNT(*) AS sales_count FROM sales s"
            f"{where}"
        )

    if any(term in question for term in ("quantas vendas", "quantidade de vendas", "total de vendas")):
        return f"SELECT COUNT(*) AS sales_count FROM sales s{date_filter}"

    # Padrão: ranking de produtos por quantidade vendida.
    return (
        "SELECT p.name AS product_name, p.sku, SUM(s.quantity) AS quantity_sold, "
        "SUM(s.total_amount) AS revenue "
        "FROM sales s JOIN products p ON p.id = s.product_id"
        f"{date_filter} "
        "GROUP BY p.id, p.name, p.sku "
        "ORDER BY quantity_sold DESC, revenue DESC"
    )


def _shift(prompt: str, *labels: str) -> str:
    for label in labels:
        value = _field(prompt, label)
        if value:
            return value
    return ""


def _answer_for_prompt(prompt: str) -> str:
    question = _field(prompt, "Pergunta")
    result_match = re.search(r"Resultado JSON:\s*(\[.*\])", prompt, re.DOTALL)
    rows: list[dict] = []
    if result_match:
        try:
            rows = json.loads(result_match.group(1))
        except json.JSONDecodeError:
            rows = []

    if not rows:
        return (
            "Não há dados no banco que sustentem uma resposta para essa pergunta "
            "no período consultado."
        )

    first = rows[0]
    if "product_name" in first:
        return (
            f"Com base nas vendas consultadas, o destaque é {first['product_name']} "
            f"com {first.get('quantity_sold')} unidades."
        )
    if "customer_name" in first:
        return (
            f"Com base nas vendas consultadas, o cliente em destaque é {first['customer_name']} "
            f"com {first.get('quantity_sold')} unidades."
        )
    if "category" in first:
        return (
            f"Com base nas vendas consultadas, a categoria em destaque é {first['category']} "
            f"com {first.get('quantity_sold')} unidades."
        )
    if "revenue" in first and "product_name" not in first:
        return (
            f"Com base nas vendas consultadas, a receita no recorte pedido é {first.get('revenue')} "
            f"em {first.get('sales_count', first.get('quantity_sold'))} registros."
        )
    if "sales_count" in first:
        return f"Com base nas vendas consultadas, há {first['sales_count']} vendas no recorte pedido."

    return f"Com base nos dados consultados para '{question}': {json.dumps(rows, ensure_ascii=False)}"
