const state = { bins: [], alerts: [], map: null, markers: [], chart: null, latestPlan: null, city: "" };
const $ = (selector) => document.querySelector(selector);
<<<<<<< HEAD
const MAX_SCAN_BYTES = 10 * 1024 * 1024;
const SCAN_EXTENSIONS = new Set([".jpg", ".jpeg", ".png", ".webp"]);
let selectedScanFile = null;
let scanPreviewUrl = null;
=======
>>>>>>> origin/master

function showToast(message, isError = false) {
  const toast = $("#toast");
  toast.textContent = message;
  toast.classList.toggle("error", isError);
  toast.classList.add("visible");
  window.setTimeout(() => toast.classList.remove("visible"), 3200);
}

async function api(url, options = {}) {
  const response = await fetch(url, options);
  const contentType = response.headers.get("content-type") || "";
  const body = contentType.includes("application/json") ? await response.json() : await response.text();
  if (!response.ok) throw new Error(body.error || `Request failed (${response.status}).`);
  return body;
}

function relativeTime(value) {
  if (!value) return "Never";
  const minutes = Math.max(0, Math.floor((Date.now() - new Date(value).getTime()) / 60000));
  if (minutes < 1) return "Just now";
  if (minutes < 60) return `${minutes}m ago`;
  const hours = Math.floor(minutes / 60);
  return hours < 24 ? `${hours}h ago` : `${Math.floor(hours / 24)}d ago`;
}

function initMap() {
  if (!window.L || state.map) return;
  state.map = L.map("map", { zoomControl: true }).setView([17.385, 78.4867], 13);
  L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
    attribution: "&copy; OpenStreetMap contributors",
    maxZoom: 19,
  }).addTo(state.map);
}

function markerColor(bin) {
  if (!bin.online || bin.status === "Critical") return "#d9675d";
  if (bin.status === "Warning") return "#e3a34b";
  return "#43a56b";
}

function renderMap() {
  initMap();
  if (!state.map) return;
  state.markers.forEach((marker) => marker.remove());
  state.markers = state.bins.map((bin) => {
    const marker = L.circleMarker([bin.lat, bin.lon], {
      radius: bin.status === "Critical" ? 9 : 7,
      color: "#fff",
      weight: 2,
      fillColor: markerColor(bin),
      fillOpacity: 0.95,
    }).bindPopup(`<b>${escapeHtml(bin.device_id)}</b><br>${escapeHtml(bin.zone)} · ${bin.fill_pct}% full<br>${bin.weight_kg} kg · ${bin.status}`);
    marker.addTo(state.map);
    return marker;
  });
  if (state.bins.length) {
    const bounds = L.latLngBounds(state.bins.map((bin) => [bin.lat, bin.lon]));
    state.map.fitBounds(bounds.pad(0.16), { maxZoom: 14 });
  }
}

function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, (character) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  })[character]);
}

function renderBins() {
  const filter = $("#bin-filter").value;
  const filtered = state.bins.filter((bin) => filter === "all" || bin.status === filter);
  const rows = filtered.slice(0, 8).map((bin) => {
    const statusClass = bin.online ? bin.status.toLowerCase() : "offline";
    const fillClass = bin.status === "Critical" ? "critical-fill" : bin.status === "Warning" ? "warning-fill" : "";
    const status = bin.online ? bin.status : "Offline";
    return `<tr>
      <td>${escapeHtml(bin.device_id)}<span class="zone-label">${escapeHtml(bin.zone)}</span></td>
      <td class="fill-cell"><div class="fill-number"><span>${bin.fill_pct}%</span><span>100%</span></div><div class="fill-track"><i class="${fillClass}" style="width:${Math.min(100, bin.fill_pct)}%"></i></div></td>
      <td>${bin.weight_kg} kg</td>
      <td><span class="status-pill ${statusClass}">${status}</span></td>
      <td>${relativeTime(bin.last_seen_at)}</td>
      <td><button class="collect-button" data-collect="${bin.id}">Collect</button></td>
    </tr>`;
  });
  $("#bin-table").innerHTML = rows.join("") || '<tr><td colspan="6" class="empty-state">No bins match this filter.</td></tr>';
  $("#chart-total").textContent = `${state.bins.length} bins`;
  renderChart();
}

