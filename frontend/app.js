const form = document.getElementById("briefing-form");
const resultsEl = document.getElementById("results");
const statusEl = document.getElementById("status");
const submitBtn = document.getElementById("submit-btn");
const copyBtn = document.getElementById("copy-briefing");
const downloadBtn = document.getElementById("download-json");
const printBtn = document.getElementById("print-pdf");
const generatedAtEl = document.getElementById("generated-at");
const utcNowEl = document.getElementById("utc-now");
const autoRefreshEl = document.getElementById("auto-refresh");

let lastBriefingData = null;
let autoRefreshTimer = null;
let lastAirportSnapshots = {};

const runwayChoices = [
  { label: "Runway 04", value: 40 },
  { label: "Runway 09", value: 90 },
  { label: "Runway 13", value: 130 },
  { label: "Runway 18", value: 180 },
  { label: "Runway 22", value: 220 },
  { label: "Runway 27", value: 270 },
  { label: "Runway 31", value: 310 },
  { label: "Runway 36", value: 360 },
];

hydrateInputs();
startUtcClock();
startAutoRefreshWatcher();

form.addEventListener("submit", async (e) => {
  e.preventDefault();
  await runBriefing(false);
});

copyBtn.addEventListener("click", async () => {
  if (!lastBriefingData) return;
  const text = buildPilotText(lastBriefingData);
  try {
    await navigator.clipboard.writeText(text);
    statusEl.textContent = "Briefing text copied to clipboard.";
  } catch {
    statusEl.textContent = "Clipboard write failed. Your browser may block clipboard access.";
  }
});

downloadBtn.addEventListener("click", () => {
  if (!lastBriefingData) return;
  const blob = new Blob([JSON.stringify(lastBriefingData, null, 2)], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `briefing-${new Date().toISOString().replaceAll(":", "-")}.json`;
  a.click();
  URL.revokeObjectURL(url);
});

printBtn.addEventListener("click", () => {
  if (!lastBriefingData) return;
  window.print();
});

async function runBriefing(isAutoRefresh) {
  const payload = collectPayload();
  persistInputs(payload);

  if (!payload.departure || !payload.destination) {
    statusEl.textContent = "Departure and Destination are required.";
    return;
  }

  if (!isAutoRefresh) {
    statusEl.textContent = "Generating briefing...";
    resultsEl.innerHTML = "";
  } else {
    statusEl.textContent = "Auto-refreshing briefing...";
  }

  submitBtn.disabled = true;

  try {
    const res = await fetch("/api/briefing", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });

    if (!res.ok) {
      throw new Error(`Request failed: ${res.status}`);
    }

    const data = await res.json();
    const changedMap = detectAirportChanges(data);

    lastBriefingData = data;
    copyBtn.disabled = false;
    downloadBtn.disabled = false;
    printBtn.disabled = false;

    renderBriefing(data, changedMap);

    const changedCount = Object.values(changedMap).filter(Boolean).length;
    if (isAutoRefresh && changedCount > 0) {
      statusEl.textContent = `Auto-refresh complete. ${changedCount} airport briefing(s) changed.`;
    } else {
      statusEl.textContent = `Briefing generated for ${data.airports.length} airport(s).`;
    }

    generatedAtEl.textContent = `Data generated at: ${data.generated_at_utc || "n/a"}`;
  } catch (err) {
    statusEl.textContent = `Error: ${err.message}`;
    if (!isAutoRefresh) {
      generatedAtEl.textContent = "";
    }
  } finally {
    submitBtn.disabled = false;
  }
}

function detectAirportChanges(data) {
  const changes = {};
  const nextSnapshots = {};

  for (const airport of data.airports || []) {
    const snapshot = airportSnapshot(airport);
    const prior = lastAirportSnapshots[airport.icao];
    changes[airport.icao] = !!prior && prior !== snapshot;
    nextSnapshots[airport.icao] = snapshot;
  }

  lastAirportSnapshots = nextSnapshots;
  return changes;
}

