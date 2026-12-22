# Arquitetura

## O que a API faz

A API lê um banco de vendas e tem dois endpoints:

- `GET /top-products` devolve os 5 produtos mais vendidos no último mês.
- `GET /sales-insights?question=...` recebe uma pergunta em português e responde com base no banco.

A regra principal é simples: o modelo de linguagem não responde de memória. Ele só responde depois de consultar o banco.

## Visão geral

```mermaid
flowchart LR
    Cliente[Cliente] --> API[FastAPI]
    API --> Top["/top-products"]
    API --> Insights["/sales-insights"]
    Top --> Consulta[Consulta SQLAlchemy]
    Insights --> Filtro[Filtro da pergunta]
    Filtro --> LangChain[LangChain]
    LangChain --> Modelo[Modelo de linguagem]
    LangChain --> Banco[(Banco de vendas)]
    Consulta --> Banco
```

## Como `/sales-insights` responde

1. A API recebe a pergunta.
2. Se a pergunta tentar mudar as regras, ou for um assunto claramente fora de vendas, ela é recusada. Se o modelo concluir que a pergunta não é sobre este banco, ela também é recusada.
3. O modelo transforma a pergunta em uma consulta SQL.
4. A API confere se essa consulta só lê dados das tabelas `products`, `customers` e `sales`.
5. O banco executa a consulta.
6. Se a consulta não devolver nenhuma linha, a API informa que não encontrou registros.
7. Se devolver linhas, o modelo escreve a resposta usando só essas linhas.
8. A resposta traz também o SQL usado e as linhas encontradas.

```mermaid
sequenceDiagram
    participant Cliente
    participant API
    participant Modelo
    participant Banco

    Cliente->>API: pergunta
    API->>API: recusa tentativa de mudar as regras ou assunto fora de vendas
    API->>Modelo: transforme a pergunta em SQL
    Modelo-->>API: SQL
    API->>API: aceita só leitura das tabelas de vendas
    API->>Banco: executa o SQL
    Banco-->>API: linhas
    alt não há linhas
        API-->>Cliente: informa que não encontrou registros
    else há linhas
        API->>Modelo: responda só com estas linhas
        Modelo-->>API: resposta
        API-->>Cliente: resposta, SQL e linhas
    end
```

## Como `/top-products` responde

Este endpoint não usa o modelo de linguagem.

1. Pega a data da venda mais recente.
2. Soma a quantidade vendida nos 30 dias anteriores a essa data.
3. Ordena os produtos pela quantidade vendida.
4. Se houver empate, usa a receita e depois o id do produto.
5. Devolve os 5 primeiros.

## Dados

```mermaid
erDiagram
    PRODUCTS ||--o{ SALES : "tem"
    CUSTOMERS ||--o{ SALES : "faz"

    PRODUCTS {
        int id
        string sku
        string name
        string category
        numeric price
    }

    CUSTOMERS {
        int id
        string name
        string email
    }

    SALES {
        int id
        int product_id
        int customer_id
        int quantity
        numeric total_amount
        timestamp sale_date
    }
```

O arquivo `db/script_dump_banco.sql` cria as tabelas e carrega os dados. São 5 produtos, 5 clientes e 33 vendas, de 05/01/2025 a 02/03/2025.

## Por que isso é RAG

RAG significa buscar a informação antes de gerar a resposta.

Aqui a busca é uma consulta SQL. Isso combina com este banco, porque as perguntas pedem soma, filtro de data e ranking. Uma busca por texto parecido não faria essa conta.

O modelo é impedido de responder sem o banco em vários pontos:

- Tentativas de mudar as regras e assuntos claramente fora de vendas são recusados antes da consulta.
- A primeira chamada ao modelo só gera SQL.
- SQL que altera dados, ou que lê outra tabela, é recusado.
- Se a consulta não trouxer linhas, a API diz que não encontrou registros e não inventa resposta.
- A segunda chamada ao modelo recebe só as linhas encontradas.
- Quem usa a API vê o SQL e as linhas que sustentam a resposta.

## Decisões

**Data de referência.** As vendas do arquivo são de 2025. Se a API usasse a data de hoje, "última semana" voltaria vazia. Por isso ela usa a venda mais recente. `REFERENCE_DATE` permite escolher outra data.

**Última semana e último mês.** Última semana são os 7 dias até a data de referência. Último mês são os 30 dias até essa data.

**Dois passos, em vez de um agente livre.** Primeiro o modelo gera o SQL. Depois ele responde com o resultado. Esse caminho é mais fácil de acompanhar do que um agente que decide sozinho o que fazer.

**ChatGPT por padrão.** Com `LLM_PROVIDER=openai` e `LLM_MODEL=gpt-4.1-mini`, a API usa o ChatGPT. A chave fica só na variável `OPENAI_API_KEY`, fora do repositório. O modo `mock` continua disponível para rodar sem chave e para os testes.

**PostgreSQL e SQLite.** O banco principal é o PostgreSQL, porque o arquivo de dados foi feito para ele. O SQLite existe para rodar a API sem Docker.

## Melhorias possíveis

- Usar um usuário de banco que só possa ler.
- Guardar a pergunta e o SQL para auditoria.
