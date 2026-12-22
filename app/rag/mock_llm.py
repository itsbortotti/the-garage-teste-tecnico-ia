"""Modelo simulado para rodar a API sem chave de LLM.

Ele segue o mesmo caminho de um modelo real:
1. transforma a pergunta em SQL;
2. a consulta roda no banco;
3. a resposta é montada só com as linhas devolvidas.
"""

import json
import re
import unicodedata

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult


class MockSalesChatModel(BaseChatModel):
    """Responde as perguntas comuns do teste com regras simples."""

    @property
    def _llm_type(self) -> str:
        return "mock-sales"

    def _generate(self, messages, stop=None, run_manager=None, **kwargs) -> ChatResult:
        prompt = "\n".join(str(message.content) for message in messages)

        if "TAREFA: gerar_sql" in prompt:
            content = build_sql(prompt)
        elif "TAREFA: responder" in prompt:
            content = build_answer(prompt)
        else:
            content = "Não foi possível processar a solicitação sem o contexto do banco."

        message = AIMessage(content=content)
        return ChatResult(generations=[ChatGeneration(message=message)])


def read_field(prompt: str, label: str) -> str:
    """Lê o valor que vem depois de um rótulo, como 'Pergunta: ...'."""
    match = re.search(rf"{label}:\s*(.*)", prompt)
    if not match:
        return ""
    return match.group(1).strip()


def without_accents(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(char for char in decomposed if not unicodedata.combining(char)).lower()


def period_filter(prompt: str, question: str) -> str:
    """Monta o filtro de data quando a pergunta fala em semana ou mês."""
    reference = read_field(prompt, "Data de referência") or "2025-03-02 10:00:00"
    question = without_accents(question)

    if "semana" in question:
        start = read_field(prompt, "Início da última semana")
    elif "mes" in question:
        start = read_field(prompt, "Início do último mês")
    else:
        return ""

    if not start:
        return ""
    return f" WHERE s.sale_date >= '{start}' AND s.sale_date <= '{reference}'"


def build_sql(prompt: str) -> str:
    question = read_field(prompt, "Pergunta")
    question_simple = without_accents(question)
    date_filter = period_filter(prompt, question)

    if "cliente" in question_simple:
        return (
            "SELECT c.name AS customer_name, SUM(s.quantity) AS quantity_sold, "
            "SUM(s.total_amount) AS revenue "
            "FROM sales s JOIN customers c ON c.id = s.customer_id"
            f"{date_filter} "
            "GROUP BY c.id, c.name "
            "ORDER BY quantity_sold DESC, revenue DESC"
        )

    if "categoria" in question_simple:
        return (
            "SELECT p.category, SUM(s.quantity) AS quantity_sold, "
            "SUM(s.total_amount) AS revenue "
            "FROM sales s JOIN products p ON p.id = s.product_id"
            f"{date_filter} "
            "GROUP BY p.category "
            "ORDER BY quantity_sold DESC, revenue DESC"
        )

    if any(word in question_simple for word in ("faturamento", "receita", "revenue")):
        return (
            "SELECT SUM(s.total_amount) AS revenue, SUM(s.quantity) AS quantity_sold, "
            "COUNT(*) AS sales_count FROM sales s"
            f"{date_filter}"
        )

    if any(word in question_simple for word in ("quantas vendas", "quantidade de vendas", "total de vendas")):
        return f"SELECT COUNT(*) AS sales_count FROM sales s{date_filter}"

    # Caso mais comum: ranking de produtos pela quantidade vendida.
    return (
        "SELECT p.name AS product_name, p.sku, SUM(s.quantity) AS quantity_sold, "
        "SUM(s.total_amount) AS revenue "
        "FROM sales s JOIN products p ON p.id = s.product_id"
        f"{date_filter} "
        "GROUP BY p.id, p.name, p.sku "
        "ORDER BY quantity_sold DESC, revenue DESC"
    )


def build_answer(prompt: str) -> str:
    question = read_field(prompt, "Pergunta")
    match = re.search(r"Resultado JSON:\s*(\[.*\])", prompt, re.DOTALL)

    rows = []
    if match:
        try:
            rows = json.loads(match.group(1))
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

    if "revenue" in first:
        count = first.get("sales_count", first.get("quantity_sold"))
        return (
            f"Com base nas vendas consultadas, a receita no recorte pedido é {first.get('revenue')} "
            f"em {count} registros."
        )

    if "sales_count" in first:
        return f"Com base nas vendas consultadas, há {first['sales_count']} vendas no recorte pedido."

    return f"Com base nos dados consultados para '{question}': {json.dumps(rows, ensure_ascii=False)}"
