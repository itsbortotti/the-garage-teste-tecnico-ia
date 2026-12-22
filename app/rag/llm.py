"""Fábrica do modelo de linguagem. O provedor vem de LLM_PROVIDER."""

from langchain_core.language_models.chat_models import BaseChatModel

from app.config import Settings, get_settings
from app.rag.mock_llm import MockSalesChatModel


class LLMConfigurationError(RuntimeError):
    """Provedor pedido sem a configuração mínima."""


def build_chat_model(settings: Settings | None = None) -> BaseChatModel:
    settings = settings or get_settings()
    provider = settings.llm_provider.strip().lower()

    if provider == "mock":
        return MockSalesChatModel()

    if provider == "groq":
        if not settings.groq_api_key:
            raise LLMConfigurationError(
                "LLM_PROVIDER=groq exige GROQ_API_KEY. "
                "Use LLM_PROVIDER=mock para rodar sem chave."
            )
        from langchain_groq import ChatGroq

        return ChatGroq(
            model=settings.llm_model,
            temperature=settings.llm_temperature,
            api_key=settings.groq_api_key,
        )

    if provider == "ollama":
        from langchain_ollama import ChatOllama

        model = settings.llm_model or "llama3.2"
        return ChatOllama(
            model=model,
            temperature=settings.llm_temperature,
            base_url=settings.ollama_base_url,
        )

    if provider == "openai":
        if not settings.openai_api_key:
            raise LLMConfigurationError(
                "LLM_PROVIDER=openai exige OPENAI_API_KEY. "
                "Use LLM_PROVIDER=mock para rodar sem chave."
            )
        from langchain_openai import ChatOpenAI

        return ChatOpenAI(
            model=settings.llm_model,
            temperature=settings.llm_temperature,
            api_key=settings.openai_api_key,
        )

    raise LLMConfigurationError(
        f"LLM_PROVIDER desconhecido: {settings.llm_provider}. "
        "Use mock, groq, ollama ou openai."
    )


def get_llm() -> BaseChatModel:
    """Dependência FastAPI. Os testes substituem esta função."""
    return build_chat_model()