function airportSnapshot(a) {
  return JSON.stringify({
    metar_raw: a.metar_raw,
    taf_raw: a.taf_raw,
    flight_category: a.flight_category,
    risk: a.risk,
    impacts: a.notam_operational_impacts,
  });
}

function collectPayload() {
  return {
    departure: upper(document.getElementById("departure").value),
    destination: upper(document.getElementById("destination").value),
    alternate: upper(document.getElementById("alternate").value) || null,
    additional_airports: parseAdditional(document.getElementById("additional").value),
    units: getSelectedUnits(),
  };
}

function upper(v) {
  return (v || "").trim().toUpperCase();
}

function parseAdditional(v) {
  return (v || "")
    .split(",")
    .map((x) => upper(x))
    .filter(Boolean);
}

function getSelectedUnits() {
  const node = document.querySelector("input[name='units']:checked");
  return node ? node.value : "US";
}

function renderBriefing(data, changedMap) {
  resultsEl.innerHTML = "";
  for (const airport of data.airports || []) {
    const changed = changedMap?.[airport.icao] === true;
    resultsEl.appendChild(renderAirportCard(airport, data.units, changed));
  }
}

function renderAirportCard(airport, units, changed) {
  const card = document.createElement("article");
  card.className = `airport-card${changed ? " changed" : ""}`;

  const category = (airport.flight_category || "").toLowerCase();
  const badge = airport.flight_category
    ? `<span class="badge ${category}">${airport.flight_category}</span>`
    : "";

  const riskBadge = renderRiskBadge(airport.risk);

  card.innerHTML = `
    <div class="airport-head">
      <h2>${airport.icao} <span class="small">(${airport.role}) ${changed ? "[updated]" : ""}</span></h2>
      <div>${badge} ${riskBadge}</div>
    </div>

    ${renderAirportMetadata(airport.airport_metadata)}

    <h3 class="section-title">METAR</h3>
    <pre class="raw">${airport.metar_raw || "No METAR returned."}</pre>

    ${airport.metar_decoded ? renderMetarDecoded(airport.metar_decoded, units) : ""}

    <h3 class="section-title">TAF</h3>
    <pre class="raw">${airport.taf_raw || "TAF not available."}</pre>
    ${renderTimeline(airport.taf_timeline || [])}

    ${renderRunwayTool(airport)}

    <h3 class="section-title">Operational NOTAM Impacts (Sim-focused)</h3>
    ${renderNotamImpacts(airport.notam_operational_impacts || [])}
    <details>
      <summary class="small">Show raw NOTAMs (${(airport.notams || []).length})</summary>
      ${renderRawNotams(airport.notams || [])}
    </details>

    <h3 class="section-title">Operational Notes for Sim (Heuristic)</h3>
    <ul>${(airport.operational_notes || []).map((n) => `<li>${escapeHtml(n)}</li>`).join("")}</ul>

    ${renderErrors(airport.errors || [])}
  `;

  attachRunwayHandlers(card);
  return card;
}

function renderRiskBadge(risk) {
  if (!risk) return "";
  const level = String(risk.level || "").toLowerCase();
  const klass = level === "green" ? "risk-green" : level === "yellow" ? "risk-yellow" : "risk-red";
  const title = `${risk.level || "RISK"} ${risk.score ?? "?"}/100`;
  return `<span class="badge ${klass}" title="${escapeHtml((risk.reasons || []).join(", "))}">${title}</span>`;
}

