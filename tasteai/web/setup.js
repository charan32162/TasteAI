// Optional, account-scoped setup. Never persist food restrictions in browser storage.
(() => {
  const launch = document.createElement("button");
  launch.id = "setup-open";
  launch.className = "button-secondary";
  launch.setAttribute("aria-haspopup", "dialog");
  $(".topbar").append(launch);
  const sync = () => {
    launch.textContent = signedIn() ? "My account" : "Quick setup";
  };
  sync();
  new MutationObserver(sync).observe($("#auth-action"), {childList: true});

  const panel = document.createElement("dialog");
  panel.id = "setup-panel";
  panel.setAttribute("aria-labelledby", "setup-title");
  document.body.append(panel);
  panel.innerHTML = `
    <header><div><span class="eyebrow">TASTEAI / PREFERENCES</span>
      <h2 id="setup-title">Make it yours</h2></div>
      <button type="button" id="setup-close" aria-label="Close preferences">×</button></header>
    <p id="setup-message" role="status"></p>
    <section id="setup-guest" hidden>
      <p>Set your spice level, choose cuisines and keep ingredient exclusions across searches with a free local account.</p>
      <p>Prefer to explore first? Try a search like “vegetarian dinner under ₹250” and refine it with “without paneer”.</p>
      <button type="button" class="button-primary" id="setup-register">Create account</button>
      <button type="button" class="button-secondary" id="setup-login">Sign in</button>
      <button type="button" class="text-button" id="setup-skip">Skip for now</button>
    </section>
    <section id="setup-account" hidden>
      <p id="setup-identity"></p>
      <details id="setup-insights">
        <summary>Your taste insights</summary>
        <div id="setup-counts"></div>
        <p id="setup-learned"></p>
        <p id="setup-likes"></p>
        <button type="button" class="text-button" id="setup-detail">Edit all taste scores and memories</button>
      </details>
      <form id="setup-form">
        <fieldset id="setup-fields">
          <legend>Choose your preferences</legend>
          <label>Favorite cuisines
            <input id="setup-cuisines" placeholder="Andhra, Tamil" autocomplete="off">
          </label>
          <div id="setup-chips" aria-label="Cuisine suggestions" role="group"></div>
          <div class="setup-pair">
            <label>Diet
              <select id="setup-diet">
                <option value="">No dietary preference</option>
                <option value="vegetarian">Vegetarian</option>
                <option value="vegan">Vegan</option>
                <option value="plant-based">Plant-based</option>
              </select>
            </label>
            <label>Search budget (₹)
              <input type="number" id="setup-budget" min="1" max="100000" placeholder="Any">
              <small>Applies until you reset the search or reload.</small>
            </label>
          </div>
          <label>Ingredients to exclude
            <input id="setup-avoid" placeholder="Onion, garlic" autocomplete="off">
            <small>Separate entries with commas. Only listed ingredients can be checked.</small>
          </label>
          <label class="setup-check"><input type="checkbox" id="setup-allergy">
            Require verified allergen information</label>
          <small>Allergen and cross-contact details are unknown. Turning this on blocks demo suggestions until you turn it off.</small>
          <label>Spice preference <output id="setup-score" for="setup-spice"></output>
            <input type="range" min="0" max="10" id="setup-spice">
            <small id="setup-source"></small>
          </label>
          <p id="setup-error" role="alert"></p>
          <div class="setup-buttons">
            <button class="button-primary" id="setup-save">Save and discover</button>
            <button class="button-secondary" type="button" id="setup-cancel">Cancel</button>
          </div>
        </fieldset>
      </form>
      <details id="account-security">
        <summary>Password and sessions</summary>
        <form id="change-password">
          <label>Current password<input id="password-old" type="password" autocomplete="current-password" required maxlength="128"></label>
          <label>New password · 10 characters minimum<input id="password-new" type="password" autocomplete="new-password" minlength="10" maxlength="128" required></label>
          <button class="button-secondary">Update password and sign out</button>
        </form>
        <button type="button" id="end-sessions" class="text-button">Sign out on all devices</button>
        <details id="close-account">
          <summary>Close my account</summary>
          <p>Closing removes your login, preferences, saves, history and food memories. A disabled account ID, contributed menu records and uploaded photos may remain. This cannot be undone.</p>
          <form id="confirm-close">
            <label>Confirm current password<input type="password" id="close-password" required autocomplete="current-password" maxlength="128"></label>
            <button class="button-secondary">Close account permanently</button>
          </form>
        </details>
        <p id="security-status" role="alert"></p>
      </details>
      <footer><a href="/privacy" target="_blank" rel="noopener">Privacy policy ↗</a>
        <button type="button" class="text-button" id="setup-signout">Sign out of this tab</button></footer>
    </section>`;
  panel.addEventListener("close", () => {
    $("#change-password").reset();
    $("#confirm-close").reset();
    $("#account-security").open = false;
    $("#close-account").open = false;
    $("#security-status").textContent = "";
  });
  async function accountAction(path, data, button) {
    button.disabled = true;
    try {
      await api("/api/v1/users/me/" + path, {method: "POST", body: JSON.stringify(data)});
      signOut(false);
    } catch (error) {
      $("#security-status").textContent = error.message;
      button.disabled = false;
    }
  }
  $("#change-password").onsubmit = event => {
    event.preventDefault();
    accountAction("password", {current_password: $("#password-old").value, new_password: $("#password-new").value}, event.submitter);
  };
  $("#end-sessions").onclick = event => accountAction("sign-out-all", {}, event.currentTarget);
  $("#confirm-close").onsubmit = event => {
    event.preventDefault();
    if (confirm("Permanently close this account and remove personal food data?")) {
      accountAction("close", {current_password: $("#close-password").value}, event.submitter);
    }
  };
  const close = () => panel.close();
  ["close", "skip", "cancel"].forEach(id => $("#setup-" + id).addEventListener("click", close));
  $("#setup-signout").onclick = () => signOut();
  $("#setup-detail").onclick = () => {
    close();
    setView("taste");
  };
  for (const [id, mode] of [["register", "signup"], ["login", "login"]]) {
    $("#setup-" + id).onclick = () => {
      close();
      $("#auth-dialog").addEventListener("close", () => {
        if (signedIn()) openPanel();
      }, {once: true});
      openAuth(mode);
    };
  }
  const chips = $("#setup-chips");
  const cuisines = $("#setup-cuisines");
  const diet = $("#setup-diet");
  const allergy = $("#setup-allergy");
  const spice = $("#setup-spice");
  const message = $("#setup-message");
  const allergyFlag = "verified allergen information required";
  const list = value => [...new Set(value.split(",").map(item => item.trim()).filter(Boolean))];
  const markSelections = () => {
    const selected = list(cuisines.value);
    for (const chip of chips.children) chip.setAttribute("aria-pressed", String(selected.includes(chip.textContent)));
  };
  for (const name of ["Andhra", "Tamil", "Punjabi", "Kerala", "Bengali", "North Indian"]) {
    const chip = document.createElement("button");
    chip.type = "button";
    chip.textContent = name;
    chip.onclick = () => {
      const current = list(cuisines.value);
      cuisines.value = (current.includes(name) ? current.filter(c => c !== name) : [...current, name]).join(", ");
      markSelections();
    };
    chips.append(chip);
  }
  cuisines.oninput = markSelections;
  spice.oninput = () => {
    spice.dataset.edited = "true";
    $("#setup-score").textContent = spice.value + "/10";
    $("#setup-source").textContent = "Your selection will override the learned score.";
  };
  let generation = 0;
  let otherRestrictions = [];
  panel.oncancel = event => {
    if ($("#setup-fields").disabled) event.preventDefault();
  };
  function renderInsights(profile, events) {
    const counts = $("#setup-counts");
    counts.replaceChildren();
    const summary = [
      ["Tried", events.filter(e => e.action === "tried").length],
      ["Saved", events.filter(e => e.action === "save").length],
      ["Rejected", events.filter(e => e.action === "reject").length]
    ];
    for (const [label, count] of summary) {
      const metric = document.createElement("div");
      const value = document.createElement("strong");
      value.textContent = count;
      metric.append(value, label);
      counts.append(metric);
    }
    const learned = Object.entries(profile.feature_provenance)
      .filter(([, source]) => ["learned", "inferred"].includes(source))
      .map(([key]) => (FEATURE_LABELS[key] || key) + " " + profile.features[key] + "/10");
    $("#setup-learned").textContent = "Counts reflect your latest " + events.length + " actions. " +
      (learned.length ? "Learned scores • " + learned.join(", ") : "No learned scores yet.");
    $("#setup-likes").textContent = profile.liked_ingredients.length
      ? "Favorite ingredients • " + profile.liked_ingredients.join(", ") : "Add favorite ingredients in Taste DNA.";
  }
  async function openPanel() {
    const current = ++generation;
    $("#setup-guest").hidden = signedIn();
    $("#setup-account").hidden = true;
    $("#setup-insights").open = false;
    $("#setup-title").textContent = signedIn() ? "My account" : "Make it yours";
    $("#setup-error").textContent = "";
    message.textContent = signedIn() ? "Loading your preferences…" : "";
    panel.showModal();
    panel.scrollTop = 0;
    if (!signedIn()) return;
    try {
      const [profile, history] = await Promise.all([api("/api/v1/users/me/taste-profile"), api("/api/v1/food/history")]);
      if (current !== generation || !panel.open) return;
      $("#setup-identity").textContent = state.user.name + " · " + state.user.email;
      renderInsights(profile, history);
      cuisines.value = profile.preferred_cuisines.join(", ");
      cuisines.defaultValue = cuisines.value;
      markSelections();
      $("#setup-budget").value = $("#budget-input").value;
      $("#setup-avoid").value = profile.disliked_ingredients.join(", ");
      spice.value = profile.features.spice ?? FEATURE_DEFAULTS.spice;
      spice.dataset.edited = "false";
      $("#setup-score").textContent = knownLevel(profile, "spice") === "Unknown" ? "Unknown" : spice.value + "/10";
      $("#setup-source").textContent = featureProvenanceLabel(profile.feature_provenance.spice);
      allergy.checked = profile.dietary_restrictions.includes(allergyFlag);
      otherRestrictions = profile.dietary_restrictions.filter(item => item !== allergyFlag);
      const custom = otherRestrictions.length > 1 || (otherRestrictions.length === 1 &&
        ![...diet.options].some(option => option.value === otherRestrictions[0]));
      diet.disabled = custom;
      diet.value = custom ? "" : otherRestrictions[0] || "";
      diet.options[0].textContent = custom ? "Custom restrictions" : "No dietary preference";
      message.textContent = custom ? "Edit these existing restrictions in Taste DNA • " + otherRestrictions.join(", ") : "";
      $("#setup-account").hidden = false;
    } catch (error) {
      if (current === generation) message.textContent = error.message;
    }
  }
  launch.onclick = openPanel;
  $("#setup-form").onsubmit = async event => {
    event.preventDefault();
    const preferences = {
      preferred_cuisines: list(cuisines.value),
      disliked_ingredients: list($("#setup-avoid").value),
      dietary_restrictions: diet.disabled ? [...otherRestrictions] : [diet.value].filter(Boolean)
    };
    if (cuisines.value === cuisines.defaultValue) delete preferences.preferred_cuisines;
    if (allergy.checked) preferences.dietary_restrictions.push(allergyFlag);
    if (spice.dataset.edited === "true") preferences.features = {spice: Number(spice.value)};
    if (Object.values(preferences).some(value => Array.isArray(value) && value.length > 30)) {
      $("#setup-error").textContent = "Choose at most 30 items per field.";
      return;
    }
    $("#setup-fields").disabled = $("#setup-close").disabled = true;
    try {
      await api("/api/v1/users/me/taste-profile", {method: "PATCH", body: JSON.stringify(preferences)});
      $("#budget-input").value = $("#setup-budget").value;
      close();
      setView("discover");
      toast("Preferences saved.");
      await discover(state.lastQuery, false);
    } catch (error) {
      $("#setup-error").textContent = error.message;
    } finally {
      $("#setup-fields").disabled = $("#setup-close").disabled = false;
    }
  };
})();
