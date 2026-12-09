(() => {
  "use strict";

  const STORAGE = { unit: "skyline:unit", city: "skyline:last-city" };
  const DEFAULT_UNIT = "metric";

  const state = {
    unit: DEFAULT_UNIT,
    place: null,
    weather: null,
    favorites: [],
    favoriteLimit: 10,
    exports: [],
    history: [],
    suggestions: [],
    activeSuggestion: -1,
    suggestionQuery: "",
    geocodeToken: 0,
    chart: null,
    busy: false,
  };

  const $ = (id) => document.getElementById(id);
  const els = {
    form: $("search-form"),
    input: $("search-input"),
    suggestions: $("suggestions"),
    quickCities: $("quick-cities"),
    placeholder: $("weather-placeholder"),
    content: $("weather-content"),
    progress: $("progress"),
    cityName: $("city-name"),
    cityCountry: $("city-country"),
    localTime: $("local-time"),
    currentIcon: $("current-icon"),
    currentTemp: $("current-temp"),
    currentUnit: $("current-unit"),
    currentDesc: $("current-desc"),
    currentFeels: $("current-feels"),
    metricGrid: $("metric-grid"),
    favoriteToggle: $("favorite-toggle"),
    chartTag: $("chart-tag"),
    chartCanvas: $("hourly-chart"),
    dailyGrid: $("daily-grid"),
    favoritesGrid: $("favorites-grid"),
    favoritesCount: $("favorites-count"),
    favoritesEmpty: $("favorites-empty"),
    exportsList: $("exports-list"),
    exportsEmpty: $("exports-empty"),
    exportJson: $("export-json"),
    exportCsv: $("export-csv"),
    historyList: $("history-list"),
    historyEmpty: $("history-empty"),
    toasts: $("toasts"),
  };

  /* ------------------------------------------------------------- utilities */

  function esc(value) {
    return String(value ?? "")
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;")
      .replaceAll("'", "&#39;");
  }

  function fmt(value, digits = 0) {
    if (value === null || value === undefined || Number.isNaN(Number(value))) return "—";
    return Number(value).toFixed(digits);
  }

  function pct(value) {
    return value === null || value === undefined ? "—" : `${Math.round(Number(value))}%`;
  }

  function placeSubtitle(name, admin1, country) {
    const city = String(name || "").toLowerCase();
    return [admin1, country]
      .filter(Boolean)
      .filter((part) => String(part).toLowerCase() !== city)
      .join(", ");
  }

  function timeOnly(value) {
    return typeof value === "string" && value.includes("T") ? value.slice(11, 16) : "—";
  }

  function formatLocalTime(iso) {
    if (typeof iso !== "string" || !iso.includes("T")) return "";
    const [datePart, timePart = ""] = iso.split("T");
    const date = new Date(`${datePart}T12:00:00Z`);
    if (Number.isNaN(date.getTime())) return iso;
    const weekday = date.toLocaleDateString(undefined, { weekday: "short", timeZone: "UTC" });
    const month = date.toLocaleDateString(undefined, { month: "short", timeZone: "UTC" });
    return `${weekday}, ${date.getUTCDate()} ${month} · ${timePart.slice(0, 5)}`;
  }

  function weekdayName(iso) {
    const date = new Date(`${iso}T12:00:00Z`);
    if (Number.isNaN(date.getTime())) return iso;
    return date.toLocaleDateString(undefined, { weekday: "short", timeZone: "UTC" });
  }

  function shortDate(iso) {
    const date = new Date(`${iso}T12:00:00Z`);
    if (Number.isNaN(date.getTime())) return "";
    return `${date.getUTCDate()}/${date.getUTCMonth() + 1}`;
  }

  function bytes(size) {
    if (!Number.isFinite(Number(size))) return "";
    const kb = Number(size) / 1024;
    return kb < 1024 ? `${kb.toFixed(1)} KB` : `${(kb / 1024).toFixed(1)} MB`;
  }

  /* -------------------------------------------------------------- sky theme */

  function skyFor(current) {
    const code = Number(current?.weather_code);
    const day = current?.is_day !== false;
    let sky = "overcast";
    if (code === 0) sky = "clear";
    else if (code === 1 || code === 2) sky = "partly";
    else if (code === 3) sky = "overcast";
    else if (code === 45 || code === 48) sky = "fog";
    else if ((code >= 51 && code <= 57) || code === 77) sky = "drizzle";
    else if ((code >= 61 && code <= 67) || (code >= 80 && code <= 82)) sky = "rain";
    else if ((code >= 71 && code <= 75) || (code >= 85 && code <= 86)) sky = "snow";
    else if (code >= 95) sky = "thunder";
    if (!day && (sky === "clear" || sky === "partly")) return "night";
    return sky;
  }

  function withAlpha(color, alpha) {
    const hex = String(color).replace("#", "");
    if (!/^[0-9a-f]{6}$/i.test(hex)) return color;
    const value = parseInt(hex, 16);
    return `rgba(${(value >> 16) & 255}, ${(value >> 8) & 255}, ${value & 255}, ${alpha})`;
  }

  function applySky(current) {
    const sky = skyFor(current);
    if (document.body.dataset.sky === sky) return;
    document.body.dataset.sky = sky;
    const meta = $("theme-color");
    const background = getComputedStyle(document.body).getPropertyValue("--bg").trim();
    if (meta && background) meta.setAttribute("content", background);
  }


  function uvLabel(value) {
    const uv = Number(value);
    if (!Number.isFinite(uv)) return "UV forecast";
    if (uv < 3) return "Low exposure";
    if (uv < 6) return "Moderate";
    if (uv < 8) return "High";
    if (uv < 11) return "Very high";
    return "Extreme";
  }

  function debounce(fn, wait) {
    let timer;
    return (...args) => {
      clearTimeout(timer);
      timer = setTimeout(() => fn(...args), wait);
    };
  }

  function toast(message, kind = "info") {
    const node = document.createElement("div");
    node.className = `toast-item is-${kind}`;
    node.textContent = message;
    els.toasts.append(node);
    while (els.toasts.children.length > 3) els.toasts.firstElementChild.remove();
    setTimeout(() => {
      node.classList.add("is-leaving");
      setTimeout(() => node.remove(), 220);
    }, 4200);
  }

  async function api(path, options = {}) {
    const headers = { Accept: "application/json", ...(options.headers || {}) };
    if (options.body) headers["Content-Type"] = "application/json";
    const response = await fetch(path, { ...options, headers });
    if (response.status === 204) return null;
    let payload = null;
    try {
      payload = await response.json();
    } catch {
      payload = null;
    }
    if (!response.ok) {
      const message = payload?.error?.message || `Request failed (${response.status}).`;
      throw new Error(message);
    }
    return payload;
  }

  /* ---------------------------------------------------------------- search */

  async function geocode(query) {
    const data = await api(`/api/geocode?q=${encodeURIComponent(query)}`);
    return data?.results || [];
  }

  async function handleSuggestions() {
    const query = els.input.value.trim();
    if (query.length < 2) {
      hideSuggestions();
      return;
    }
    const token = ++state.geocodeToken;
    try {
      const results = await geocode(query);
      if (token !== state.geocodeToken) return;
      state.suggestions = results;
      state.suggestionQuery = query;
      state.activeSuggestion = -1;
      renderSuggestions();
    } catch (error) {
      hideSuggestions();
      toast(error.message, "error");
    }
  }

  function renderSuggestions() {
    if (!state.suggestions.length) {
      els.suggestions.innerHTML = '<div class="suggestion-empty">No matching cities. Try another spelling.</div>';
      showSuggestions(true);
      return;
    }
    els.suggestions.innerHTML = state.suggestions
      .map(
        (city, index) => `
        <button type="button" class="suggestion" role="option" data-index="${index}">
          <span>${esc(city.name)}${city.admin1 && city.admin1 !== city.name ? `, <span class="sug-country">${esc(city.admin1)}</span>` : ""}</span>
          <span class="sug-country">${esc(city.country)}</span>
        </button>`
      )
      .join("");
    showSuggestions(true);
  }

  function showSuggestions(open) {
    els.suggestions.hidden = !open;
    els.input.setAttribute("aria-expanded", String(open));
  }

  function hideSuggestions() {
    state.suggestions = [];
    state.activeSuggestion = -1;
    els.suggestions.innerHTML = "";
    showSuggestions(false);
  }

  async function submitSearch() {
    const query = els.input.value.trim();
    if (query.length < 2) {
      toast("Type at least two characters of a city name.", "error");
      return;
    }
    const keyboardPick =
      state.activeSuggestion >= 0 ? state.suggestions[state.activeSuggestion] : null;
    if (keyboardPick) {
      chooseCity(keyboardPick);
      return;
    }
    if (state.suggestionQuery === query && state.suggestions.length) {
      chooseCity(state.suggestions[0]);
      return;
    }
    els.form.classList.add("is-busy");
    try {
      const results = await geocode(query);
      if (!results.length) {
        toast(`No city found for “${query}”.`, "error");
        return;
      }
      chooseCity(results[0]);
    } catch (error) {
      toast(error.message, "error");
    } finally {
      els.form.classList.remove("is-busy");
    }
  }

  function chooseCity(city) {
    hideSuggestions();
    els.input.value = city.label || city.name || "";
    loadWeather(city);
  }

  /* ---------------------------------------------------------------- weather */

  function placeFromWeather() {
    const location = state.weather?.location;
    if (!location) return state.place;
    return {
      name: location.name,
      country: location.country,
      admin1: location.admin1,
      latitude: location.latitude,
      longitude: location.longitude,
    };
  }

  async function loadWeather(place) {
    if (!place || state.busy) return;
    state.busy = true;
    state.place = place;
    els.progress.hidden = false;
    els.content.hidden = false;
    els.content.classList.add("is-loading");
    if (!state.weather) els.placeholder.hidden = true;

    const params = new URLSearchParams({
      lat: place.latitude,
      lon: place.longitude,
      unit: state.unit,
      name: place.name || "Selected location",
    });
    if (place.country) params.set("country", place.country);
    if (place.admin1) params.set("admin1", place.admin1);

    try {
      const data = await api(`/api/weather?${params.toString()}`);
      state.weather = data;
      state.place = placeFromWeather();
      els.placeholder.hidden = true;
      els.content.hidden = false;
      renderWeather(data);
      updateFavoriteButton();
      els.exportJson.disabled = false;
      els.exportCsv.disabled = false;
      localStorage.setItem(STORAGE.city, JSON.stringify(state.place));
      const url = new URL(window.location.href);
      url.search = params.toString();
      window.history.replaceState(null, "", url);
      loadHistory();
    } catch (error) {
      toast(error.message, "error");
    } finally {
      state.busy = false;
      els.progress.hidden = true;
      els.content.classList.remove("is-loading");
    }
  }

  function renderWeather(data) {
    const current = data.current || {};
    const units = data.units || {};
    const daily = data.daily || [];

    applySky(current);

    els.cityName.textContent = data.location?.name || "Selected location";
    els.cityCountry.textContent = placeSubtitle(
      data.location?.name,
      data.location?.admin1,
      data.location?.country
    );
    els.localTime.textContent = [formatLocalTime(current.time), data.location?.timezone]
      .filter(Boolean)
      .join(" · ");

    els.currentIcon.textContent = current.icon || "🌡️";
    els.currentTemp.textContent = fmt(current.temperature);
    els.currentUnit.textContent = units.temperature || "°C";
    els.currentDesc.textContent = current.description || "";
    els.currentFeels.textContent =
      current.apparent_temperature === null || current.apparent_temperature === undefined
        ? ""
        : `Feels like ${fmt(current.apparent_temperature)}${units.temperature || ""}`;

    const today = daily[0] || {};
    els.metricGrid.innerHTML = metric("Humidity", pct(current.humidity), "Relative humidity", "💧") +
      metric(
        "Wind",
        `${fmt(current.wind_speed)} <span class="unit">${esc(units.wind)}</span>`,
        `${esc(current.wind_direction_label || "—")} · gusts ${fmt(current.wind_gusts)} ${esc(units.wind)}`,
        "🌬️"
      ) +
      metric(
        "Rain",
        `${fmt(current.precipitation, 1)} <span class="unit">${esc(units.precipitation)}</span>`,
        `${pct(today.precipitation_probability)} chance today`,
        "🌧️"
      ) +
      metric("UV index", fmt(today.uv_index, 1), uvLabel(today.uv_index), "☀️") +
      metric(
        "Pressure",
        `${fmt(current.pressure)} <span class="unit">hPa</span>`,
        `Cloud cover ${pct(current.cloud_cover)}`,
        "🧭"
      ) +
      metric(
        "Sun",
        `${timeOnly(today.sunrise)} / ${timeOnly(today.sunset)}`,
        "Sunrise / sunset",
        "🌅"
      );

    els.chartTag.textContent = data.location?.timezone || "Local time";
    renderDaily(daily, units);
    renderChart(data.hourly || [], units);
  }

  function metric(label, value, meta, icon) {
    return `
      <div class="metric">
        <p class="metric-label"><span aria-hidden="true">${icon}</span>${esc(label)}</p>
        <div class="metric-value">${value}</div>
        ${meta ? `<p class="metric-meta">${meta}</p>` : ""}
      </div>`;
  }

  function renderDaily(daily, units) {
    els.dailyGrid.innerHTML = daily
      .map((day, index) => {
        const chance = Math.max(0, Math.min(100, Number(day.precipitation_probability) || 0));
        return `
          <article class="day-card">
            <p class="day-name">${index === 0 ? "Today" : esc(weekdayName(day.date))}</p>
            <p class="day-date">${esc(shortDate(day.date))}</p>
            <div class="day-icon" aria-hidden="true">${day.icon || "🌡️"}</div>
            <p class="day-desc">${esc(day.description)}</p>
            <div class="day-range">
              <span class="day-max">${fmt(day.temp_max)}°</span>
              <span class="day-min">${fmt(day.temp_min)}°</span>
            </div>
            <div class="precip-track"><div class="precip-fill" style="width:${chance}%"></div></div>
            <p class="day-rain">${chance}% rain · UV ${fmt(day.uv_index, 1)}</p>
          </article>`;
      })
      .join("");
  }

  function renderChart(hourly, units) {
    if (typeof Chart === "undefined") {
      els.chartTag.textContent = "Chart library unavailable";
      return;
    }
    if (state.chart) {
      state.chart.destroy();
      state.chart = null;
    }
    const labels = hourly.map((hour) => timeOnly(hour.time));
    const temps = hourly.map((hour) => hour.temperature);
    const rain = hourly.map((hour) => hour.precipitation_probability);

    const canvas = els.chartCanvas;
    const context = canvas.getContext("2d");
    const theme = getComputedStyle(document.body);
    const accent = theme.getPropertyValue("--accent").trim() || "#c3ccd6";
    const textColor = theme.getPropertyValue("--text").trim() || "#e8edf3";

    state.chart = new Chart(context, {
      type: "line",
      data: {
        labels,
        datasets: [
          {
            label: `Temperature (${units.temperature || "°C"})`,
            data: temps,
            borderColor: accent,
            backgroundColor: withAlpha(accent, 0.14),
            borderWidth: 2.5,
            fill: true,
            tension: 0.35,
            pointRadius: 0,
            pointHoverRadius: 4,
            yAxisID: "y",
          },
          {
            label: "Rain chance (%)",
            data: rain,
            type: "bar",
            backgroundColor: withAlpha(accent, 0.22),
            hoverBackgroundColor: withAlpha(accent, 0.38),
            borderRadius: 5,
            maxBarThickness: 14,
            yAxisID: "y1",
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        interaction: { mode: "index", intersect: false },
        plugins: {
          legend: { display: false },
          tooltip: {
            backgroundColor: "rgba(10, 12, 16, 0.94)",
            borderColor: withAlpha(textColor, 0.18),
            borderWidth: 1,
            padding: 10,
            titleColor: textColor,
            bodyColor: withAlpha(textColor, 0.7),
            callbacks: {
              label: (item) =>
                item.dataset.yAxisID === "y1"
                  ? ` ${item.dataset.label}: ${item.parsed.y ?? 0}%`
                  : ` ${item.dataset.label}: ${item.parsed.y}${units.temperature || ""}`,
            },
          },
        },
        scales: {
          x: {
            grid: { display: false },
            ticks: {
              color: withAlpha(textColor, 0.48),
              maxTicksLimit: 8,
              font: { size: 10 },
            },
          },
          y: {
            position: "left",
            grid: { color: withAlpha(textColor, 0.08) },
            ticks: {
              color: withAlpha(textColor, 0.48),
              font: { size: 10 },
              callback: (value) => `${value}${units.temperature || ""}`,
            },
          },
          y1: {
            position: "right",
            min: 0,
            max: 100,
            grid: { display: false },
            ticks: {
              color: withAlpha(textColor, 0.48),
              font: { size: 10 },
              callback: (value) => `${value}%`,
            },
          },
        },
      },
    });
  }

  /* -------------------------------------------------------------- favorites */

  function isSaved(location) {
    if (!location) return null;
    return (
      state.favorites.find(
        (fav) =>
          Math.abs(Number(fav.latitude) - Number(location.latitude)) < 0.002 &&
          Math.abs(Number(fav.longitude) - Number(location.longitude)) < 0.002
      ) || null
    );
  }

  function updateFavoriteButton() {
    const saved = isSaved(state.weather?.location);
    els.favoriteToggle.setAttribute("aria-pressed", String(Boolean(saved)));
    els.favoriteToggle.title = saved ? "Remove from saved cities" : "Save this city";
  }

  async function loadFavorites() {
    try {
      const data = await api("/api/favorites");
      state.favorites = data?.favorites || [];
      state.favoriteLimit = data?.limit ?? state.favoriteLimit;
      renderFavorites();
      updateFavoriteButton();
    } catch (error) {
      toast(error.message, "error");
    }
  }

  function renderFavorites() {
    els.favoritesCount.textContent = `${state.favorites.length}/${state.favoriteLimit}`;
    els.favoritesEmpty.hidden = state.favorites.length > 0;
    els.favoritesGrid.innerHTML = state.favorites
      .map(
        (fav) => `
        <div class="fav-card">
          <button type="button" class="fav-open" data-lat="${esc(fav.latitude)}" data-lon="${esc(fav.longitude)}" data-name="${esc(fav.name)}" data-country="${esc(fav.country || "")}" data-admin1="${esc(fav.admin1 || "")}">
            <span class="fav-name">${esc(fav.name)}</span>
            <span class="fav-sub">${esc(placeSubtitle(fav.name, fav.admin1, fav.country))}</span>
          </button>
          <button type="button" class="fav-remove" data-remove="${esc(fav.id)}" aria-label="Remove ${esc(fav.name)}" title="Remove">×</button>
        </div>`
      )
      .join("");
  }

  async function toggleFavorite() {
    if (!state.weather) return;
    const existing = isSaved(state.weather.location);
    els.favoriteToggle.disabled = true;
    try {
      if (existing) {
        await api(`/api/favorites/${encodeURIComponent(existing.id)}`, { method: "DELETE" });
        toast(`Removed ${existing.name}.`, "success");
      } else {
        const location = state.weather.location;
        const place = state.place || location;
        await api("/api/favorites", {
          method: "POST",
          body: JSON.stringify({
            name: place.name || location.name,
            country: location.country || place.country || "",
            admin1: location.admin1 || place.admin1 || "",
            lat: location.latitude,
            lon: location.longitude,
            unit: state.unit,
          }),
        });
        toast("Saved to Firestore.", "success");
      }
      await loadFavorites();
    } catch (error) {
      toast(error.message, "error");
    } finally {
      els.favoriteToggle.disabled = false;
      updateFavoriteButton();
    }
  }

  async function removeFavorite(id, name) {
    try {
      await api(`/api/favorites/${encodeURIComponent(id)}`, { method: "DELETE" });
      toast(`Removed ${name || "city"}.`, "success");
      await loadFavorites();
    } catch (error) {
      toast(error.message, "error");
    }
  }

  /* ---------------------------------------------------------------- exports */

  async function loadExports() {
    try {
      const data = await api("/api/exports");
      state.exports = data?.exports || [];
      renderExports();
    } catch (error) {
      toast(error.message, "error");
    }
  }

  function renderExports() {
    els.exportsEmpty.hidden = state.exports.length > 0;
    els.exportsList.innerHTML = state.exports
      .map(
        (item) => `
        <div class="export-row">
          <span class="fmt fmt-${esc(item.format)}">${esc((item.format || "?").toUpperCase())}</span>
          <span class="export-name" title="${esc(item.filename)}">${esc(item.city)} · ${esc(item.filename)}</span>
          <span class="export-meta">${bytes(item.size_bytes)}</span>
          <a href="${esc(item.download_path || `/api/exports/${item.id}/download`)}" title="Download" aria-label="Download ${esc(item.filename)}">↓</a>
          <button type="button" class="row-delete" data-export="${esc(item.id)}" data-name="${esc(item.filename)}" title="Delete" aria-label="Delete ${esc(item.filename)}">×</button>
        </div>`
      )
      .join("");
  }

  async function createExport(format, button) {
    if (!state.weather) return;
    const location = state.weather.location;
    const original = button.textContent;
    button.disabled = true;
    button.textContent = "…";
    try {
      const result = await api("/api/exports", {
        method: "POST",
        body: JSON.stringify({
          lat: location.latitude,
          lon: location.longitude,
          unit: state.unit,
          format,
          name: location.name,
          country: location.country,
          admin1: location.admin1,
        }),
      });
      toast(`Exported ${result.export.filename} to Cloud Storage.`, "success");
      await loadExports();
    } catch (error) {
      toast(error.message, "error");
    } finally {
      button.disabled = false;
      button.textContent = original;
    }
  }

  async function deleteExport(id, name) {
    try {
      await api(`/api/exports/${encodeURIComponent(id)}`, { method: "DELETE" });
      toast(`Deleted ${name || "export"}.`, "success");
      await loadExports();
    } catch (error) {
      toast(error.message, "error");
    }
  }

  /* ---------------------------------------------------------------- history */

  async function loadHistory() {
    try {
      const data = await api("/api/history");
      state.history = data?.history || [];
      renderHistory();
    } catch (error) {
      toast(error.message, "error");
    }
  }

  function renderHistory() {
    els.historyEmpty.hidden = state.history.length > 0;
    els.historyList.innerHTML = state.history
      .map(
        (entry) => `
        <button type="button" class="history-chip" data-lat="${esc(entry.latitude)}" data-lon="${esc(entry.longitude)}" data-name="${esc(entry.name)}" data-country="${esc(entry.country || "")}">
          ${esc(entry.name)}${entry.country ? `, ${esc(entry.country)}` : ""}
        </button>`
      )
      .join("");
  }

  /* ------------------------------------------------------------------- unit */

  function setUnit(unit) {
    state.unit = unit === "imperial" ? "imperial" : "metric";
    localStorage.setItem(STORAGE.unit, state.unit);
    document.querySelectorAll(".unit-toggle button").forEach((button) => {
      const active = button.dataset.unit === state.unit;
      button.classList.toggle("is-active", active);
      button.setAttribute("aria-pressed", String(active));
    });
    if (state.weather) loadWeather(placeFromWeather() || state.place);
  }

  /* ------------------------------------------------------------------- init */

  function bindEvents() {
    els.form.addEventListener("submit", (event) => {
      event.preventDefault();
      submitSearch();
    });
    els.input.addEventListener("input", debounce(handleSuggestions, 280));
    els.input.addEventListener("keydown", (event) => {
      const open = !els.suggestions.hidden && state.suggestions.length > 0;
      if (event.key === "ArrowDown" && open) {
        event.preventDefault();
        state.activeSuggestion = (state.activeSuggestion + 1) % state.suggestions.length;
        paintActiveSuggestion();
      } else if (event.key === "ArrowUp" && open) {
        event.preventDefault();
        state.activeSuggestion =
          (state.activeSuggestion - 1 + state.suggestions.length) % state.suggestions.length;
        paintActiveSuggestion();
      } else if (event.key === "Escape") {
        hideSuggestions();
      }
    });
    els.suggestions.addEventListener("click", (event) => {
      const button = event.target.closest(".suggestion");
      if (!button) return;
      const city = state.suggestions[Number(button.dataset.index)];
      if (city) chooseCity(city);
    });
    document.addEventListener("click", (event) => {
      if (!els.form.contains(event.target)) hideSuggestions();
    });

    els.quickCities.addEventListener("click", async (event) => {
      const button = event.target.closest(".chip");
      if (!button) return;
      const query = button.dataset.city;
      els.input.value = query;
      try {
        const results = await geocode(query);
        if (results.length) chooseCity(results[0]);
        else toast(`No city found for “${query}”.`, "error");
      } catch (error) {
        toast(error.message, "error");
      }
    });

    els.favoriteToggle.addEventListener("click", toggleFavorite);

    els.favoritesGrid.addEventListener("click", (event) => {
      const remove = event.target.closest("[data-remove]");
      if (remove) {
        const card = remove.closest(".fav-card");
        const name = card?.querySelector(".fav-name")?.textContent;
        removeFavorite(remove.dataset.remove, name);
        return;
      }
      const open = event.target.closest(".fav-open");
      if (open) {
        loadWeather({
          name: open.dataset.name,
          country: open.dataset.country,
          admin1: open.dataset.admin1,
          latitude: Number(open.dataset.lat),
          longitude: Number(open.dataset.lon),
        });
      }
    });

    els.historyList.addEventListener("click", (event) => {
      const chip = event.target.closest(".history-chip");
      if (!chip) return;
      loadWeather({
        name: chip.dataset.name,
        country: chip.dataset.country,
        latitude: Number(chip.dataset.lat),
        longitude: Number(chip.dataset.lon),
      });
    });

    els.exportJson.addEventListener("click", () => createExport("json", els.exportJson));
    els.exportCsv.addEventListener("click", () => createExport("csv", els.exportCsv));
    els.exportsList.addEventListener("click", (event) => {
      const remove = event.target.closest("[data-export]");
      if (remove) deleteExport(remove.dataset.export, remove.dataset.name);
    });

    document.querySelectorAll(".unit-toggle button").forEach((button) => {
      button.addEventListener("click", () => setUnit(button.dataset.unit));
    });
  }

  function paintActiveSuggestion() {
    els.suggestions.querySelectorAll(".suggestion").forEach((node, index) => {
      node.classList.toggle("is-active", index === state.activeSuggestion);
      if (index === state.activeSuggestion) node.scrollIntoView({ block: "nearest" });
    });
  }

  function initialUnit() {
    const stored = localStorage.getItem(STORAGE.unit);
    return stored === "imperial" || stored === "metric" ? stored : DEFAULT_UNIT;
  }

  function initialPlace() {
    const params = new URLSearchParams(window.location.search);
    const lat = Number(params.get("lat"));
    const lon = Number(params.get("lon"));
    if (Number.isFinite(lat) && Number.isFinite(lon) && params.get("lat") && params.get("lon")) {
      return {
        name: params.get("name") || "Selected location",
        country: params.get("country") || "",
        admin1: params.get("admin1") || "",
        latitude: lat,
        longitude: lon,
      };
    }
    try {
      const cached = JSON.parse(localStorage.getItem(STORAGE.city) || "null");
      if (cached && Number.isFinite(Number(cached.latitude)) && Number.isFinite(Number(cached.longitude))) {
        return cached;
      }
    } catch {
      /* ignore malformed cache */
    }
    return null;
  }

  function init() {
    state.unit = initialUnit();
    document.querySelectorAll(".unit-toggle button").forEach((button) => {
      const active = button.dataset.unit === state.unit;
      button.classList.toggle("is-active", active);
      button.setAttribute("aria-pressed", String(active));
    });

    bindEvents();
    loadFavorites();
    loadExports();
    loadHistory();

    const place = initialPlace();
    if (place) loadWeather(place);
  }

  init();
})();
