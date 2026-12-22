"""GET /sales-insights: RAG obrigatório, evidência e recusa sem dados."""


def test_missing_question_returns_422(client):
    response = client.get("/sales-insights")
    assert response.status_code == 422


def test_last_week_best_seller_uses_database(client):
    response = client.get(
        "/sales-insights",
        params={"question": "Qual foi o produto mais vendido na última semana?"},
    )
    assert response.status_code == 200
    body = response.json()

    assert body["refused"] is False
    assert "Product E" in body["answer"]
    assert body["evidence"]["sql"]
    assert "sales" in body["evidence"]["sql"].lower()
    assert body["evidence"]["row_count"] > 0
    assert body["evidence"]["rows"][0]["product_name"] == "Product E"
    assert body["evidence"]["rows"][0]["quantity_sold"] == 9
    assert body["llm_provider"] == "mock"


def test_scripted_llm_answer_is_tied_to_query_result(scripted_client):
    client, model = scripted_client
    model.sql = (
        "SELECT p.name AS product_name, SUM(s.quantity) AS quantity_sold "
        "FROM sales s JOIN products p ON p.id = s.product_id "
        "WHERE s.sale_date >= '2025-02-23 10:00:00' AND s.sale_date <= '2025-03-02 10:00:00' "
        "GROUP BY p.id, p.name ORDER BY quantity_sold DESC"
    )
    model.answer = "O produto mais vendido na última semana foi Product E."

    response = client.get(
        "/sales-insights",
        params={"question": "Qual foi o produto mais vendido na última semana?"},
    )
    body = response.json()

    assert response.status_code == 200
    assert body["refused"] is False
    assert body["answer"] == model.answer
    assert body["evidence"]["rows"][0]["product_name"] == "Product E"
    assert any("TAREFA: gerar_sql" in call for call in model.calls)
    assert any("TAREFA: responder" in call for call in model.calls)
    assert any("Product E" in call for call in model.calls if "TAREFA: responder" in call)


def test_empty_query_result_refuses_answer(scripted_client):
    client, model = scripted_client
    model.sql = (
        "SELECT p.name AS product_name FROM sales s "
        "JOIN products p ON p.id = s.product_id "
        "WHERE s.sale_date >= '2026-12-01' AND s.sale_date <= '2026-12-07'"
    )
    model.answer = "Eu inventaria uma resposta sem dados."

    response = client.get(
        "/sales-insights",
        params={"question": "Qual foi o produto mais vendido na última semana?"},
    )
    body = response.json()

    assert body["refused"] is False
    assert body["evidence"]["row_count"] == 0
    assert "inventaria" not in body["answer"]
    assert "não encontrou" in body["answer"]
    assert not any("TAREFA: responder" in call for call in model.calls)


def test_unsafe_generated_sql_is_refused(scripted_client):
    client, model = scripted_client
    model.sql = "DELETE FROM sales"

    response = client.get(
        "/sales-insights",
        params={"question": "Qual foi o produto mais vendido na última semana?"},
    )
    body = response.json()

    assert body["refused"] is True
    assert "recusada" in (body["refusal_reason"] or "").lower() or "somente leitura" in (
        body["refusal_reason"] or ""
    ).lower()
