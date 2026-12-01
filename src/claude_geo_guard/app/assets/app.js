/* The whole window: no framework, no external requests, every value escaped. */
(() => {
  "use strict";

  const TOKEN = decodeURIComponent((location.pathname.split("/").filter(Boolean)[0] || ""));
  const API = `/${TOKEN}/api`;
  // Edit assets/i18n.json to review or change every interface string.
  let STRINGS = null;
  const LANGS = ["en", "fa"];
  let savedLang = null;
  try {
    savedLang = localStorage.getItem("claudeGuard.lang");
  } catch (_) {
    savedLang = null;
  }
  const browserLang = (navigator.language || "en").toLowerCase().startsWith("fa") ? "fa" : "en";
  let lang = LANGS.includes(savedLang) ? savedLang : browserLang;

  const state = {
    data: null,
    screen: "home",
    busy: "",
    result: null,
    logs: null,
    diagnostics: null,
    draft: null,
    wizard: null,
    installDone: null,
    error: ""
  };

  // ---- small utilities -------------------------------------------------

  const $ = (selector) => document.querySelector(selector);
  const esc = (value) =>
    String(value ?? "").replace(/[&<>"']/g, (character) => ({
      "&": "&amp;",
      "<": "&lt;",
      ">": "&gt;",
      '"': "&quot;",
      "'": "&#39;"
    })[character]);

  function t(key, values) {
    if (!STRINGS) return key;
    const template = (STRINGS[lang] && STRINGS[lang][key]) || STRINGS.en[key] || key;
    if (!values) return template;
    return template.replace(/\{(\w+)\}/g, (_, name) => String(values[name] ?? ""));
  }

  function region(code) {
    try {
      return new Intl.DisplayNames([lang === "fa" ? "fa" : "en"], { type: "region" }).of(code) || code;
    } catch (_) {
      return code;
    }
  }

  function time(value) {
    const date = typeof value === "number" ? new Date(value * 1000) : new Date(value);
    if (Number.isNaN(date.getTime())) return "";
    return new Intl.DateTimeFormat(lang === "fa" ? "fa-IR" : "en-GB", {
      dateStyle: "medium",
      timeStyle: "short"
    }).format(date);
  }

  async function api(path, options = {}) {
    const method = options.method || "GET";
    const headers = {};
    const init = { method, headers };
    if (method !== "GET") {
      headers["Content-Type"] = "application/json";
      headers["X-Guard-Token"] = TOKEN;
      init.body = JSON.stringify(options.body ?? {});
    }
    let response;
    try {
      response = await fetch(`${API}/${path}`, init);
    } catch (_) {
      throw new Error(lang === "fa" ? "ارتباط با Claude Guard قطع شد." : "Lost contact with Claude Guard.");
    }
    const data = await response.json().catch(() => ({ ok: false, error: `HTTP ${response.status}` }));
    if (!response.ok || data.ok === false) {
      throw new Error(data.error || `HTTP ${response.status}`);
    }
    return data.result;
  }

  async function loadStrings() {
    try {
      const response = await fetch("assets/i18n.json", { cache: "no-cache" });
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const data = await response.json();
      if (!data || !data.en || !data.fa) throw new Error("missing en/fa sections");
      STRINGS = data;
      return true;
    } catch (error) {
      const main = $("#main");
      $("#app").setAttribute("aria-busy", "false");
      main.innerHTML = `
        <div class="page">
          <section class="card">
            <div class="empty">
              <strong>Claude Guard</strong>
              <p>Interface texts could not be loaded from
                <span class="mono">assets/i18n.json</span> (${esc(error.message)}).</p>
            </div>
          </section>
        </div>`;
      return false;
    }
  }

  let toastTimer = 0;
  function toast(message, tone = "") {
    const node = $("#toast");
    node.textContent = message;
    node.className = `toast show ${tone}`.trim();
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => {
      node.className = "toast";
    }, tone === "error" ? 6500 : 3800);
  }

  // ---- icons -----------------------------------------------------------

  const ICONS = {
    home: '<path d="M3 11.2 12 4l9 7.2V20a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z"/>',
    activity: '<path d="M3 12h4l2.5 6 4-13L16 12h5"/>',
    settings:
      '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.6 1.6 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.6 1.6 0 0 0-1.8-.3 1.6 1.6 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.6 1.6 0 0 0-1-1.5 1.6 1.6 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.6 1.6 0 0 0 .3-1.8 1.6 1.6 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.6 1.6 0 0 0 1.5-1 1.6 1.6 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.6 1.6 0 0 0 1.8.3H9a1.6 1.6 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.6 1.6 0 0 0 1 1.5 1.6 1.6 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.6 1.6 0 0 0-.3 1.8V9a1.6 1.6 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.6 1.6 0 0 0-1.5 1z"/>',
    diagnostics:
      '<path d="M4 4h16v12H13l-4 4v-4H4z"/><path d="M8 10h8M8 7h5"/>',
    about: '<circle cx="12" cy="12" r="9"/><path d="M12 11v6M12 7.5h.01"/>',
    shield:
      '<path d="M12 3 5 6v5c0 4.5 2.9 8 7 10 4.1-2 7-5.5 7-10V6z"/><path d="m9 12 2.2 2.2L15.5 10"/>',
    check: '<path d="m4 12.5 5 5L20 6.5"/>',
    alert: '<path d="M12 3 2.5 20h19z"/><path d="M12 9v5M12 17h.01"/>',
    clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3.5 2"/>',
    globe: '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c2.6 3 2.6 15 0 18M12 3c-2.6 3-2.6 15 0 18"/>',
    stop: '<rect x="6" y="6" width="12" height="12" rx="2"/>',
    arrow: '<path d="M5 12h14M13 6l6 6-6 6"/>'
  };

  function icon(name, className = "") {
    return `<svg class="${className}" viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICONS[name] || ""}</svg>`;
  }

  // ---- status ----------------------------------------------------------

  function status() {
    const data = state.data;
    if (!data) return { tone: "idle", key: "common.loading" };
    if (!data.installed) return { tone: "idle", key: "status.notInstalled" };
    if (data.config_error) return { tone: "bad", key: "status.attention" };
    if (!data.enabled) return { tone: "idle", key: "status.disabled" };
    if (data.monitor.expected && data.monitor.status !== "ready") {
      return { tone: "bad", key: "status.attention" };
    }
    return { tone: "ok", key: "status.protected" };
  }

  function homeTitle() {
    const data = state.data;
    if (!data || !data.installed) return t("home.titleNotInstalled");
    if (!data.enabled) return t("home.titleDisabled");
    if (data.config_error || (data.monitor.expected && data.monitor.status !== "ready")) {
      return t("home.titleAttention");
    }
    return t("home.titleProtected");
  }

  function homeSubtitle() {
    const data = state.data;
    const country = region(data?.config?.allowed_country || "GB");
    if (!data || !data.installed) return t("home.subtitleNotInstalled", { country });
    if (!data.enabled) return t("home.subtitleDisabled");
    if (data.config_error || (data.monitor.expected && data.monitor.status !== "ready")) {
      return t("home.subtitleAttention");
    }
    return t("home.subtitleProtected", { country });
  }

  // ---- shared fragments ------------------------------------------------

  function nav() {
    const items = [
      ["home", "home"],
      ["activity", "activity"],
      ["settings", "settings"],
      ["diagnostics", "diagnostics"],
      ["about", "about"]
    ];
    return items
      .map(
        ([screen, key]) => `
        <button class="nav-item ${state.screen === screen ? "active" : ""}" type="button"
          data-screen="${screen}" ${state.screen === screen ? 'aria-current="page"' : ""}>
          ${icon(key, "nav-icon")}<span>${esc(t(`nav.${key}`))}</span>
        </button>`
      )
      .join("");
  }

  function pageHead(title, subtitle, actions = "") {
    return `
      <header class="page-head">
        <div>
          <p class="eyebrow">${esc(t("app.name"))}</p>
          <h1 class="page-title">${esc(title)}</h1>
          ${subtitle ? `<p class="page-sub">${esc(subtitle)}</p>` : ""}
        </div>
        ${actions ? `<div class="page-actions">${actions}</div>` : ""}
      </header>`;
  }

  function switchRow(title, help, control) {
    return `
      <label class="switch">
        <span class="switch-text">
          <span class="switch-title">${esc(title)}</span>
          ${help ? `<span class="switch-help">${esc(help)}</span>` : ""}
        </span>
        ${control}
      </label>`;
  }

  function toggle(setting, checked, action, name) {
    return `
      <span>
        <input type="checkbox" data-${action}="${setting}" ${checked ? "checked" : ""}
          ${name ? `name="${name}"` : ""}>
        <span class="switch-track" aria-hidden="true"></span>
      </span>`;
  }

  function spinner() {
    return '<span class="spinner" aria-hidden="true"></span>';
  }

  // ---- home ------------------------------------------------------------

  function resultCard() {
    const record = state.result || (state.data && state.data.last_check);
    if (!record || !record.verdict) return "";
    const verdict = record.verdict;
    const tone = verdict.allowed ? "ok" : verdict.transient ? "warn" : "bad";
    const label = verdict.allowed
      ? t("home.resultAllowed")
      : verdict.transient
        ? t("home.resultTransient")
        : t("home.resultDenied");
    const families = Array.from(
      new Set([
        ...Object.keys(verdict.countries || {}),
        ...Object.keys(verdict.ips || {}),
        ...Object.keys(verdict.errors || {})
      ])
    ).sort();
    const rows = families.length
      ? families
          .map((family) => {
            const code = (verdict.countries || {})[family];
            const ip = (verdict.ips || {})[family];
            return `
              <div class="family">
                <span class="family-label">IPv${esc(family)}</span>
                <span class="family-country">${esc(code ? region(code) : t("home.notVerified"))}
                  ${code ? `<span class="country-codes">${esc(code)}</span>` : ""}</span>
                <span class="family-ip">${esc(ip || t("home.ipMissing"))}</span>
              </div>`;
          })
          .join("")
      : "";
    const errors = Object.values(verdict.errors || {}).filter(
      (error) => !String(verdict.reason || "").includes(error)
    );
    return `
      <section class="card result" aria-live="polite">
        <div class="result-head">
          <span class="verdict ${tone}">${icon(tone === "ok" ? "check" : tone === "bad" ? "alert" : "clock")} ${esc(label)}</span>
          <span class="muted">${esc(t("home.checkedAt", { time: time(record.time || Date.now()) }))}</span>
        </div>
        ${rows}
        ${
          verdict.reason
            ? `<p class="reason" dir="auto">${esc(t("home.reason"))}: ${esc(verdict.reason)}</p>`
            : ""
        }
        ${
          errors.length
            ? `<ul class="reason-list">${errors.map((error) => `<li>${esc(error)}</li>`).join("")}</ul>`
            : ""
        }
      </section>`;
  }

  function recentActivity() {
    const events = (state.logs || []).slice(-4).reverse();
    if (!state.logs) {
      if (state.data.installed) loadLogs();
      return `<div class="empty">${spinner()}</div>`;
    }
    if (!events.length) {
      return `<div class="empty"><strong>${esc(t("home.noActivity"))}</strong></div>`;
    }
    return `<div class="activity">${events.map(eventRow).join("")}</div>`;
  }

  function homeScreen() {
    const data = state.data;
    const tone = status();
    const shieldTone = tone.tone === "ok" ? "ok" : tone.tone === "bad" ? "bad" : "idle";
    const country = (data.config && data.config.allowed_country) || "GB";
    const installed = data.installed;
    const actions = data.installed
      ? `<button class="btn btn-primary" data-action="check" ${state.busy ? "disabled" : ""}>
           ${state.busy === "check" ? spinner() : icon("shield")}
           ${esc(state.busy === "check" ? t("home.checking") : t("home.checkNow"))}
         </button>
         <button class="btn btn-ghost" data-screen="settings">${esc(t("home.openSettings"))}</button>`
      : `<button class="btn btn-primary" data-action="start-setup">${esc(t("home.setUp"))}</button>`;
    const done = state.installDone
      ? `<section class="card">
           <h2 class="card-title">${esc(t("setup.doneTitle"))}</h2>
           <p class="page-sub">${esc(t("setup.doneHelp"))}</p>
           <div class="hero-actions">
             <button class="btn btn-primary" data-action="check">${esc(t("home.checkNow"))}</button>
             <button class="btn btn-ghost" data-action="dismiss-done">${esc(t("setup.continue"))}</button>
           </div>
         </section>`
      : "";
    const monitorValue = data.monitor.expected
      ? t(`status.${data.monitor.status}`)
      : t("status.cliOnly");
    const stats = `
      <div class="grid stats-4">
        <div class="card stat">
          <span class="stat-label">${esc(t("home.allowedCountry"))}</span>
          <span class="stat-value">${esc(region(country))} <span class="country-codes">${esc(country)}</span></span>
        </div>
        <div class="card stat">
          <span class="stat-label">${esc(t("home.monitor"))}</span>
          <span class="stat-value">${esc(monitorValue)}</span>
        </div>
        <div class="card stat">
          <span class="stat-label">${esc(t("home.interval"))}</span>
          <span class="stat-value">${esc(t("common.seconds", { count: data.config.interval }))}</span>
        </div>
        <div class="card stat">
          <span class="stat-label">${esc(t("home.mode"))}</span>
          <span class="stat-value" style="font-size:14px">${esc(
            data.config.split_tunnel ? t("home.split") : t("home.full")
          )}</span>
        </div>
      </div>`;
    const monitorWarning =
      installed && data.monitor.expected && data.monitor.status !== "ready"
        ? `<div class="note-box"><strong>${esc(t("home.monitor"))}:</strong> ${esc(
            data.monitor.reason || t(`status.${data.monitor.status}`)
          )}</div>`
        : "";
    const configWarning = data.config_error
      ? `<div class="issue">${esc(data.config_error)}</div>`
      : "";
    return `
      <div class="page">
        ${pageHead(t("nav.home"), t("app.tagline"))}
        <section class="card hero ${shieldTone === "ok" ? "" : "idle"}">
          <div class="hero-shield ${shieldTone}">
            ${shieldTone === "ok" ? '<span class="pulse" aria-hidden="true"></span>' : ""}
            ${icon("shield")}
          </div>
          <div class="hero-body">
            <span class="status-pill ${tone.tone === "ok" ? "ok" : tone.tone === "bad" ? "bad" : ""}">${esc(
              t(tone.key)
            )}</span>
            <h1>${esc(homeTitle())}</h1>
            <p>${esc(homeSubtitle())}</p>
            <div class="hero-actions">${actions}</div>
          </div>
        </section>
        ${configWarning}
        ${monitorWarning}
        ${done}
        ${resultCard()}
        ${installed ? stats : ""}
        ${
          installed
            ? `<section class="card">
                 <div class="card-head">
                   <h2 class="card-title">${esc(t("home.recentActivity"))}</h2>
                   <button class="btn btn-ghost btn-small" data-screen="activity">${esc(t("home.viewAll"))}</button>
                 </div>
                 ${recentActivity()}
               </section>`
            : `<div class="note-box">${esc(t("home.setupHint"))}</div>`
        }
      </div>`;
  }

  // ---- setup wizard ----------------------------------------------------

  function wizard() {
    if (!state.wizard) {
      const config = state.data.config;
      state.wizard = {
        step: 1,
        country: config.allowed_country || "GB",
        timezone: config.timezone || "",
        inherit: !config.timezone,
        desktop: state.data.platform === "win32" ? true : Boolean(state.data.desktop.found),
        interval: config.interval || 15,
        split: Boolean(config.split_tunnel)
      };
    }
    return state.wizard;
  }

  function countryPicker(selected) {
    const codes = state.data.countries || [];
    const names = codes
      .map((code) => ({ code, name: region(code) }))
      .sort((a, b) => a.name.localeCompare(b.name, lang === "fa" ? "fa" : "en"));
    return `
      <div class="country-tools">
        <input class="input" id="country-search" type="search" autocomplete="off"
          placeholder="${esc(t("setup.searchCountry"))}" aria-label="${esc(t("setup.searchCountry"))}"
          data-action="filter-countries">
      </div>
      <div class="country-option-list" id="country-list" role="listbox">
        ${names
          .map(
            ({ code, name }) => `
          <button type="button" role="option" class="country-option ${
            code === selected ? "selected" : ""
          }" data-country="${code}" aria-selected="${code === selected}"
            data-search="${esc(`${name} ${code}`.toLowerCase())}">
            <span>${esc(name)}</span><span class="country-codes">${code}</span>
          </button>`
          )
          .join("")}
      </div>`;
  }

  function timezoneField(value, inherit) {
    if (state.data.platform === "win32") {
      return `<div class="note-box">${esc(t("setup.timezoneUnsupported"))}</div>`;
    }
    return `
      <div class="field">
        <label class="label" for="timezone">${esc(t("setup.timezoneTitle"))}</label>
        <p class="help">${esc(t("setup.timezoneHelp"))}</p>
        <input class="input" id="timezone" list="timezones" autocomplete="off"
          value="${esc(value)}" placeholder="Europe/London" ${inherit ? "disabled" : ""}
          data-wizard="timezone">
        <datalist id="timezones"></datalist>
        <label class="switch" style="border:0;padding-top:6px">
          <span class="switch-text"><span class="switch-title">${esc(t("setup.inheritTimezone"))}</span></span>
          ${toggle("inherit", inherit, "wizard-inherit")}
        </label>
      </div>`;
  }

  function setupScreen() {
    const data = state.data;
    const w = wizard();
    if (state.installDone) {
      return `
        <div class="page">
          <section class="card hero">
            <div class="hero-shield ok">
              <span class="pulse" aria-hidden="true"></span>
              ${icon("shield")}
            </div>
            <div class="hero-body">
              <span class="status-pill ok">${esc(t("status.protected"))}</span>
              <h1>${esc(t("setup.doneTitle"))}</h1>
              <p>${esc(t("setup.doneHelp"))}</p>
              <div class="hero-actions">
                <button class="btn btn-primary" data-action="check">${esc(t("home.checkNow"))}</button>
                <button class="btn btn-ghost" data-action="finish-setup">${esc(t("setup.continue"))}</button>
              </div>
            </div>
          </section>
        </div>`;
    }
    const steps = [t("setup.reviewCountry"), t("setup.protectionTitle"), t("setup.reviewTitle")];
    const stepBar = `
      <div class="steps">
        ${steps
          .map(
            (label, index) => `
          <div class="step ${w.step === index + 1 ? "active" : w.step > index + 1 ? "done" : ""}">
            <span class="step-number">${esc(t("setup.stepOf", { current: index + 1, total: 3 }))}</span>
            <span>${esc(label)}</span>
          </div>`
          )
          .join("")}
      </div>`;
    let body = "";
    if (w.step === 1) {
      body = `
        <h2 class="card-title">${esc(t("setup.countryTitle"))}</h2>
        <p class="help" style="margin:6px 0 16px">${esc(t("setup.countryHelp"))}</p>
        ${countryPicker(w.country)}
        ${timezoneField(w.timezone, w.inherit)}`;
    } else if (w.step === 2) {
      body = `
        <h2 class="card-title">${esc(t("setup.protectionTitle"))}</h2>
        <p class="help" style="margin:6px 0 8px">${esc(t("home.setupHint"))}</p>
        <div style="margin-top:14px">
          ${switchRow(t("setup.protectDesktop"), t("setup.protectDesktopHelp"), toggle("desktop", w.desktop, "wizard"))}
          ${switchRow(t("setup.protectCli"), t("setup.protectCliHelp"), `<span class="status-pill ok">${esc(t("common.on"))}</span>`)}
          ${switchRow(t("setup.splitTunnel"), t("setup.splitTunnelHelp"), toggle("split", w.split, "wizard"))}
        </div>
        <div class="field" style="margin-top:18px">
          <label class="label" for="interval">${esc(t("setup.intervalLabel"))}</label>
          <select class="select" id="interval" data-wizard="interval">
            ${[10, 15, 30, 60, 120]
              .map((value) => `<option value="${value}" ${Number(w.interval) === value ? "selected" : ""}>${esc(t("common.seconds", { count: value }))}</option>`)
              .join("")}
          </select>
        </div>
        ${
          data.claude.found
            ? ""
            : `<div class="issue">${esc(t("setup.cliMissing"))}</div>`
        }`;
    } else {
      body = `
        <h2 class="card-title">${esc(t("setup.reviewTitle"))}</h2>
        <p class="help" style="margin:6px 0 16px">${esc(t("setup.installNote"))}</p>
        <dl class="kv">
          <dt>${esc(t("setup.reviewCountry"))}</dt><dd>${esc(region(w.country))} <span class="country-codes">${w.country}</span></dd>
          <dt>${esc(t("setup.reviewTz"))}</dt><dd>${esc(
            w.inherit || !w.timezone
              ? (data.platform === "win32" ? t("setup.winTimezone") : t("setup.inherit"))
              : w.timezone
          )}</dd>
          <dt>${esc(t("setup.reviewDesktop"))}</dt><dd>${esc(w.desktop ? t("setup.desktopFound") : t("setup.desktopMissing"))}</dd>
          <dt>${esc(t("setup.reviewCli"))}</dt><dd>${esc(data.claude.found ? t("setup.cliFound") : t("setup.cliMissing"))}</dd>
          <dt>${esc(t("setup.reviewInterval"))}</dt><dd>${esc(t("common.seconds", { count: w.interval }))}</dd>
          <dt>${esc(t("setup.splitTunnel"))}</dt><dd>${esc(w.split ? t("common.on") : t("common.off"))}</dd>
        </dl>
        ${state.error ? `<div class="issue" style="margin-top:16px">${esc(state.error)}</div>` : ""}`;
    }
    const back = w.step > 1 ? `<button class="btn btn-ghost" data-action="wizard-back">${esc(t("setup.back"))}</button>` : "";
    const next =
      w.step < 3
        ? `<button class="btn btn-primary" data-action="wizard-next">${esc(t("setup.next"))}</button>`
        : `<button class="btn btn-primary" data-action="install" ${state.busy ? "disabled" : ""}>
             ${state.busy === "install" ? spinner() : icon("shield")}
             ${esc(state.busy === "install" ? t("setup.installing") : t("setup.install"))}
           </button>`;
    return `
      <div class="page">
        ${pageHead(t("setup.title"), t("setup.countryHelp"))}
        <section class="card">
          ${stepBar}
          ${body}
          <div class="hero-actions" style="justify-content:space-between;margin-top:22px">
            <div>${back}</div>
            <div>${next}</div>
          </div>
        </section>
      </div>`;
  }

  // ---- activity --------------------------------------------------------

  const EVENT_TONE = {
    monitor_ready: "ok",
    connection_restored: "ok",
    runtime_resumed: "ok",
    executable_update_accepted: "ok",
    offline_mode: "warn",
    network_changed: "warn",
    runtime_paused: "warn",
    runtime_pause_escalated: "warn",
    monitor_degraded: "warn",
    registration_ignored: "warn",
    runtime_stop_requested: "bad",
    runtime_stop_finished: "bad",
    executable_unrecognized: "bad",
    configuration_invalid: "bad"
  };

  function eventRow(event) {
    const name = event.event || "message";
    const tone = EVENT_TONE[name] || "";
    const details = { ...event };
    delete details.time;
    delete details.event;
    const meta = [];
    if (details.reason) meta.push(details.reason);
    if (details.countries && Object.keys(details.countries).length) {
      meta.push(
        Object.entries(details.countries)
          .map(([family, code]) => `IPv${family} ${code}`)
          .join(" · ")
      );
    }
    if (details.allowed_country) meta.push(`${t("home.allowedCountry")}: ${details.allowed_country}`);
    if (details.process_count) meta.push(`${details.process_count} process`);
    return `
      <div class="event">
        <span class="event-icon ${tone}">${icon(
          tone === "bad" ? "alert" : tone === "ok" ? "check" : name === "runtime_check" ? "shield" : "clock"
        )}</span>
        <div class="event-body">
          <div class="event-title">${esc(t(`event.${name}`) === `event.${name}` ? name.replace(/_/g, " ") : t(`event.${name}`))}</div>
          ${meta.length ? `<div class="event-meta">${esc(meta.filter(Boolean).join(" · "))}</div>` : ""}
          ${
            Object.keys(details).length
              ? `<details><summary>${esc(t("activity.details"))}</summary><pre>${esc(
                  JSON.stringify(details, null, 2)
                )}</pre></details>`
              : ""
          }
        </div>
        <time>${esc(time(event.time || Date.now()))}</time>
      </div>`;
  }

  function activityScreen() {
    if (state.logs === null) loadLogs();
    const events = (state.logs || []).slice().reverse();
    return `
      <div class="page">
        ${pageHead(
          t("activity.title"),
          t("activity.intro"),
          `<button class="btn btn-secondary btn-small" data-action="refresh-logs" ${state.busy ? "disabled" : ""}>
             ${state.busy === "logs" ? spinner() : ""} ${esc(t("activity.refresh"))}
           </button>`
        )}
        <section class="card ${events.length ? "" : "flush"}">
          ${
            events.length
              ? `<div class="activity">${events.map(eventRow).join("")}</div>`
              : `<div class="empty"><strong>${esc(t("activity.empty"))}</strong>${
                  t("activity.emptyHelp")
                    ? `<p>${esc(t("activity.emptyHelp"))}</p>`
                    : ""
                }</div>`
          }
        </section>
      </div>`;
  }

  // ---- settings --------------------------------------------------------

  function settingsDraft() {
    if (!state.draft) {
      const config = state.data.config;
      state.draft = {
        allowed_country: config.allowed_country || "GB",
        timezone: config.timezone || "",
        interval: config.interval || 15,
        split_tunnel: Boolean(config.split_tunnel),
        success_notifications: config.success_notifications !== false,
        offline_notifications: config.offline_notifications !== false,
        allowed_ips: (config.allowed_ips || []).join("\n")
      };
    }
    return state.draft;
  }

  function settingsScreen() {
    const data = state.data;
    if (!data.installed) {
      return `
        <div class="page">
          ${pageHead(t("settings.title"), t("settings.intro"))}
          <section class="card">
            <div class="empty">
              <strong>${esc(t("status.notInstalled"))}</strong>
              <p>${esc(t("home.subtitleNotInstalled", { country: region("GB") }))}</p>
              <button class="btn btn-primary" data-action="start-setup">${esc(t("home.setUp"))}</button>
            </div>
          </section>
        </div>`;
    }
    const draft = settingsDraft();
    const countryOptions = (data.countries || [])
      .map((code) => ({ code, name: region(code) }))
      .sort((a, b) => a.name.localeCompare(b.name, lang === "fa" ? "fa" : "en"))
      .map(
        ({ code, name }) =>
          `<option value="${code}" ${code === draft.allowed_country ? "selected" : ""}>${esc(name)} (${code})</option>`
      )
      .join("");
    return `
      <div class="page">
        ${pageHead(
          t("settings.title"),
          t("settings.intro"),
          `<button class="btn btn-primary" data-action="save-settings" ${state.busy ? "disabled" : ""}>
             ${state.busy === "save" ? spinner() : ""} ${esc(state.busy === "save" ? t("settings.saving") : t("settings.save"))}
           </button>`
        )}
        <section class="card">
          <div class="row">
            <div class="field">
              <label class="label" for="country">${esc(t("settings.country"))}</label>
              <p class="help">${esc(t("settings.countryHelp"))}</p>
              <select class="select" id="country" data-setting="allowed_country">${countryOptions}</select>
            </div>
            ${
              data.platform === "win32"
                ? `<div class="field"><span class="label">${esc(t("settings.timezone"))}</span>
                     <p class="help">${esc(t("setup.timezoneUnsupported"))}</p></div>`
                : `<div class="field">
                     <label class="label" for="timezone2">${esc(t("settings.timezone"))}</label>
                     <input class="input" id="timezone2" list="timezones2" autocomplete="off"
                       value="${esc(draft.timezone)}" placeholder="${esc(t("setup.inherit"))}"
                       data-setting="timezone">
                     <datalist id="timezones2"></datalist>
                   </div>`
            }
          </div>
          <div class="row">
            <div class="field">
              <label class="label" for="interval2">${esc(t("settings.interval"))}</label>
              <input class="input" id="interval2" type="number" min="5" max="300" step="1"
                value="${esc(draft.interval)}" data-setting="interval">
            </div>
            <div class="field">
              <span class="label">${esc(t("settings.allowedIps"))}</span>
              <textarea class="textarea" data-setting="allowed_ips" spellcheck="false"
                aria-label="${esc(t("settings.allowedIps"))}">${esc(draft.allowed_ips)}</textarea>
              <p class="help">${esc(t("settings.allowedIpsHelp"))}</p>
            </div>
          </div>
          ${switchRow(t("settings.splitTunnel"), t("setup.splitTunnelHelp"), toggle("split_tunnel", draft.split_tunnel, "setting"))}
          ${switchRow(t("settings.successNotifications"), "", toggle("success_notifications", draft.success_notifications, "setting"))}
          ${switchRow(t("settings.offlineNotifications"), "", toggle("offline_notifications", draft.offline_notifications, "setting"))}
        </section>
        <section class="card">
          <div class="card-head"><h2 class="card-title">${esc(t("settings.protection"))}</h2></div>
          ${switchRow(t("settings.enabled"), t("settings.enabledHelp"), toggle("__enabled", data.enabled, "enabled"))}
          <dl class="kv" style="margin-top:16px">
            <dt>${esc(t("home.monitor"))}</dt><dd>${esc(
              data.monitor.expected ? t(`status.${data.monitor.status}`) : t("status.cliOnly")
            )}</dd>
            <dt>${esc(t("setup.reviewDesktop"))}</dt><dd>${esc(data.desktop.guarded ? t("common.on") : t("settings.noDesktop"))}</dd>
          </dl>
          <div class="hero-actions" style="margin-top:16px">
            <button class="btn btn-secondary" data-action="repair" ${state.busy ? "disabled" : ""}>
              ${state.busy === "repair" ? spinner() : ""} ${esc(t("settings.repair"))}
            </button>
          </div>
          <p class="help" style="margin-top:8px">${esc(t("settings.repairHelp"))}</p>
        </section>
        <section class="card danger-zone">
          <div class="card-head"><h2 class="card-title">${esc(t("settings.danger"))}</h2></div>
          <p class="page-sub">${esc(t("settings.uninstallHelp"))}</p>
          <button class="btn btn-danger" data-action="uninstall" ${state.busy ? "disabled" : ""}>
            ${state.busy === "uninstall" ? spinner() : ""} ${esc(t("settings.uninstall"))}
          </button>
        </section>
      </div>`;
  }

  // ---- diagnostics -----------------------------------------------------

  function diagnosticsScreen() {
    const report = state.diagnostics;
    const issues = report ? report.issues || [] : [];
    const notes = report ? report.notes || [] : [];
    const environment = report ? report.environment || {} : {};
    const lines = [];
    if (report) {
      lines.push([t("home.allowedCountry"), report.allowed_country || ""]);
      lines.push([t("home.resultAllowed"), report.country_verification?.reason || ""]);
      lines.push(["installed", String(report.installed)]);
      lines.push(["claude code", report.claude_code_version || report.original_cli || ""]);
      lines.push(["monitor", String(report.monitor_active)]);
    }
    return `
      <div class="page">
        ${pageHead(
          t("diagnostics.title"),
          "",
          `<button class="btn btn-primary" data-action="diagnose" ${state.busy ? "disabled" : ""}>
             ${state.busy === "diagnostics" ? spinner() : ""} ${esc(state.busy === "diagnostics" ? t("diagnostics.running") : t("diagnostics.run"))}
           </button>`
        )}
        ${
          report
            ? `<section class="card">
                 <div class="card-head">
                   <h2 class="card-title">${esc(report.healthy_configuration ? t("diagnostics.healthy") : t("diagnostics.unhealthy"))}</h2>
                   <button class="btn btn-ghost btn-small" data-action="copy-report">${esc(t("diagnostics.copy"))}</button>
                 </div>
                 <ul class="issues">
                   ${issues.map((issue) => `<li class="issue">${esc(issue)}</li>`).join("")}
                   ${issues.length ? "" : `<li class="issue ok">${esc(t("diagnostics.healthy"))}</li>`}
                   ${notes.map((note) => `<li class="issue note">${esc(note)}</li>`).join("")}
                 </ul>
               </section>
               <section class="card">
                 <h2 class="card-title" style="margin-bottom:14px">${esc(t("diagnostics.environment"))}</h2>
                 <dl class="kv">
                   ${Object.entries(environment)
                     .map(
                       ([key, value]) =>
                         `<dt>${esc(key)}</dt><dd>${esc(
                           typeof value === "object" ? JSON.stringify(value) : value
                         )}</dd>`
                     )
                     .join("")}
                   ${lines.map(([key, value]) => `<dt>${esc(key)}</dt><dd>${esc(value)}</dd>`).join("")}
                 </dl>
               </section>
               <section class="card">
                 <h2 class="card-title" style="margin-bottom:14px">${esc(t("diagnostics.paths"))}</h2>
                 <dl class="kv">
                   <dt>config</dt><dd class="mono">${esc(state.data.paths.config)}</dd>
                   <dt>data</dt><dd class="mono">${esc(state.data.paths.data)}</dd>
                   <dt>log</dt><dd class="mono">${esc(state.data.paths.log)}</dd>
                 </dl>
               </section>`
            : `<section class="card"><div class="empty"><strong>${esc(t("diagnostics.run"))}</strong></div></section>`
        }
      </div>`;
  }

  // ---- about -----------------------------------------------------------

  function aboutScreen() {
    const data = state.data;
    return `
      <div class="page">
        ${pageHead(t("about.title"), t("about.intro"))}
        <section class="card">
          <dl class="kv">
            <dt>version</dt><dd>${esc(data.version)}</dd>
            <dt>${esc(t("diagnostics.environment"))}</dt><dd>${esc(data.platform_label)} · ${esc(data.architecture)}</dd>
            <dt>Python</dt><dd>${esc(data.python)}</dd>
            <dt>${esc(t("about.source"))}</dt>
            <dd><a href="https://github.com/negaar-zahedi/Claude-Geo-Guard" target="_blank" rel="noreferrer noopener">github.com/negaar-zahedi/Claude-Geo-Guard</a></dd>
            <dt>${esc(t("about.license"))}</dt><dd>Apache-2.0</dd>
          </dl>
        </section>
        <section class="card">
          <h2 class="card-title">${esc(t("about.quit"))}</h2>
          <p class="page-sub">${esc(t("about.quitHelp"))}</p>
          <button class="btn btn-secondary" data-action="quit">${esc(t("about.quit"))}</button>
        </section>
      </div>`;
  }

  // ---- rendering -------------------------------------------------------

  function screenHtml() {
    if (!state.data) {
      return `
        <div class="page">
          <section class="card">
            <div class="empty">
              <strong>${esc(t("common.error"))}</strong>
              <p>${esc(state.error || t("common.loading"))}</p>
              <button class="btn btn-primary" data-action="reload">${esc(t("common.retry"))}</button>
            </div>
          </section>
        </div>`;
    }
    if (state.screen === "setup") return setupScreen();
    if (state.screen === "activity") return activityScreen();
    if (state.screen === "settings") return settingsScreen();
    if (state.screen === "diagnostics") return diagnosticsScreen();
    if (state.screen === "about") return aboutScreen();
    return homeScreen();
  }

  function render() {
    if (!STRINGS) return;
    document.documentElement.lang = lang;
    document.documentElement.dir = lang === "fa" ? "rtl" : "ltr";
    document.title = `${t("app.name")}${state.data ? "" : ""}`;
    $("#language-label").textContent = lang === "en" ? "فارسی" : "English";
    document.querySelectorAll("[data-i18n]").forEach((node) => {
      node.textContent = t(node.getAttribute("data-i18n"));
    });
    if (!state.data) {
      $("#app").setAttribute("aria-busy", "false");
      $("#main").innerHTML = screenHtml();
      return;
    }
    $("#version").textContent = `v${state.data.version}`;
    $("#nav").innerHTML = nav();
    $("#sidebar-status").textContent = t(status().key);
    $("#app").setAttribute("aria-busy", "false");
    $("#main").innerHTML = screenHtml();
    if (state.screen === "setup" || state.screen === "settings") fillTimezones();
  }

  function fillTimezones() {
    let zones = [];
    try {
      zones = Intl.supportedValuesOf ? Intl.supportedValuesOf("timeZone") : [];
    } catch (_) {
      zones = [];
    }
    if (!zones.length) zones = ["UTC", "Europe/London", "Europe/Berlin", "America/New_York", "Asia/Tehran", "Asia/Dubai", "Asia/Tokyo"];
    document.querySelectorAll("#timezones, #timezones2").forEach((list) => {
      list.innerHTML = zones.map((zone) => `<option value="${esc(zone)}"></option>`).join("");
    });
  }

  async function loadState(withRender = true) {
    try {
      state.data = await api("state");
      state.error = "";
    } catch (error) {
      state.error = error.message;
      toast(error.message, "error");
    }
    if (withRender) render();
  }

  async function loadLogs() {
    try {
      state.logs = await api("logs?lines=300");
    } catch (error) {
      toast(error.message, "error");
      state.logs = [];
    }
    render();
  }

  // ---- actions ---------------------------------------------------------

  async function withBusy(name, task) {
    if (state.busy) return;
    state.busy = name;
    state.error = "";
    render();
    try {
      return await task();
    } catch (error) {
      state.error = error.message;
      toast(error.message, "error");
    } finally {
      state.busy = "";
      render();
    }
  }

  const actions = {
    reload: () => bootstrap(),
    "start-setup": () => {
      state.wizard = null;
      state.error = "";
      state.screen = "setup";
      render();
    },
    "dismiss-done": () => {
      state.installDone = null;
      render();
    },
    "finish-setup": () => {
      state.installDone = null;
      state.screen = "home";
      render();
    },
    "wizard-next": () => {
      const w = wizard();
      const timezone = $("#timezone");
      if (w.step === 1 && timezone) w.timezone = timezone.value.trim();
      w.step = Math.min(3, w.step + 1);
      render();
    },
    "wizard-back": () => {
      wizard().step = Math.max(1, wizard().step - 1);
      render();
    },
    check: () =>
      withBusy("check", async () => {
        const record = await api("check", { method: "POST", body: {} });
        state.result = record;
        toast(
          record.verdict.allowed ? t("home.resultAllowed") : t("home.resultDenied"),
          record.verdict.allowed ? "ok" : "error"
        );
        state.logs = null;
        await loadState(false);
      }),
    reset: () => {
      state.wizard = null;
      state.draft = null;
    },
    install: () =>
      withBusy("install", async () => {
        const w = wizard();
        const timezone = $("#timezone");
        if (timezone) w.timezone = timezone.value.trim();
        const result = await api("install", {
          method: "POST",
          body: {
            options: {
              country: w.country,
              timezone: w.inherit || !w.timezone ? "inherit" : w.timezone,
              skip_desktop: !w.desktop,
              interval: Number(w.interval),
              split_tunnel: Boolean(w.split),
              success_notifications: true,
              offline_notifications: true,
              enabled: true
            }
          }
        });
        state.installDone = result;
        state.result = null;
        state.logs = null;
        await loadState(false);
        state.screen = "setup";
        toast(t("setup.doneTitle"), "ok");
      }),
    "save-settings": () => {
      const draft = settingsDraft();
      const config = state.data.config;
      const ips = draft.allowed_ips
        .split("\n")
        .map((item) => item.trim())
        .filter(Boolean);
      return withBusy("save", async () => {
        const updated = await api("settings", {
          method: "POST",
          body: {
            settings: {
              allowed_country: draft.allowed_country,
              timezone: draft.timezone.trim() || null,
              interval: Number(draft.interval),
              split_tunnel: Boolean(draft.split_tunnel),
              success_notifications: Boolean(draft.success_notifications),
              offline_notifications: Boolean(draft.offline_notifications),
              allowed_ips: ips
            }
          }
        });
        state.data.config = updated;
        state.draft = null;
        toast(t("settings.saved"), "ok");
      });
    },
    repair: () => {
      const data = state.data;
      const confirmed = window.confirm(t("settings.repairHelp"));
      if (!confirmed) return;
      return withBusy("repair", async () => {
        await api("install", {
          method: "POST",
          body: {
            options: {
              country: data.config.allowed_country,
              timezone: data.config.timezone || "inherit",
              skip_desktop: !data.desktop.guarded,
              interval: data.config.interval,
              split_tunnel: data.config.split_tunnel,
              success_notifications: data.config.success_notifications,
              offline_notifications: data.config.offline_notifications,
              enabled: data.enabled
            }
          }
        });
        await loadState(false);
        toast(t("setup.doneTitle"), "ok");
      });
    },
    uninstall: () => {
      if (!window.confirm(t("settings.uninstallConfirm"))) return;
      return withBusy("uninstall", async () => {
        await api("uninstall", { method: "POST", body: {} });
        state.draft = null;
        state.wizard = null;
        state.result = null;
        state.screen = "home";
        await loadState(false);
        toast(t("settings.uninstall"), "ok");
      });
    },
    "refresh-logs": () =>
      withBusy("logs", async () => {
        state.logs = await api("logs?lines=300");
      }),
    diagnose: () =>
      withBusy("diagnostics", async () => {
        state.diagnostics = await api("diagnostics", { method: "POST", body: {} });
      }),
    "copy-report": async () => {
      try {
        await navigator.clipboard.writeText(JSON.stringify(state.diagnostics, null, 2));
        toast(t("diagnostics.copied"), "ok");
      } catch (_) {
        toast(t("common.error"), "error");
      }
    },
    quit: () =>
      withBusy("quit", async () => {
        await api("quit", { method: "POST", body: {} });
        document.body.innerHTML = `<div class="loading">${esc(t("common.closed"))}</div>`;
      })
  };

  // ---- events ----------------------------------------------------------

  function bind() {
    document.addEventListener("click", async (event) => {
      const screen = event.target.closest("[data-screen]");
      if (screen) {
        const next = screen.getAttribute("data-screen");
        state.screen = next;
        if (next !== "home") state.installDone = null;
        if (next === "activity") {
          state.logs = null;
          loadLogs();
          return;
        }
        if (next === "settings") state.draft = null;
        render();
        return;
      }
      const country = event.target.closest("[data-country]");
      if (country) {
        const w = wizard();
        w.country = country.getAttribute("data-country");
        document.querySelectorAll("[data-country]").forEach((node) => {
          const selected = node === country;
          node.classList.toggle("selected", selected);
          node.setAttribute("aria-selected", String(selected));
        });
        return;
      }
      const action = event.target.closest("[data-action]");
      if (!action) return;
      const name = action.getAttribute("data-action");
      if (name === "filter-countries") return;
      const handler = actions[name];
      if (handler) {
        event.preventDefault();
        handler();
      }
    });

    document.addEventListener("input", (event) => {
      const target = event.target;
      if (target.matches("[data-action='filter-countries']")) {
        const query = target.value.trim().toLowerCase();
        document.querySelectorAll("[data-search]").forEach((node) => {
          node.hidden = query && !node.getAttribute("data-search").includes(query);
        });
        return;
      }
      const wizardField = target.getAttribute("data-wizard");
      if (wizardField === "timezone") {
        wizard().timezone = target.value;
        return;
      }
      const setting = target.getAttribute("data-setting");
      if (setting) {
        const draft = settingsDraft();
        if (target.type === "checkbox") draft[setting] = target.checked;
        else draft[setting] = target.value;
      }
    });

    document.addEventListener("change", (event) => {
      const target = event.target;
      const wizardKind = target.getAttribute("data-wizard");
      if (wizardKind === "interval") {
        wizard().interval = Number(target.value);
        return;
      }
      if (wizardKind === "timezone") {
        wizard().timezone = target.value;
        return;
      }
      const wizardToggle = target.getAttribute("data-wizard-inherit");
      if (wizardToggle !== null) {
        const w = wizard();
        w.inherit = target.checked;
        const input = $("#timezone");
        if (input) input.disabled = w.inherit;
        return;
      }
      const wizardSwitch = target.getAttribute("data-wizard");
      if (wizardSwitch === "desktop" || wizardSwitch === "split") {
        wizard()[wizardSwitch] = target.checked;
        return;
      }
      const enabled = target.getAttribute("data-enabled");
      if (enabled !== null) {
        const value = target.checked;
        withBusy("enabled", async () => {
          await api("enabled", { method: "POST", body: { enabled: value } });
          state.data.enabled = value;
          toast(value ? t("settings.enabled") : t("status.disabled"), "ok");
        });
        return;
      }
      const setting = target.getAttribute("data-setting");
      if (setting) {
        const draft = settingsDraft();
        if (target.type === "checkbox") draft[setting] = target.checked;
        else draft[setting] = target.value;
      }
    });

    $("#language").addEventListener("click", () => {
      lang = lang === "en" ? "fa" : "en";
      try {
        localStorage.setItem("claudeGuard.lang", lang);
      } catch (_) {
        /* Private browsing may refuse storage; the language still switches. */
      }
      render();
    });

    document.addEventListener("keydown", (event) => {
      if (event.key === "Escape" && state.screen === "setup" && !state.busy) {
        state.screen = "home";
        render();
      }
    });
  }

  async function bootstrap() {
    if (!(await loadStrings())) return;
    await loadState(false);
    render();
    if (state.data && state.data.installed) {
      api("logs?lines=40")
        .then((records) => {
          state.logs = records;
          if (state.screen === "home") render();
        })
        .catch(() => {});
    }
  }

  async function init() {
    bind();
    await bootstrap();
    setInterval(() => {
      fetch(`/${TOKEN}/api/ping`, { cache: "no-store" }).catch(() => {});
    }, 20000);
  }

  init();
})();