function renderChart() {
  if (!window.Chart) return;
  const bins = state.bins.slice(0, 12);
  const canvas = $("#fill-chart");
  if (state.chart) state.chart.destroy();
  state.chart = new Chart(canvas, {
    type: "bar",
    data: {
      labels: bins.map((bin) => bin.device_id.replace("BIN-", "")),
      datasets: [{
        data: bins.map((bin) => bin.fill_pct),
        backgroundColor: bins.map((bin) => bin.status === "Critical" ? "#d9675d" : bin.status === "Warning" ? "#e3a34b" : "#62af7d"),
        borderRadius: 4,
        barPercentage: 0.7,
      }],
    },
    options: {
      maintainAspectRatio: false,
      plugins: { legend: { display: false }, tooltip: { callbacks: { label: (context) => `${context.raw}% full` } } },
      scales: {
        x: { grid: { display: false }, ticks: { color: "#929b95", font: { size: 8 } }, border: { display: false } },
        y: { min: 0, max: 100, ticks: { stepSize: 25, color: "#a1a9a3", font: { size: 8 }, callback: (value) => `${value}%` }, grid: { color: "#f0f2f0" }, border: { display: false } },
      },
    },
  });
}

function renderAlerts() {
  const alerts = state.alerts.slice(0, 5);
  $("#nav-alert-count").textContent = state.alerts.length;
  $("#alert-count").textContent = state.alerts.length;
  $("#kpi-alerts").textContent = state.alerts.length;
  $("#alert-list").innerHTML = alerts.map((alert) => {
    const isWarning = alert.severity !== "critical";
    const title = alert.alert_type.replaceAll("_", " ");
    return `<div class="alert-item"><span class="alert-symbol ${isWarning ? "warning" : ""}">${isWarning ? "!" : "⌁"}</span><div class="alert-copy"><b>${escapeHtml(title)} · ${escapeHtml(alert.device_id || "Network")}</b><small>${escapeHtml(alert.message)}<br>${relativeTime(alert.created_at)}</small></div></div>`;
  }).join("") || '<div class="empty-state">No active alerts. The network is looking good.</div>';
}

async function refreshDashboard() {
  const query = state.city ? `?city=${encodeURIComponent(state.city)}` : "";
  const data = await api(`/api/dashboard${query}`);
  state.city = data.selected_city || "";
  state.bins = data.bins;
  state.alerts = data.alerts;
  $("#city-select").innerHTML = data.cities.map((city) => `<option value="${escapeHtml(city)}">${escapeHtml(city)}</option>`).join("");
  $("#city-select").value = state.city;
  $("#kpi-bins").textContent = data.summary.total_bins;
  $("#kpi-critical").textContent = data.bins.filter((bin) => bin.fill_pct >= 70 || bin.gas_ppm >= 1000).length;
  renderBins();
  renderMap();
  renderAlerts();
}

function renderRoute(plan) {
  state.latestPlan = plan;
  $("#kpi-distance").textContent = `${plan.total_distance_km.toFixed(1)} km`;
  const routeSummaries = plan.routes.map((route) => {
    const stops = route.stops.map((stop, index) => `${index + 1}. ${escapeHtml(stop.device_id)}`).join(" → ");
    const navigation = (route.navigation_segments || []).map((url, index) =>
      `<a href="${escapeHtml(url)}" target="_blank" rel="noopener noreferrer">${index ? `Continue ${index + 1}` : "Navigate"} ↗</a>`
    ).join("");
    return `<div class="route-summary"><div><b>${escapeHtml(route.truck_id)}</b>: ${stops || "No assigned stops"} · ${route.load_kg} / ${route.capacity_kg} kg · ${route.distance_km} km</div><div class="route-navigation">${navigation}</div></div>`;
  });
  $("#route-result").innerHTML = `<b>${escapeHtml(plan.city || state.city)}</b> · ${plan.visited_bins} bins assigned · ${plan.unassigned_bin_ids.length} unassigned · ${plan.total_distance_km} km · ${plan.fuel_l} L fuel · ${plan.co2_kg} kg CO₂${routeSummaries.length ? `<hr>${routeSummaries.join("")}` : ""}<small> · ${escapeHtml(plan.distance_basis)}</small>`;
  $("#route-result").classList.remove("hidden");
  if (state.map && plan.routes.length) {
    state.map.eachLayer((layer) => {
      if (layer instanceof L.Polyline && !(layer instanceof L.Polygon)) state.map.removeLayer(layer);
    });
    plan.routes.forEach((route, index) => {
      const points = [plan.depot, ...route.stops.map((stop) => [stop.lat, stop.lon]), plan.depot];
      L.polyline(points, { color: ["#327b53", "#d18b3b", "#527fbd"][index % 3], weight: 3, opacity: 0.75, dashArray: "6 5" }).addTo(state.map);
    });
  }
}

