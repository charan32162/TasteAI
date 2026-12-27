(() => {
  const button = document.createElement("button");
  button.className = "nav-link";
  button.dataset.view = "reference";
  button.textContent = "Food reference";
  $(".sidebar nav").append(button);
  const panel = document.createElement("section");
  panel.className = "view-panel";
  panel.id = "view-reference";
  panel.innerHTML = `<header class="page-heading"><span class="eyebrow">USDA · FNDDS 2017–18</span>
    <h1>Food reference</h1><p>Survey values per 100 g. These describe USDA reference foods only. They do not verify a restaurant recipe, price, availability or allergens.</p></header>
    <form class="search-box" id="reference-form"><input type="search" id="reference-query" aria-label="Search USDA food names" maxlength="100" placeholder="Try dosa, chicken biryani or roti" value="dosa"><button class="search-submit">Look up</button></form>
    <p id="reference-status" role="status"></p><section class="results-grid" id="reference-list"></section>
    <button id="reference-more" class="button-secondary" hidden>Show more</button>`;
  $("main").append(panel);
  let foods = [], position = 0, version = 0;
  function render() {
    for (const food of foods.slice(position, position + 12)) {
      const card = document.createElement("article");
      card.className = "dish-card";
      const fields = [["Energy","kcal","kcal"],["Protein","protein_g","g"],["Fat","fat_g","g"],["Carbohydrate","carbs_g","g"]];
      card.innerHTML = `<h2>${escapeHtml(food.name)}</h2><p>Per 100 g</p>
        <dl>${fields.map(([name,key,unit]) => "<dt>" + name + "</dt><dd>" + (food.per_100g[key] == null ? "Unknown" : food.per_100g[key] + " " + unit) + "</dd>").join("")}</dl>
        <details><summary>Survey ingredients</summary><ul>${food.components.map(c => "<li>" + escapeHtml(c[1]) + "</li>").join("") || "<li>Unknown</li>"}</ul></details>
        <a href="https://fdc.nal.usda.gov/food-details/${encodeURIComponent(food.id)}/nutrients" rel="noopener" target="_blank">USDA FoodData Central · ${escapeHtml(food.id)} ↗</a>`;
      $("#reference-list").append(card);
    }
    position += 12;
    $("#reference-more").hidden = position >= foods.length;
  }
  $("#reference-more").onclick = render;
  $("#reference-form").onsubmit = async event => {
    event.preventDefault();
    const active = ++version;
    $("#reference-list").replaceChildren();
    $("#reference-more").hidden = true;
    const status = $("#reference-status");
    status.textContent = "Checking reference foods…";
    try {
      const result = await api("/api/v1/reference?q=" + encodeURIComponent($("#reference-query").value.trim()));
      if (active !== version) return;
      status.textContent = result.matches ? result.matches + " matches in " + result.total + " USDA foods" : "No match. Try a shorter food name.";
      foods = result.foods;
      position = 0;
      render();
    } catch (error) { if (active === version) status.textContent = error.message; }
  };
  button.onclick = () => {
    setView("reference");
    $("#reference-query").focus();
    $("#reference-form").requestSubmit();
  };
})();