function renderAirportMetadata(meta) {
  if (!meta) {
    return `<p class="small">Airport metadata not available from provider.</p>`;
  }

  const runways = (meta.runways || [])
    .slice(0, 8)
    .map((r) => `${escapeHtml(r.ident || "RWY")} ${r.length_ft ? `(${r.length_ft} ft)` : ""}`)
    .join(", ") || "n/a";

  const pref = (meta.preferred_runways || [])
    .map((r) => `${escapeHtml(r.ident || "RWY")} (hdg ${r.heading}, score ${r.wind_alignment_score})`)
    .join("; ") || "n/a";

  return `
    <h3 class="section-title">Airport / Runway Metadata</h3>
    <div class="data-grid">
      <div class="data-item"><span class="k">Airport Name</span>${escapeHtml(meta.name || "n/a")}</div>
      <div class="data-item"><span class="k">Elevation</span>${meta.elevation_ft != null ? `${meta.elevation_ft} ft` : "n/a"}</div>
      <div class="data-item"><span class="k">ILS Available</span>${meta.has_ils ? "Likely yes" : "Unknown/No"}</div>
      <div class="data-item"><span class="k">Coordinates</span>${fmtCoord(meta.latitude, meta.longitude)}</div>
      <div class="data-item"><span class="k">Runways</span>${runways}</div>
      <div class="data-item"><span class="k">Preferred by Wind</span>${pref}</div>
    </div>
  `;
}

function renderMetarDecoded(d, units) {
  const wind = d.wind || {};
  const windDir = wind.direction === null ? (wind.is_calm ? "Calm" : "Variable") : `${wind.direction} deg`;
  const windSpeed = wind.speed_kt != null ? `${wind.speed_kt} kt` : "n/a";
  const windGust = wind.gust_kt != null ? `G${wind.gust_kt} kt` : "";

  const vis = units === "METRIC"
    ? (d.visibility_m != null ? `${d.visibility_m} m` : "n/a")
    : (d.visibility_sm != null ? `${d.visibility_sm} SM` : "n/a");

  const alt = units === "METRIC"
    ? (d.qnh_hpa != null ? `${d.qnh_hpa} hPa` : (d.altimeter_inhg != null ? `${Math.round(d.altimeter_inhg * 33.8639)} hPa` : "n/a"))
    : (d.altimeter_inhg != null ? `${d.altimeter_inhg.toFixed(2)} inHg` : (d.qnh_hpa != null ? `${(d.qnh_hpa / 33.8639).toFixed(2)} inHg` : "n/a"));

  const clouds = (d.clouds || []).map((c) => `${c.cover}${c.height_ft ? c.height_ft : ""}`).join(", ") || "n/a";

  const weather = (d.weather_decoded || []).join(", ") || "None";

  return `
    <div class="data-grid">
      <div class="data-item"><span class="k">Obs Time (Z)</span>${d.observation_time_z || "n/a"}</div>
      <div class="data-item"><span class="k">Wind</span>${windDir} ${windSpeed} ${windGust}</div>
      <div class="data-item"><span class="k">Visibility</span>${vis}</div>
      <div class="data-item"><span class="k">Weather</span>${weather}</div>
      <div class="data-item"><span class="k">Clouds</span>${clouds}</div>
      <div class="data-item"><span class="k">Ceiling</span>${d.ceiling_ft != null ? `${d.ceiling_ft} ft` : "none"}</div>
      <div class="data-item"><span class="k">Temp / Dewpoint</span>${fmtTemp(d.temperature_c, units)} / ${fmtTemp(d.dewpoint_c, units)}</div>
      <div class="data-item"><span class="k">Altimeter / QNH</span>${alt}</div>
    </div>
    <p class="small"><strong>Remarks:</strong> ${escapeHtml(d.remarks_raw || "none")}</p>
    ${(d.remarks_decoded || []).length ? `<ul>${d.remarks_decoded.map((x) => `<li>${escapeHtml(x)}</li>`).join("")}</ul>` : ""}
  `;
}

function renderTimeline(timeline) {
  if (!timeline.length) {
    return `<p class="small">TAF timeline unavailable.</p>`;
  }
  const items = timeline
    .map((t) => `<li>${escapeHtml(t.summary || `${t.label} ${t.time_range}`)}</li>`)
    .join("");
  return `<ul class="timeline">${items}</ul>`;
}

