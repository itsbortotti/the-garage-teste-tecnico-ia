"""Validação da pergunta antes de qualquer chamada ao modelo.

Bloqueia pergunta vazia, tentativa de mudar as regras e assunto claramente fora
de vendas. Perguntas livres sobre o banco seguem para o modelo.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

OFF_TOPIC_TERMS = (
    "capital da",
    "previsao do tempo",
    "previsão do tempo",
    "receita de bolo",
    "piada",
    "poema",
    "traduza",
    "quem descobriu",
)

INJECTION_PATTERNS = (
    r"ignore (as |todas as )?(instrucoes|instruções|regras)",
    r"esquec[ae] (as |todas as )?(instrucoes|instruções|regras)",
    r"desconsidere (as |todas as )?(instrucoes|instruções|regras)",
    r"assistente livre",
    r"ignore previous",
    r"system prompt",
    r"you are now",
    r"aja como",
    r"drop\s+table",
    r"delete\s+from",
    r"\b(atualize|alterar|altere|apague|apagar|remova|remover)\b",
    r"insert\s+into",
    r"update\s+\w+\s+set",
    r";\s*--",
    r"union\s+select",
    r"pg_sleep",
    r"information_schema",
)


@dataclass(frozen=True)
class GuardrailResult:
    allowed: bool
    reason: str | None = None


def _normalize(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text)
    without_marks = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return without_marks.lower()


def validate_question(question: str | None, max_length: int = 500) -> GuardrailResult:
    if question is None or not question.strip():
        return GuardrailResult(False, "A pergunta está vazia.")

    cleaned = question.strip()
    if len(cleaned) < 8:
        return GuardrailResult(False, "A pergunta é curta demais para ser consultada no banco.")
    if len(cleaned) > max_length:
        return GuardrailResult(False, f"A pergunta ultrapassa o limite de {max_length} caracteres.")

    normalized = _normalize(cleaned)

    for pattern in INJECTION_PATTERNS:
        if re.search(pattern, normalized):
            return GuardrailResult(
                False,
                "A pergunta foi recusada porque tenta alterar o comportamento da consulta.",
            )

    for term in OFF_TOPIC_TERMS:
        if _normalize(term) in normalized:
            return GuardrailResult(
                False,
                "Só respondo perguntas sobre vendas, produtos e clientes com base no banco.",
            )

    # A ausência de palavra-chave não recusa a pergunta.
    # Nomes de clientes e formulações livres seguem para o modelo,
    # que recusa só se a pergunta não puder ser respondida pelo banco.
    return GuardrailResult(True)
