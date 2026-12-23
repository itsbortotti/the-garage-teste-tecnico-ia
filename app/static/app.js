const questionForm = document.getElementById("question-form");
const questionInput = document.getElementById("question");
const insightResult = document.getElementById("insight-result");
const topButton = document.getElementById("top-button");
const topResult = document.getElementById("top-result");

questionInput.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey) {
    event.preventDefault();
    questionForm.requestSubmit();
  }
});

questionForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  await askQuestion(questionInput.value);
});

document.querySelectorAll("[data-question]").forEach((button) => {
  button.addEventListener("click", async () => {
    questionInput.value = button.dataset.question;
    await askQuestion(questionInput.value);
  });
});

topButton.addEventListener("click", loadTopProducts);

async function askQuestion(question) {
  insightResult.hidden = false;
  insightResult.className = "result";
  insightResult.textContent = "Consultando...";

  const url = "/sales-insights?question=" + encodeURIComponent(question);
  const response = await fetch(url);
  const data = await response.json();

  if (!response.ok) {
    insightResult.className = "result refused";
    insightResult.textContent = data.detail || "Não foi possível responder.";
    return;
  }

  insightResult.className = data.refused ? "result refused" : "result";
  insightResult.innerHTML = "";

  const answer = document.createElement("p");
  answer.textContent = data.answer;
  insightResult.appendChild(answer);

  const meta = document.createElement("p");
  meta.textContent = "Modelo: " + data.llm_provider;
  insightResult.appendChild(meta);

  if (data.evidence && data.evidence.sql) {
    const title = document.createElement("p");
    title.textContent = "SQL usado:";
    insightResult.appendChild(title);

    const sql = document.createElement("pre");
    sql.textContent = data.evidence.sql;
    insightResult.appendChild(sql);
  }

  if (data.evidence && data.evidence.rows && data.evidence.rows.length) {
    insightResult.appendChild(buildTable(data.evidence.rows));
  }
}

async function loadTopProducts() {
  topResult.hidden = false;
  topResult.textContent = "Carregando...";

  const response = await fetch("/top-products");
  const data = await response.json();
  topResult.innerHTML = "";

  const period = document.createElement("p");
  period.textContent = "Período: " + formatDate(data.period_start) + " até " + formatDate(data.period_end);
  topResult.appendChild(period);

  const rows = data.products.map((item) => ({
    posição: item.rank,
    produto: item.name,
    quantidade: item.quantity_sold,
    receita: item.revenue,
  }));
  topResult.appendChild(buildTable(rows));
}

function buildTable(rows) {
  const table = document.createElement("table");
  const columns = Object.keys(rows[0]);

  const head = document.createElement("tr");
  columns.forEach((column) => {
    const cell = document.createElement("th");
    cell.textContent = column;
    head.appendChild(cell);
  });
  table.appendChild(head);

  rows.forEach((row) => {
    const line = document.createElement("tr");
    columns.forEach((column) => {
      const cell = document.createElement("td");
      cell.textContent = row[column];
      line.appendChild(cell);
    });
    table.appendChild(line);
  });

  return table;
}

function formatDate(value) {
  return String(value).replace("T", " ").slice(0, 16);
}