function renderNotamImpacts(impacts) {
  if (!impacts.length) {
    return `<p class="small">No major sim-operational NOTAM impacts detected.</p>`;
  }
  return `<ul>${impacts.map((i) => `<li>${escapeHtml(i)}</li>`).join("")}</ul>`;
}

function renderRawNotams(notams) {
  if (!notams.length) {
    return `<p class="small">No NOTAMs returned by provider.</p>`;
  }
  return `<ul>${notams.map((n) => `<li>${escapeHtml(n.id || "NOTAM")}: ${escapeHtml(n.text || "")}</li>`).join("")}</ul>`;
}

function renderRunwayTool(airport) {
  const wind = airport.metar_decoded?.wind || {};
  const speed = wind.speed_kt ?? "";
  const dir = wind.direction ?? "";
  const tafBlocks = (airport.taf_timeline || [])
    .map((b, i) => {
      const d = b.wind?.direction;
      const s = b.wind?.speed_kt;
      if (s == null) return "";
      const label = `${b.label || "BLK"} ${b.time_range || ""} (${d == null ? "VRB" : d}@${s})`;
      return `<option value="${i}">${escapeHtml(label)}</option>`;
    })
    .join("");

  return `
    <h3 class="section-title">Runway Wind Components</h3>
    <div class="runway-row">
      <label>Runway Heading<input class="rw-heading" type="number" min="1" max="360" placeholder="280" /></label>
      <label>Runway Number<input class="rw-number" type="number" min="1" max="36" placeholder="28" /></label>
      <label>Common<select class="rw-common"><option value="">Select...</option>${runwayChoices.map((r) => `<option value="${r.value}">${r.label}</option>`).join("")}</select></label>
      <label>Wind Dir<input class="wind-dir" type="number" min="0" max="360" value="${dir}" /></label>
      <label>Wind Speed<input class="wind-speed" type="number" min="0" value="${speed}" /></label>
      <label>TAF Wind<select class="taf-wind"><option value="">Use METAR wind</option>${tafBlocks}</select></label>
      <button type="button" class="compute-runway">Compute</button>
    </div>
    <p class="small runway-result"></p>
  `;
}