<<<<<<< HEAD
function setScanFeedback(message, isError = false) {
  const feedback = $("#scan-feedback");
  feedback.textContent = message;
  feedback.classList.toggle("error", isError);
  feedback.classList.toggle("hidden", !message);
}

function resetScanSelection({ clearInput = true, clearResult = true } = {}) {
  selectedScanFile = null;
  if (clearInput) $("#scan-image").value = "";
  if (scanPreviewUrl) URL.revokeObjectURL(scanPreviewUrl);
  scanPreviewUrl = null;
  $("#scan-preview-image").removeAttribute("src");
  $("#scan-file-preview").classList.add("hidden");
  $("#scan-dropzone").classList.remove("drag-over", "has-file", "hidden");
  $("#scan-submit").disabled = true;
  if (clearResult) {
    $("#scan-result").classList.add("hidden");
    $("#scan-result").replaceChildren();
  }
}

function selectScanFile(file, { clearInput = false } = {}) {
  if ($("#scan-form").getAttribute("aria-busy") === "true") return;
  resetScanSelection({ clearInput });
  setScanFeedback("");
  if (!file) return;

  const extension = `.${file.name.split(".").pop().toLowerCase()}`;
  if (!SCAN_EXTENSIONS.has(extension)) {
    $("#scan-image").value = "";
    setScanFeedback("Choose a JPG, PNG or WebP image.");
    return;
  }
  if (!file.size) {
    $("#scan-image").value = "";
    setScanFeedback("That image is empty. Choose another file.");
    return;
  }
  if (file.size > MAX_SCAN_BYTES) {
    $("#scan-image").value = "";
    setScanFeedback("This image is larger than 10 MB. Choose a smaller file.");
    return;
  }

  selectedScanFile = file;
  scanPreviewUrl = URL.createObjectURL(file);
  $("#scan-preview-image").src = scanPreviewUrl;
  $("#scan-file-name").textContent = file.name;
  $("#scan-file-size").textContent = file.size < 1024 * 1024
    ? `${Math.max(1, Math.round(file.size / 1024))} KB · Ready to analyze`
    : `${(file.size / (1024 * 1024)).toFixed(1)} MB · Ready to analyze`;
  $("#scan-dropzone").classList.remove("drag-over");
  $("#scan-dropzone").classList.add("has-file");
  $("#scan-dropzone").classList.add("hidden");
  $("#scan-file-preview").classList.remove("hidden");
  $("#scan-submit").disabled = false;
  $("#scan-result").classList.add("hidden");
  $("#scan-result").replaceChildren();
}

function renderScanResult(result) {
  const confidence = Math.max(0, Math.min(100, Math.round(Number(result.confidence) * 100) || 0));
  const needsReview = result.manual_sort_required;
  const scanId = result.scan && result.scan.id ? ` · Scan #${escapeHtml(result.scan.id)}` : "";
  const output = $("#scan-result");
  output.classList.toggle("needs-review", needsReview);
  output.innerHTML = `
    <div class="scan-result-heading">
      <div><span class="scan-result-kicker">SAVED PREDICTION${scanId}</span><h3>${escapeHtml(result.waste_class)}</h3></div>
      <span class="scan-review-badge ${needsReview ? "review" : "confident"}">${needsReview ? "Manual review" : "Confidence passed"}</span>
    </div>
    <div class="scan-confidence">
      <div class="scan-confidence-label"><span>Model confidence</span><b>${confidence}%</b></div>
      <div class="scan-confidence-track" role="meter" aria-label="Model confidence" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${confidence}"><span style="width:${confidence}%"></span></div>
    </div>
    <div class="scan-result-details">
      <div><small>Suggested destination</small><b>${escapeHtml(result.compartment)}</b></div>
      <div><small>Classifier</small><b>${escapeHtml(result.model_name)}</b></div>
    </div>
    <p class="scan-result-message">${escapeHtml(result.message)}</p>
    <button id="scan-again" class="scan-again-button" type="button">Scan another item <span aria-hidden="true">↻</span></button>
  `;
  output.classList.remove("hidden");
  $("#scan-again").addEventListener("click", () => {
    setScanFeedback("");
    resetScanSelection();
    $("#scan-image").focus();
  });
}

