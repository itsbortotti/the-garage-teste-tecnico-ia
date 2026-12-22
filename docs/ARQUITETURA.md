# Arquitetura

## Visão geral

A aplicação é uma API REST em FastAPI que lê um banco relacional de vendas e responde duas necessidades:

- `GET /top-products` devolve os 5 produtos mais vendidos no último mês, com consulta SQLAlchemy determinística.
- `GET /sales-insights?question=...` recebe uma pergunta em linguagem natural e responde somente depois de recuperar dados no banco.

O fluxo de insights usa LangChain para orquestrar o modelo de linguagem. A recuperação não é um índice vetorial: o "documento" recuperado é o resultado de um `SELECT` gerado a partir da pergunta, do schema e da data de referência. Sem esse resultado, a API não entrega uma resposta de negócio.

O provedor de LLM é configurável (`mock`, `groq`, `ollama`, `openai`). O padrão `mock` permite subir e testar o pipeline sem chave paga. O mock ainda gera SQL, executa a consulta e monta a resposta a partir das linhas.

## Diagrama de componentes

```mermaid
flowchart LR
    Cliente[Cliente HTTP] --> API[FastAPI]
    API --> Top["/top-products"]
    API --> Insights["/sales-insights"]
    Top --> Analytics[Consultas SQLAlchemy]
    Insights --> Guard[Guardrail da pergunta]
    Guard --> Chain[Cadeia LangChain]
    Chain --> LLM[LLM configurável]
    Chain --> Safety[Validação do SQL]
    Safety --> DB[(PostgreSQL ou SQLite)]
    Analytics --> DB
    Chain --> DB
```

## Fluxo de `/sales-insights`

```mermaid
sequenceDiagram
    participant C as Cliente
    participant A as FastAPI
    participant G as Guardrail
    participant L as LangChain
    participant M as LLM
    participant D as Banco

    C->>A: GET /sales-insights?question=...
    A->>G: valida tamanho, domínio e injeção
    alt pergunta recusada
        G-->>A: refused=true
        A-->>C: resposta sem consulta
    else pergunta aceita
        A->>D: resolve data de referência e schema
        A->>L: monta prompt de geração de SQL
        L->>M: TAREFA gerar_sql
        M-->>L: SQL
        L->>L: aceita só SELECT nas tabelas do domínio
        L->>D: executa a consulta
        D-->>L: linhas
        alt zero linhas
            L-->>A: recusa por falta de evidência
        else há linhas
            L->>M: TAREFA responder, só com o JSON das linhas
            M-->>L: texto
            L-->>A: answer + evidence
        end
        A-->>C: JSON com resposta e SQL usado
    end
```

Passos:

1. A pergunta chega como query string. Ausência do parâmetro resulta em HTTP 422.
2. O guardrail recusa pergunta vazia, curta, longa demais, fora do domínio de vendas ou com padrão de injeção.
3. A data de referência é `REFERENCE_DATE` ou `MAX(sale_date)`. Os intervalos de última semana (7 dias) e último mês (30 dias) entram no prompt. O modelo é instruído a não usar `NOW()` nem `CURRENT_DATE`.
4. O schema das tabelas `products`, `customers` e `sales`, com algumas linhas de exemplo, entra no prompt de geração de SQL.
5. O LangChain chama o LLM e obtém uma consulta.
6. A consulta passa por validação: uma instrução, somente leitura, apenas as três tabelas, `LIMIT` limitado.
7. O SQLAlchemy executa o `SELECT`.
8. Se não houver linhas, a API recusa e não pede ao modelo uma resposta de negócio.
9. Se houver linhas, o segundo prompt manda o modelo responder em português usando somente o JSON retornado.
10. A resposta inclui `evidence`: SQL executado, quantidade de linhas, linhas e tabelas lidas.

## Fluxo de `/top-products`

```mermaid
sequenceDiagram
    participant C as Cliente
    participant A as FastAPI
    participant S as Analytics
    participant D as Banco

    C->>A: GET /top-products
    A->>S: top_products_last_month
    S->>D: MAX(sale_date) ou REFERENCE_DATE
    S->>D: SUM(quantity) no intervalo de 30 dias
    D-->>S: ranking
    S-->>A: 5 produtos
    A-->>C: JSON com período e ranking
```

Esse endpoint não chama o LLM. O ranking é por quantidade vendida. Empate é desempatado pela receita e depois pelo id do produto.