function attachRunwayHandlers(card) {
  const common = card.querySelector(".rw-common");
  if (common) {
    common.addEventListener("change", () => {
      const headingInput = card.querySelector(".rw-heading");
      if (common.value) headingInput.value = common.value;
    });
  }

  const tafWind = card.querySelector(".taf-wind");
  if (tafWind) {
    tafWind.addEventListener("change", () => {
      const idx = asInt(tafWind.value);
      if (idx == null || !lastBriefingData) return;

      const icao = card.querySelector("h2")?.textContent?.split(" ")[0];
      const airport = lastBriefingData.airports.find((a) => a.icao === icao);
      const block = airport?.taf_timeline?.[idx];
      if (!block || !block.wind) return;

      card.querySelector(".wind-dir").value = block.wind.direction ?? "";
      card.querySelector(".wind-speed").value = block.wind.speed_kt ?? "";
    });
  }

  const btn = card.querySelector(".compute-runway");
  if (!btn) return;
  btn.addEventListener("click", async () => {
    const body = {
      runway_heading: asInt(card.querySelector(".rw-heading").value),
      runway_number: asInt(card.querySelector(".rw-number").value),
      wind_dir: asInt(card.querySelector(".wind-dir").value),
      wind_speed: asInt(card.querySelector(".wind-speed").value),
    };

    const result = card.querySelector(".runway-result");
    result.textContent = "Computing...";

    try {
      const res = await fetch("/api/runway-components", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      const data = await res.json();
      if (data.error) {
        result.textContent = data.error;
        return;
      }

      if (data.note) {
        result.textContent = data.note;
        return;
      }

      result.textContent = `Headwind ${data.headwind_kt} kt, Tailwind ${data.tailwind_kt} kt, Crosswind ${data.crosswind_kt} kt from ${data.crosswind_from}.`;
    } catch (err) {
      result.textContent = `Error: ${err.message}`;
    }
  });
}

function renderErrors(errors) {
  if (!errors.length) return "";
  return `<ul class="errors">${errors.map((e) => `<li>${escapeHtml(e.code)}: ${escapeHtml(e.message)}</li>`).join("")}</ul>`;
}

function fmtTemp(c, units) {
  if (c == null) return "n/a";
  if (units === "METRIC") return `${c} C`;
  return `${Math.round((c * 9) / 5 + 32)} F`;
}

function fmtCoord(lat, lon) {
  if (lat == null || lon == null) return "n/a";
  return `${lat}, ${lon}`;
}

function asInt(v) {
  if (v === "" || v == null) return null;
  const n = Number(v);
  return Number.isNaN(n) ? null : Math.round(n);
}

function escapeHtml(s) {
  return String(s)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

function buildPilotText(data) {
  const lines = [];
  lines.push(`Flight-Sim Weather Briefing (${data.generated_at_utc || "n/a"})`);
  lines.push(`Units: ${data.units}`);
  lines.push("");

  for (const a of data.airports || []) {
    lines.push(`${a.icao} (${a.role}) ${a.flight_category ? "- " + a.flight_category : ""}`);
    if (a.risk) {
      lines.push(`Risk: ${a.risk.level} ${a.risk.score}/100 (${a.risk.summary})`);
    }

    lines.push(`METAR: ${a.metar_raw || "N/A"}`);
    lines.push(`TAF: ${a.taf_raw || "N/A"}`);

    if (a.airport_metadata) {
      lines.push(
        `Metadata: Elev ${a.airport_metadata.elevation_ft || "n/a"} ft, ILS ${a.airport_metadata.has_ils ? "likely" : "unknown"}`
      );
    }

    if (a.notam_operational_impacts?.length) {
      lines.push("NOTAM impacts:");
      for (const i of a.notam_operational_impacts) {
        lines.push(`- ${i}`);
      }
    }

    if (a.operational_notes?.length) {
      lines.push("Operational Notes:");
      for (const n of a.operational_notes) {
        lines.push(`- ${n}`);
      }
    }

    if (a.errors?.length) {
      lines.push("Errors:");
      for (const e of a.errors) {
        lines.push(`- ${e.code}: ${e.message}`);
      }
    }

    lines.push("");
  }

  return lines.join("\n");
}

function persistInputs(payload) {
  localStorage.setItem("briefing_inputs", JSON.stringify(payload));
}

function hydrateInputs() {
  const raw = localStorage.getItem("briefing_inputs");
  if (!raw) return;

  try {
    const d = JSON.parse(raw);
    if (d.departure) document.getElementById("departure").value = d.departure;
    if (d.destination) document.getElementById("destination").value = d.destination;
    if (d.alternate) document.getElementById("alternate").value = d.alternate;
    if (Array.isArray(d.additional_airports)) {
      document.getElementById("additional").value = d.additional_airports.join(", ");
    }

    const units = d.units === "METRIC" ? "METRIC" : "US";
    const node = document.querySelector(`input[name='units'][value='${units}']`);
    if (node) node.checked = true;
  } catch {
    // Ignore malformed local storage values.
  }
}

function startUtcClock() {
  const refresh = () => {
    const now = new Date().toISOString().slice(11, 19) + "Z";
    utcNowEl.textContent = now;
  };
  refresh();
  setInterval(refresh, 1000);
}

function startAutoRefreshWatcher() {
  autoRefreshEl.addEventListener("change", () => {
    configureAutoRefresh();
  });
  configureAutoRefresh();
}

function configureAutoRefresh() {
  if (autoRefreshTimer) {
    clearInterval(autoRefreshTimer);
    autoRefreshTimer = null;
  }

  const minutes = Number(autoRefreshEl.value || 0);
  if (!minutes || minutes <= 0) {
    return;
  }

  const ms = minutes * 60 * 1000;
  autoRefreshTimer = setInterval(() => {
    if (!submitBtn.disabled) {
      runBriefing(true);
    }
  }, ms);
}