=======
>>>>>>> origin/master
$("#today-label").textContent = new Intl.DateTimeFormat(undefined, { weekday: "short", month: "short", day: "numeric" }).format(new Date());
api("/api/health").then((health) => {
  const status = $("#classifier-status");
  if (health.waste_classifier_loaded) {
<<<<<<< HEAD
    status.textContent = `Model ready · ${health.waste_classifier}`;
    status.classList.add("is-ready");
    status.classList.remove("unavailable");
  } else {
    status.textContent = "Model unavailable · scans can still be saved for manual review.";
    status.classList.add("unavailable");
    status.classList.remove("is-ready");
  }
}).catch((error) => {
  const status = $("#classifier-status");
  status.textContent = `Model status unavailable: ${error.message}`;
  status.classList.add("unavailable");
  status.classList.remove("is-ready");
=======
    status.textContent = `Classifier ready · ${health.waste_classifier}`;
  } else {
    status.textContent = "No trained classifier loaded. Restart after training the Kaggle model.";
    status.classList.add("unavailable");
  }
}).catch((error) => {
  $("#classifier-status").textContent = `Classifier status unavailable: ${error.message}`;
  $("#classifier-status").classList.add("unavailable");
>>>>>>> origin/master
});
$("#refresh-button").addEventListener("click", () => refreshDashboard().catch((error) => showToast(error.message, true)));
$("#register-toggle").addEventListener("click", () => $("#register-form").classList.toggle("hidden"));
$("#bin-filter").addEventListener("change", renderBins);
$("#view-all-button").addEventListener("click", () => {
  $("#bin-filter").value = "all";
  $("#bin-table").innerHTML = state.bins.map((bin) => {
    const statusClass = bin.online ? bin.status.toLowerCase() : "offline";
    const status = bin.online ? bin.status : "Offline";
    return `<tr><td>${escapeHtml(bin.device_id)}<span class="zone-label">${escapeHtml(bin.zone)}</span></td><td class="fill-cell"><div class="fill-number"><span>${bin.fill_pct}%</span><span>100%</span></div><div class="fill-track"><i style="width:${bin.fill_pct}%"></i></div></td><td>${bin.weight_kg} kg</td><td><span class="status-pill ${statusClass}">${status}</span></td><td>${relativeTime(bin.last_seen_at)}</td><td><button class="collect-button" data-collect="${bin.id}">Collect</button></td></tr>`;
  }).join("");
});

$("#register-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const values = Object.fromEntries(new FormData(event.currentTarget));
  values.lat = Number(values.lat);
  values.lon = Number(values.lon);
  values.city = state.city;
  try {
    await api("/api/bins", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(values) });
    event.currentTarget.reset();
    event.currentTarget.classList.add("hidden");
    showToast("Bin registered. Send telemetry to bring it online.");
    await refreshDashboard();
  } catch (error) { showToast(error.message, true); }
});

$("#route-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const values = Object.fromEntries(new FormData(event.currentTarget));
  values.truck_count = Number(values.truck_count);
  values.capacity_kg = Number(values.capacity_kg);
  values.fill_threshold = Number(values.fill_threshold);
  values.city = state.city;
  try {
    const result = await api("/api/routes/plan", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(values) });
    renderRoute(result.route_plan);
    showToast("Routes optimized and saved.");
  } catch (error) { showToast(error.message, true); }
});

