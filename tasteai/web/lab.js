(() => {
  const nav = document.createElement("button");
  nav.className = "nav-link";
  nav.dataset.view = "lab";
  nav.innerHTML = '<span aria-hidden="true">≋</span> Ranking lab';
  $(".sidebar nav").append(nav);
  const panel = document.createElement("section");
  panel.className = "view-panel";
  panel.id = "view-lab";
  panel.setAttribute("aria-labelledby", "lab-title");
  panel.innerHTML = `
    <span class="eyebrow">DEVELOPER PLAYGROUND · OFFLINE</span>
    <h1 id="lab-title">What changes the ranking?</h1>
    <p>Compare five methods on the fictional catalog. This experiment ignores your account, saved restrictions and history. Never use it to check allergens.</p>
    <form id="lab-form">
      <label>Dish or ingredient<input id="lab-query" value="coconut rice" required maxlength="120" autocomplete="off"></label>
      <label>Max ₹<input id="lab-budget" type="number" placeholder="Any" min="1" max="100000"></label>
      <label>Test spice <output id="lab-value">5</output>/10<input id="lab-spice" type="range" min="0" max="10" value="5"></label>
      <button class="button-primary">Compare methods</button>
    </form>
    <p id="lab-status" role="status"></p>
    <div id="lab-cards"></div>
    <details class="lab-foot"><summary>How to read the scores</summary>
      <p>Each score only ranks items within its own list. Times measure each step separately. The overall time includes eligibility filtering and the first index build.</p>
      <p>In a 107-query synthetic benchmark, mean reciprocal rank at 10 was 0.995 for BM25, 0.867 for latent semantic analysis, 0.952 for fusion and 0.985 after reranking. Most labels came from exact catalog names. The test spice setting affects only the last list.</p>
    </details>`;
  $("main").append(panel);
  const form = $("#lab-form");
  const stages = {
    lexical: ["BM25", "Repeated title words and rare matching terms get more weight."],
    semantic: ["Latent semantics", "Cosine similarity across 48 learned dimensions. The cutoff is 0.20."],
    hybrid: ["Rank fusion", "Combines the two lists using reciprocal ranks, with equal weight."],
    reranked: ["Reranked", "60% fusion, 25% query coverage and 15% exact title."],
    dense: ["MiniLM", "Local dense cosine similarity."],
    blend: ["Lexical + dense", "Equal weights for BM25 and dense scores."],
    fusion: ["Neural fusion", "Combines BM25 and MiniLM ranks."],
    supported: ["Evidence filter", "Cross-encoder results sharing a catalog term. An empty list means insufficient overlap."],
    cross: ["Cross-encoder", "Scores a query and candidate jointly."],
    personalized: ["Test profile", "80% reranked score and 20% proximity to your test spice."]
  };
  nav.addEventListener("click", () => {
    setView("lab");
    $("#lab-query").focus();
    if (!$("#lab-status").textContent) form.requestSubmit();
  });
  $("#lab-spice").addEventListener("input", e => $("#lab-value").value = e.target.value);
  form.addEventListener("submit", async e => {
    e.preventDefault();
    const button = form.querySelector("button");
    const status = $("#lab-status");
    const cards = $("#lab-cards");
    const query = $("#lab-query").value.trim();
    cards.replaceChildren();
    if (!query) {
      status.textContent = "Enter a dish or ingredient.";
      return;
    }
    const spice = Number($("#lab-spice").value);
    const budget = Number($("#lab-budget").value) || null;
    button.disabled = true;
    status.textContent = "Scoring the catalog…";
    try {
      const response = await fetch("/api/v1/lab/compare", {
        method: "POST", credentials: "omit",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({query, spice, budget_max: budget})
      });
      if (!response.ok) throw Error(response.status === 429 ? "Try again in a minute." : "Could not score this query.");
      const data = await response.json();
      status.textContent = `“${query}” · spice ${spice}/10 · ${data.eligible} of ${data.catalog} eligible · ${data.total_ms} ms overall`;
      status.textContent += " · Neural mode " + data.neural.status;
      if (!data.eligible) {
        status.textContent += " · No candidates passed the constraints.";
        return;
      }
      for (const [key, [title, help]] of Object.entries(stages)) {
        if (!data.methods[key]) continue;
        const card = document.createElement("article");
        const list = data.methods[key].map(item => `
          <li><div><strong>${escapeHtml(item.name)}</strong><small>₹${item.price} · spice ${item.spice}/10 · ${escapeHtml(item.terms.join(", ") || "indirect match")}</small></div>
          <b>${item.score.toFixed(3)}</b></li>`).join("");
        card.innerHTML = `<header><h2>${title}</h2><small>${data.stage_ms[key]} ms</small></header>
          <p>${help}</p>${list ? "<ol>" + list + "</ol>" : "<p>No matching terms or related items.</p>"}`;
        cards.append(card);
      }
    } catch (error) {
      status.textContent = error.message;
    } finally {
      button.disabled = false;
    }
  });
})();
