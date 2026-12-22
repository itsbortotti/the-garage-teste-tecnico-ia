"""GET /top-products usa a janela de 30 dias até a última venda do dump."""


def test_top_products_returns_five_ranked_by_quantity(client):
    response = client.get("/top-products")
    assert response.status_code == 200
    body = response.json()

    assert body["period_days"] == 30
    assert body["ranking_metric"] == "quantity"
    assert body["reference_date"].startswith("2025-03-02")
    assert len(body["products"]) == 5

    names = [item["name"] for item in body["products"]]
    quantities = [item["quantity_sold"] for item in body["products"]]
    assert names == ["Product E", "Product A", "Product C", "Product D", "Product B"]
    assert quantities == [24, 16, 13, 8, 8]
    assert body["products"][0]["rank"] == 1
    assert body["products"][0]["sku"] == "SKU005"


def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
