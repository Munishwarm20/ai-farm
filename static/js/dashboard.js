(() => {
  const csrf = document.querySelector('meta[name="csrf-token"]').content;
  const $ = (selector, root = document) => root.querySelector(selector);
  const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];
  const sectionNames = {
    overview: "Overview", crops: "My crops", recommend: "Crop advisor", disease: "Plant health",
    irrigation: "Irrigation", weather: "Weather", yield: "Yield outlook",
    assistant: "Farm assistant", reports: "Reports",
  };
  let irrigationChart;
  let yieldChart;

  $("#todayDate").textContent = new Intl.DateTimeFormat(undefined, {
    weekday: "short", month: "short", day: "numeric",
  }).format(new Date());

  function navigate(name) {
    $$(".content-section").forEach((section) => section.classList.toggle("active", section.id === `section-${name}`));
    $$(".side-link[data-section]").forEach((link) => link.classList.toggle("active", link.dataset.section === name));
    $("#currentCrumb").textContent = sectionNames[name] || "Overview";
    $("#sidebar").classList.remove("open");
    window.scrollTo({ top: 0, behavior: "smooth" });
  }
  $$(".side-link[data-section]").forEach((link) => link.addEventListener("click", () => navigate(link.dataset.section)));
  $$("[data-open-section]").forEach((button) => button.addEventListener("click", () => navigate(button.dataset.openSection)));
  $("#mobileMenu").addEventListener("click", () => $("#sidebar").classList.toggle("open"));

  async function api(url, options = {}) {
    const response = await fetch(url, {
      ...options,
      headers: { "X-CSRFToken": csrf, ...(options.headers || {}) },
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.error || "Something went wrong. Please try again.");
    return data;
  }
  function setError(id, message) {
    const node = $(`#${id}`);
    if (node) node.textContent = message || "";
  }
  function showResult(id, markup) {
    const node = $(`#${id}`);
    node.classList.remove("result-placeholder");
    node.innerHTML = markup;
  }
  function formValues(form) {
    return Object.fromEntries(new FormData(form).entries());
  }
  function setLoading(button, loading, text) {
    button.disabled = loading;
    if (!button.dataset.original) button.dataset.original = button.innerHTML;
    button.innerHTML = loading ? "Working…" : button.dataset.original;
    if (text) button.setAttribute("aria-label", text);
  }

  async function loadDashboard() {
    try {
      const data = await api("/api/dashboard");
      $("#statFarmers").textContent = data.farmers;
      $("#statCrops").textContent = data.crops;
      $("#statScans").textContent = data.detections;
      $("#statSoil").textContent = data.soil_records;
      renderCrops(data.crops_list);
      renderSoil(data.latest_soil);
      const activity = [...data.activity].sort((a, b) => b.date.localeCompare(a.date)).slice(0, 5);
      $("#activityList").innerHTML = activity.length ? activity.map((item) => `
        <div class="activity-item"><span class="activity-dot">${item.type === "Disease scan" ? "⌕" : "↗"}</span>
          <div><strong>${escapeHtml(item.type)}</strong><small>${escapeHtml(item.detail)}</small></div><span class="activity-date">${escapeHtml(item.date)}</span>
        </div>`).join("") : '<div class="empty-note">Your saved insights and checks will show up here.</div>';
      drawIrrigation(data.recent_irrigation);
      drawYield(data.recent_yield);
    } catch (error) {
      console.error("Could not load dashboard data:", error);
    }
  }

  function baseChartOptions() {
    return {
      responsive: true, maintainAspectRatio: false,
      plugins: { legend: { display: false }, tooltip: { backgroundColor: "#183b2c", padding: 10, titleFont: { size: 10 }, bodyFont: { size: 10 } } },
      scales: {
        x: { grid: { display: false }, border: { display: false }, ticks: { color: "#98a49a", font: { size: 8 } } },
        y: { grid: { color: "#f0f2ee" }, border: { display: false }, ticks: { color: "#98a49a", font: { size: 8 } }, beginAtZero: true },
      },
    };
  }
  function drawIrrigation(rows) {
    const empty = $("#irrigationEmpty");
    empty.style.display = rows.length ? "none" : "grid";
    if (!window.Chart || !rows.length) return;
    if (irrigationChart) irrigationChart.destroy();
    irrigationChart = new Chart($("#irrigationChart"), {
      type: "line",
      data: { labels: rows.map((row) => row.date), datasets: [
        { label: "Soil moisture (%)", data: rows.map((row) => row.moisture), borderColor: "#648b66", backgroundColor: "rgba(100,139,102,.1)", fill: true, tension: .38, pointRadius: 3, borderWidth: 2 },
        { label: "Water advised (mm)", data: rows.map((row) => row.water), borderColor: "#efad85", backgroundColor: "rgba(239,173,133,.1)", fill: false, tension: .38, pointRadius: 3, borderWidth: 2 },
      ] }, options: baseChartOptions(),
    });
  }
  function drawYield(rows) {
    const empty = $("#yieldEmpty");
    empty.style.display = rows.length ? "none" : "grid";
    if (!window.Chart || !rows.length) return;
    if (yieldChart) yieldChart.destroy();
    yieldChart = new Chart($("#yieldChart"), {
      type: "bar",
      data: { labels: rows.map((row) => row.crop), datasets: [
        { label: "Estimated yield (t)", data: rows.map((row) => row.estimated), backgroundColor: "#70916d", borderRadius: 5, maxBarThickness: 22 },
        { label: "Historical yield (t)", data: rows.map((row) => row.historical), backgroundColor: "#e9c5a9", borderRadius: 5, maxBarThickness: 22 },
      ] }, options: { ...baseChartOptions(), scales: { ...baseChartOptions().scales, x: { ...baseChartOptions().scales.x, stacked: false } } },
    });
  }
  function escapeHtml(text) {
    const node = document.createElement("span");
    node.textContent = text;
    return node.innerHTML;
  }

  function renderCrops(crops) {
    const list = $("#cropList");
    if (!list) return;
    list.classList.toggle("result-placeholder", crops.length === 0);
    list.innerHTML = crops.length ? crops.map((crop) => `
      <div class="crop-result"><div class="crop-result-top"><strong>${escapeHtml(crop.name)}</strong>
        <span class="score-pill">${Number(crop.area).toLocaleString()} ha</span></div>
        <small>${crop.planted_at ? `Planted ${escapeHtml(crop.planted_at)}` : "Planting date not recorded"}</small>
      </div>`).join("") : "Your crop records will appear here.";
  }

  function renderSoil(record) {
    const snapshot = $("#soilSnapshot");
    if (!snapshot || !record) return;
    snapshot.innerHTML = `
      <div class="soil-reading-grid">
        <div><small>NITROGEN</small><strong>${Number(record.nitrogen).toFixed(0)}</strong></div>
        <div><small>PHOSPHORUS</small><strong>${Number(record.phosphorus).toFixed(0)}</strong></div>
        <div><small>POTASSIUM</small><strong>${Number(record.potassium).toFixed(0)}</strong></div>
        <div><small>SOIL PH</small><strong>${Number(record.ph).toFixed(1)}</strong></div>
      </div>
      <small class="soil-date">Last recorded ${escapeHtml(record.recorded_at)}</small>`;
  }

  $("#cropForm").addEventListener("submit", async (event) => {
    event.preventDefault(); setError("cropError", "");
    const form = event.currentTarget;
    const button = $("button[type=submit]", form); setLoading(button, true);
    try {
      await api("/api/crops", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(formValues(form)) });
      form.reset();
      loadDashboard();
    } catch (error) { setError("cropError", error.message); }
    finally { setLoading(button, false); }
  });

  $("#recommendForm").addEventListener("submit", async (event) => {
    event.preventDefault(); setError("recommendError", "");
    const button = $("button[type=submit]", event.currentTarget); setLoading(button, true);
    try {
      const data = await api("/api/recommend", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(formValues(event.currentTarget)) });
      showResult("recommendResults", data.recommendations.map((item) => `
        <div class="crop-result"><div class="crop-result-top"><strong>${escapeHtml(item.crop)}</strong><span class="score-pill">${item.score}% match</span></div>
          <div class="score-track"><span style="width:${Math.max(0, Math.min(100, item.score))}%"></span></div>
          <ul>${item.reasons.map((reason) => `<li>${escapeHtml(reason)}</li>`).join("")}</ul>
        </div>`).join(""));
      loadDashboard();
    } catch (error) { setError("recommendError", error.message); }
    finally { setLoading(button, false); }
  });

  $("#diseaseImage").addEventListener("change", (event) => {
    const file = event.target.files[0];
    if (file) { $("#uploadTitle").textContent = "Photo selected"; $("#uploadFilename").textContent = file.name; }
  });
  $("#diseaseForm").addEventListener("submit", async (event) => {
    event.preventDefault(); setError("diseaseError", "");
    const button = $("button[type=submit]", event.currentTarget); setLoading(button, true);
    try {
      const response = await fetch("/api/disease", { method: "POST", headers: { "X-CSRFToken": csrf }, body: new FormData(event.currentTarget) });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || "Image analysis failed.");
      const confidence = data.confidence === null ? "" : `<small>Model confidence: ${(data.confidence * 100).toFixed(1)}%</small>`;
      showResult("diseaseResult", `<div class="result-highlight"><small>${escapeHtml(data.status.replaceAll("_", " ").toUpperCase())}</small><strong>${escapeHtml(data.prediction)}</strong>${confidence}<p>${escapeHtml(data.message)}</p>${data.symptoms ? `<p><b>Possible signs:</b> ${escapeHtml(data.symptoms)}</p>` : ""}${data.management ? `<p><b>General next step:</b> ${escapeHtml(data.management)}</p>` : ""}</div>`);
      loadDashboard();
    } catch (error) { setError("diseaseError", error.message); }
    finally { setLoading(button, false); }
  });

  $("#irrigationForm").addEventListener("submit", async (event) => {
    event.preventDefault(); setError("irrigationError", "");
    const button = $("button[type=submit]", event.currentTarget); setLoading(button, true);
    try {
      const data = await api("/api/irrigation", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(formValues(event.currentTarget)) });
      showResult("irrigationResult", `<div class="result-highlight"><small>SUGGESTED WATER</small><strong>${data.water_mm} mm</strong><p>${escapeHtml(data.advice)}</p></div>`);
      loadDashboard();
    } catch (error) { setError("irrigationError", error.message); }
    finally { setLoading(button, false); }
  });

  $("#weatherForm").addEventListener("submit", async (event) => {
    event.preventDefault(); setError("weatherError", "");
    const button = $("button[type=submit]", event.currentTarget); setLoading(button, true);
    try {
      const data = await api("/api/weather", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(formValues(event.currentTarget)) });
      $("#weatherResult").innerHTML = `<div class="weather-card"><span class="eyebrow">LOCAL FORECAST</span><div class="weather-place">${escapeHtml(data.city)}</div>
        <div class="weather-main"><strong class="weather-temperature">${data.temperature}°</strong><span class="weather-description">${escapeHtml(data.description)}</span></div>
        <div class="weather-metrics"><div><span>HUMIDITY</span><strong>${data.humidity}%</strong></div><div><span>RAIN · NEXT 24H</span><strong>${data.rainfall_24h_mm} mm</strong></div></div>
        ${data.alerts.map((alert) => `<div class="weather-alert">✳ &nbsp;${escapeHtml(alert)}</div>`).join("")}</div>`;
    } catch (error) { setError("weatherError", error.message); }
    finally { setLoading(button, false); }
  });

  $("#yieldForm").addEventListener("submit", async (event) => {
    event.preventDefault(); setError("yieldError", "");
    const form = event.currentTarget;
    const area = formValues(form).area;
    const button = $("button[type=submit]", form); setLoading(button, true);
    try {
      const data = await api("/api/yield", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(formValues(form)) });
      showResult("yieldResult", `<div class="result-highlight"><small>ESTIMATED TOTAL · ${escapeHtml(area)} HECTARES</small><strong>${data.estimated_yield_tons} tons</strong><p>${data.estimated_tons_per_hectare} tons/hectare · Historical comparison: ${data.historical_yield_tons} tons.</p><p>${escapeHtml(data.explanation)}</p></div>`);
      loadDashboard();
    } catch (error) { setError("yieldError", error.message); }
    finally { setLoading(button, false); }
  });

  function appendChat(role, content) {
    const node = document.createElement("div");
    node.className = `chat-message ${role}`;
    node.textContent = content;
    $("#chatMessages").append(node);
    $("#chatMessages").scrollTop = $("#chatMessages").scrollHeight;
  }
  $$(".prompt-chips button").forEach((button) => button.addEventListener("click", () => {
    $("#assistantForm [name=message]").value = button.dataset.prompt;
    $("#assistantForm").requestSubmit();
  }));
  $("#assistantForm").addEventListener("submit", async (event) => {
    event.preventDefault(); setError("assistantError", "");
    const form = event.currentTarget;
    const input = form.elements.message;
    const message = input.value.trim();
    if (!message) return;
    const button = $("button[type=submit]", form); setLoading(button, true);
    appendChat("user", message); input.value = "";
    try {
      const data = await api("/api/assistant", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ message }) });
      appendChat("assistant", data.reply);
    } catch (error) { setError("assistantError", error.message); }
    finally { setLoading(button, false); }
  });

  loadDashboard();
})();