$("#city-select").addEventListener("change", () => {
  state.city = $("#city-select").value;
  state.latestPlan = null;
  $("#route-result").classList.add("hidden");
  if (state.map) {
    state.map.eachLayer((layer) => {
      if (layer instanceof L.Polyline && !(layer instanceof L.Polygon)) state.map.removeLayer(layer);
    });
  }
  refreshDashboard().catch((error) => showToast(error.message, true));
});

$("#plan-top-button").addEventListener("click", () => {
  $("#route-planner").scrollIntoView({ behavior: "smooth", block: "center" });
  $("#route-form").requestSubmit();
});

<<<<<<< HEAD
const scanInput = $("#scan-image");
const scanDropzone = $("#scan-dropzone");
scanInput.addEventListener("change", () => selectScanFile(scanInput.files[0]));
$("#scan-remove-image").addEventListener("click", () => {
  setScanFeedback("");
  resetScanSelection();
  scanInput.focus();
});
["dragenter", "dragover"].forEach((eventName) => {
  scanDropzone.addEventListener(eventName, (event) => {
    event.preventDefault();
    scanDropzone.classList.add("drag-over");
  });
});
scanDropzone.addEventListener("dragleave", (event) => {
  event.preventDefault();
  if (!scanDropzone.contains(event.relatedTarget)) scanDropzone.classList.remove("drag-over");
});
scanDropzone.addEventListener("drop", (event) => {
  event.preventDefault();
  if ($("#scan-form").getAttribute("aria-busy") === "true") return;
  selectScanFile(event.dataTransfer.files[0], { clearInput: true });
=======
$("#scan-image").addEventListener("change", (event) => {
  const file = event.target.files[0];
  if (file) $(".upload-zone b").textContent = file.name;
>>>>>>> origin/master
});

$("#scan-form").addEventListener("submit", async (event) => {
  event.preventDefault();
<<<<<<< HEAD
  const scanForm = event.currentTarget;
  if (!selectedScanFile || scanForm.getAttribute("aria-busy") === "true") return;
  setScanFeedback("");
  $("#scan-result").classList.add("hidden");
  scanForm.setAttribute("aria-busy", "true");
  const submitButton = $("#scan-submit");
  submitButton.disabled = true;
  scanInput.disabled = true;
  $("#scan-remove-image").disabled = true;
  submitButton.innerHTML = '<span class="scan-spinner" aria-hidden="true"></span><span>Analyzing…</span>';
  const formData = new FormData();
  formData.append("image", selectedScanFile, selectedScanFile.name);
  try {
    const result = await api("/api/classify", { method: "POST", body: formData });
    renderScanResult(result);
  } catch (error) {
    setScanFeedback(error.message, true);
  } finally {
    scanForm.setAttribute("aria-busy", "false");
    scanInput.disabled = false;
    $("#scan-remove-image").disabled = false;
    submitButton.disabled = !selectedScanFile;
    submitButton.innerHTML = '<span>Analyze image</span><span aria-hidden="true">↗</span>';
  }
=======
  try {
    const result = await api("/api/classify", { method: "POST", body: new FormData(event.currentTarget) });
    $("#scan-result").innerHTML = `<b>${escapeHtml(result.waste_class)}</b> · ${Math.round(result.confidence * 100)}% confidence · ${escapeHtml(result.compartment)}<br>${escapeHtml(result.model_name)} · ${escapeHtml(result.message)}`;
    $("#scan-result").classList.remove("hidden");
  } catch (error) { showToast(error.message, true); }
>>>>>>> origin/master
});

document.addEventListener("click", async (event) => {
  const button = event.target.closest("[data-collect]");
  if (!button) return;
  const binId = Number(button.dataset.collect);
  const route = state.latestPlan?.routes.find((item) => item.stops.some((stop) => stop.bin_id === binId));
  const payload = { bin_id: binId };
  if (route) {
    payload.truck_id = route.truck_id;
    payload.route_plan_id = state.latestPlan.id;
  }
  try {
    await api("/api/collections", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
    showToast("Collection logged; bin fill was reset.");
    await refreshDashboard();
  } catch (error) { showToast(error.message, true); }
});

if (window.L) initMap();
refreshDashboard().catch((error) => showToast(error.message, true));
