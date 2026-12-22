"""Configuração da aplicação lida de variáveis de ambiente."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Parâmetros de execução. Valores sensíveis vêm só do ambiente."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = "postgresql+psycopg2://sales:sales@localhost:5432/sales"

    # mock | groq | ollama | openai
    llm_provider: str = "mock"
    llm_model: str = "llama-3.3-70b-versatile"
    llm_temperature: float = 0.0

    groq_api_key: str = ""
    ollama_base_url: str = "http://localhost:11434"
    openai_api_key: str = ""

    # ISO-8601. Vazio faz a aplicação usar MAX(sale_date).
    reference_date: str = ""

    sql_row_limit: int = 50
    question_max_length: int = 500


@lru_cache
def get_settings() -> Settings:
    return Settings()
