# API de insights de vendas

API REST em FastAPI que consulta um banco de vendas e responde perguntas em linguagem natural. O endpoint de insights só responde depois de recuperar dados no banco com LangChain e SQL.

A arquitetura completa está em [docs/ARQUITETURA.md](docs/ARQUITETURA.md).

## O que a API faz

| Método | Caminho | Função |
| --- | --- | --- |
| `GET` | `/health` | Disponibilidade |
| `GET` | `/top-products` | Os 5 produtos mais vendidos no último mês |
| `GET` | `/sales-insights?question=` | Responde uma pergunta com base nas vendas |
| `GET` | `/docs` | Documentação OpenAPI |

Exemplo de pergunta: `Qual foi o produto mais vendido na última semana?`

A resposta de insights traz o texto, se houve recusa e a evidência (`sql`, linhas e tabelas).

## Arquitetura em resumo

```mermaid
flowchart LR
    Cliente --> FastAPI
    FastAPI --> TopProducts["/top-products"]
    FastAPI --> Insights["/sales-insights"]
    TopProducts --> SQLAlchemy
    Insights --> Guardrail
    Guardrail --> LangChain
    LangChain --> LLM
    LangChain --> SQLAlchemy
    SQLAlchemy --> Banco[(PostgreSQL)]
```

- `/top-products` é uma agregação SQLAlchemy, sem LLM.
- `/sales-insights` valida a pergunta, pede SQL ao modelo, executa o `SELECT` e só então pede a resposta em cima das linhas.
- Se a pergunta for fora do domínio ou se o SQL for inseguro, a API recusa. Se a consulta não devolver linhas, ela informa que não encontrou registros.
- "Última semana" e "último mês" usam a `sale_date` mais recente do banco, porque o dump termina em março de 2025. `REFERENCE_DATE` permite fixar outra data.

Detalhes, diagramas de sequência, modelo ER e trade-offs: [docs/ARQUITETURA.md](docs/ARQUITETURA.md).

## Pré-requisitos

- Python 3.12
- PostgreSQL 16, ou Docker com Compose
- Opcional: chave Groq, Ollama local ou chave OpenAI

## Como rodar com Docker

```bash
cp .env.example .env
docker compose up --build
```

A API sobe em `http://localhost:8000`. A página inicial permite testar os dois endpoints pelo navegador. O Compose cria o PostgreSQL e aplica `db/script_dump_banco.sql` na primeira inicialização.

Por padrão `LLM_PROVIDER=openai` e `LLM_MODEL=gpt-4.1-mini`. Coloque `OPENAI_API_KEY` no `.env`.

Sem chave, use `LLM_PROVIDER=mock`. O simulado sobe a API, mas responde por regras simples e não substitui o ChatGPT.

## Como rodar localmente com PostgreSQL

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Crie o banco e aplique o dump:

```bash
# ajuste usuário, senha e nome conforme o seu PostgreSQL
createdb sales
psql -d sales -f db/script_dump_banco.sql
```

Ou use o script, com `PGUSER`, `PGPASSWORD` e `PGDATABASE` no ambiente:

```bash
./scripts/apply_postgres_dump.sh
```

Suba a API:

```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

## Como rodar só com SQLite

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
export DATABASE_URL=sqlite:///./sales.db
export LLM_PROVIDER=mock
python scripts/load_sqlite.py
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Na subida, a API também cria e popula o SQLite se o arquivo ainda estiver vazio.

## Variáveis de ambiente

Veja `.env.example`. As principais:

| Variável | Padrão | Uso |
| --- | --- | --- |
| `DATABASE_URL` | PostgreSQL local | Conexão SQLAlchemy |
| `LLM_PROVIDER` | `openai` | `openai`, `mock`, `groq` ou `ollama` |
| `LLM_MODEL` | `gpt-4.1-mini` | Nome do modelo no provedor |
| `GROQ_API_KEY` | vazio | Obrigatória se o provedor for `groq` |
| `OLLAMA_BASE_URL` | `http://localhost:11434` | Usada se o provedor for `ollama` |
| `OPENAI_API_KEY` | vazio | Obrigatória se o provedor for `openai` |
| `REFERENCE_DATE` | vazio | Se vazio, usa `MAX(sale_date)` |
| `SQL_ROW_LIMIT` | `50` | Teto de linhas da consulta gerada |

Para usar Llama na Groq:

```bash
export LLM_PROVIDER=groq
export GROQ_API_KEY=sua_chave
export LLM_MODEL=llama-3.3-70b-versatile
```

Para Ollama:

```bash
export LLM_PROVIDER=ollama
export LLM_MODEL=llama3.2
export OLLAMA_BASE_URL=http://localhost:11434
```

Não há chave real neste repositório.

## Exemplos

```bash
curl "http://localhost:8000/top-products"

curl --get "http://localhost:8000/sales-insights" \
  --data-urlencode "question=Qual foi o produto mais vendido na última semana?"

curl --get "http://localhost:8000/sales-insights" \
  --data-urlencode "question=Qual a capital da França?"
```

Com o dump carregado e a referência na última venda (`2025-03-02 10:00:00`):

- o produto mais vendido na última semana é Product E, com 9 unidades;
- os 5 mais vendidos nos 30 dias anteriores são Product E, A, C, D e B.

## Testes

```bash
source .venv/bin/activate
pytest -q
```

Os testes sobem um SQLite temporário com o mesmo dump, usam o provedor `mock` e também injetam um LLM roteirizado. Não precisam de chave nem de PostgreSQL.

## Organização do código

```
app/
  main.py                 # FastAPI
  config.py               # variáveis de ambiente
  database.py             # engine e sessão SQLAlchemy
  models.py               # products, customers, sales
  seed.py                 # carga do dump
  routers/                # endpoints
  services/               # período, ranking, guardrail, SQL seguro
  rag/                    # cadeia LangChain e provedores de LLM
db/script_dump_banco.sql  # schema e dados originais
docs/ARQUITETURA.md
tests/
```

## Limitação de RAG

O modelo não responde de memória. A pergunta vira SQL, o SQL é validado e executado, e a resposta usa só as linhas devolvidas. Se a consulta não encontrar registros, a API diz isso, sem inventar números. Perguntas fora do domínio e tentativas de mudar as regras da consulta são recusadas. O JSON devolve o SQL e as linhas usadas como evidência.
