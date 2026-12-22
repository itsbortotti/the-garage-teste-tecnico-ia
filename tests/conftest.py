"""Fixtures: SQLite temporário com o dump e LLM substituível."""

from __future__ import annotations

import os
from collections.abc import Generator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from langchain_core.callbacks import CallbackManagerForLLMRun
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult

# Precisa existir antes de importar a aplicação.
os.environ["LLM_PROVIDER"] = "mock"
os.environ.setdefault("DATABASE_URL", "sqlite:///./test_sales.db")


class ScriptedChatModel(BaseChatModel):
    """Devolve SQL e resposta fixos, para o teste não depender de um provedor externo."""

    sql: str = "SELECT p.name AS product_name, SUM(s.quantity) AS quantity_sold FROM sales s JOIN products p ON p.id = s.product_id GROUP BY p.id, p.name ORDER BY quantity_sold DESC"
    answer: str = "Resposta montada a partir do resultado da consulta."
    calls: list[str] = []

    @property
    def _llm_type(self) -> str:
        return "scripted"

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        prompt = "\n".join(
            message.content if isinstance(message.content, str) else str(message.content)
            for message in messages
        )
        self.calls.append(prompt)
        if "TAREFA: gerar_sql" in prompt:
            content = self.sql
        elif "TAREFA: responder" in prompt:
            content = self.answer
        else:
            content = self.answer
        return ChatResult(generations=[ChatGeneration(message=AIMessage(content=content))])


@pytest.fixture()
def sqlite_url(tmp_path) -> str:
    return f"sqlite:///{tmp_path / 'sales.db'}"


@pytest.fixture()
def client(sqlite_url, monkeypatch) -> Generator[TestClient, None, None]:
    monkeypatch.setenv("DATABASE_URL", sqlite_url)
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    monkeypatch.delenv("REFERENCE_DATE", raising=False)

    from app.config import get_settings
    from app.database import reset_engine

    get_settings.cache_clear()
    reset_engine()

    from app.main import app
    from app.rag.llm import get_llm
    from app.rag.mock_llm import MockSalesChatModel

    app.dependency_overrides[get_llm] = lambda: MockSalesChatModel()

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()
    reset_engine()
    get_settings.cache_clear()


@pytest.fixture()
def scripted_client(client) -> Generator[tuple[TestClient, ScriptedChatModel], None, None]:
    from app.main import app
    from app.rag.llm import get_llm

    model = ScriptedChatModel()
    model.calls = []
    app.dependency_overrides[get_llm] = lambda: model
    yield client, model