## Modelo de dados

```mermaid
erDiagram
    PRODUCTS ||--o{ SALES : "product_id"
    CUSTOMERS ||--o{ SALES : "customer_id"

    PRODUCTS {
        int id PK
        string sku UK
        string name
        string category
        numeric price
    }

    CUSTOMERS {
        int id PK
        string name
        string email UK
        timestamp created_at
    }

    SALES {
        int id PK
        int product_id FK
        int customer_id FK
        int quantity
        numeric total_amount
        timestamp sale_date
    }
```

O schema e a carga vêm de `db/script_dump_banco.sql`. Há 5 produtos, 5 clientes e 33 vendas entre 2025-01-05 e 2025-03-02.

## Como a restrição de RAG é aplicada

A restrição pedida é: o modelo não pode responder sem contexto do banco. Isso é garantido pelo desenho do pipeline, não só por uma instrução no prompt.

| Camada | O que impede resposta sem dados |
| --- | --- |
| Guardrail | Pergunta fora de vendas, produtos ou clientes nem chega ao modelo. |
| Geração de SQL | A primeira chamada ao LLM só pode produzir consulta, não a resposta final. |
| Validação | SQL de escrita, múltiplas instruções ou tabela estranha é recusado. |
| Execução | A resposta de negócio só é pedida depois que o banco devolve linhas. |
| Resultado vazio | Zero linhas encerra o fluxo com `refused=true`. O segundo prompt nem é chamado. |
| Prompt de resposta | O modelo recebe o JSON das linhas e a ordem de não inventar valores. |
| Evidência | O cliente vê o SQL e as linhas que sustentam o texto. |

RAG aqui significa recuperar contexto factual antes de gerar. Em uma base pequena e estruturada, recuperar por SQL é mais fiel do que indexar texto: a pergunta "produto mais vendido na última semana" precisa de agregação e filtro de data, não de similaridade semântica.

O `langchain-community`, onde vive `SQLDatabase`, foi descontinuado. O schema é lido com SQLAlchemy `inspect`, e a orquestração dos prompts continua no LangChain (`ChatPromptTemplate`, chat model e `StrOutputParser`).

## Decisões e trade-offs

**Data de referência.** Os exemplos do dump estão em 2025. Com o relógio de 2026, "última semana" relativo a hoje voltaria vazio. A referência padrão é a venda mais recente. `REFERENCE_DATE` fixa outra âncora quando necessário.

**Último mês = 30 dias.** "Último mês" e "última semana" foram definidos como janelas fechadas de 30 e 7 dias até a data de referência. É previsível e fácil de testar. Não é o mês civil anterior.

**Text-to-SQL em duas etapas, não um agente livre.** Um SQL agent pode listar tabelas, revisar a query e tentar de novo. Isso é mais flexível e mais difícil de auditar. A cadeia fixa deixa o caminho obrigatório: gerar, validar, executar, responder. O custo é menor tolerância a SQL inicialmente inválido.

**Mock como provedor padrão.** Sem isso, a API não sobe em uma máquina sem chave. O mock é heurístico e cobre as perguntas típicas do domínio. Ele não substitui um LLM real em perguntas abertas. Os testes também injetam um modelo roteirizado.

**PostgreSQL como banco principal, SQLite como conveniência.** O dump oficial é PostgreSQL (`SERIAL`). O SQLite cria o schema pelos modelos e reaplica os `INSERT` do mesmo arquivo, para execução local sem Docker.

**Guardrail por vocabulário.** É simples e explicável. Pode recusar uma pergunta legítima que não use os termos esperados, e pode deixar passar uma pergunta de domínio maliciosa que ainda assim será limitada pelo validador de SQL.

## Melhorias possíveis

- Trocar o mock heurístico por um LLM local (Ollama) no `docker-compose`, mantendo `mock` só nos testes.
- Adicionar uma segunda tentativa quando o SQL gerado falhar na validação ou na execução.
- Usar um usuário de banco somente leitura na aplicação.
- Registrar pergunta, SQL e latência para auditoria, sem gravar chave de API.
- Expor um parâmetro opcional de data de referência na própria requisição.
- Cobrir perguntas em inglês com o mesmo guardrail, hoje centrado em português e em alguns termos em inglês.
- Avaliar um conjunto fixo de perguntas com gabarito SQL, para medir regressão quando o provedor de LLM mudar.
