/* =========================================================
   MoSubPanel Frontend
   Vanilla JS · Zero external dependencies
   ========================================================= */
(() => {
  "use strict";

  const state = {
    tab: "traffic",
    nodes: [],
    relayHost: "",
    nextRelayPort: 24431,
    settings: null,
    realm: null,
    traffic: null,
    chartDays: 14,
    chartStart: "",
    chartEnd: "",
    chartHost: "__all__",
    chartMode: "billed",
    hostFilter: "all",
    nodeFilter: "all",
    nodeQuery: "",
    collapsedPorts: new Set(),
    logsWrap: false,
    loading: 0,
    lastSync: 0,
    updateInfo: null,
  };

  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));

  /* ---------------------------------------------------------
     Icons (inline SVG, stroke based)
     --------------------------------------------------------- */
  const ICONS = {
    activity: '<path d="M3 12h4l3-8 4 16 3-8h4"/>',
    layers: '<path d="m12 2 10 5-10 5L2 7l10-5z"/><path d="m2 17 10 5 10-5"/><path d="m2 12 10 5 10-5"/>',
    route: '<circle cx="6" cy="19" r="3"/><circle cx="18" cy="5" r="3"/><path d="M9 19h8.5a3.5 3.5 0 0 0 0-7h-11a3.5 3.5 0 0 1 0-7H15"/>',
    sliders: '<path d="M4 21v-7"/><path d="M4 10V3"/><path d="M12 21v-9"/><path d="M12 8V3"/><path d="M20 21v-5"/><path d="M20 12V3"/><path d="M1 14h6"/><path d="M9 8h6"/><path d="M17 16h6"/>',
    refresh: '<path d="M21 12a9 9 0 1 1-2.64-6.36"/><path d="M21 3v6h-6"/>',
    copy: '<rect x="9" y="9" width="12" height="12" rx="2.5"/><path d="M5 15H4.5A2.5 2.5 0 0 1 2 12.5v-8A2.5 2.5 0 0 1 4.5 2h8A2.5 2.5 0 0 1 15 4.5V5"/>',
    plus: '<path d="M12 5v14"/><path d="M5 12h14"/>',
    logout: '<path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"/><path d="m16 17 5-5-5-5"/><path d="M21 12H9"/>',
    sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2v2"/><path d="M12 20v2"/><path d="m4.93 4.93 1.41 1.41"/><path d="m17.66 17.66 1.41 1.41"/><path d="M2 12h2"/><path d="M20 12h2"/><path d="m6.34 17.66-1.41 1.41"/><path d="m19.07 4.93-1.41 1.41"/>',
    moon: '<path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/>',
    x: '<path d="M18 6 6 18"/><path d="m6 6 12 12"/>',
    check: '<path d="M20 6 9 17l-5-5"/>',
    alert: '<path d="M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z"/><path d="M12 9v4"/><path d="M12 17h.01"/>',
    info: '<circle cx="12" cy="12" r="10"/><path d="M12 16v-4"/><path d="M12 8h.01"/>',
    edit: '<path d="M12 20h9"/><path d="M16.5 3.5a2.12 2.12 0 0 1 3 3L7 19l-4 1 1-4L16.5 3.5z"/>',
    trash: '<path d="M3 6h18"/><path d="M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/><path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/><path d="M10 11v6"/><path d="M14 11v6"/>',
    terminal: '<path d="m4 17 6-6-6-6"/><path d="M12 19h8"/>',
    code: '<path d="m16 18 6-6-6-6"/><path d="m8 6-6 6 6 6"/>',
    qr: '<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><path d="M14 14h3v3h-3z"/><path d="M20 14v.01"/><path d="M14 20h.01"/><path d="M17 20h4v-3"/>',
    search: '<circle cx="11" cy="11" r="7"/><path d="m21 21-4.3-4.3"/>',
    server: '<rect x="2" y="3" width="20" height="8" rx="2"/><rect x="2" y="13" width="20" height="8" rx="2"/><path d="M6 7h.01"/><path d="M6 17h.01"/>',
    cpu: '<rect x="5" y="5" width="14" height="14" rx="2"/><rect x="9" y="9" width="6" height="6"/><path d="M9 1v4"/><path d="M15 1v4"/><path d="M9 19v4"/><path d="M15 19v4"/><path d="M1 9h4"/><path d="M1 15h4"/><path d="M19 9h4"/><path d="M19 15h4"/>',
    network: '<rect x="9" y="2" width="6" height="6" rx="1"/><rect x="2" y="16" width="6" height="6" rx="1"/><rect x="16" y="16" width="6" height="6" rx="1"/><path d="M5 16v-3a1 1 0 0 1 1-1h12a1 1 0 0 1 1 1v3"/><path d="M12 12V8"/>',
    globe: '<circle cx="12" cy="12" r="10"/><path d="M2 12h20"/><path d="M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10z"/>',
    clock: '<circle cx="12" cy="12" r="10"/><path d="M12 6v6l4 2"/>',
    calendar: '<rect x="3" y="4" width="18" height="18" rx="2"/><path d="M16 2v4"/><path d="M8 2v4"/><path d="M3 10h18"/>',
    zap: '<path d="M13 2 3 14h9l-1 8 10-12h-9l1-8z"/>',
    link: '<path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71"/><path d="M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71"/>',
    file: '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><path d="M14 2v6h6"/><path d="M8 13h8"/><path d="M8 17h5"/>',
    eye: '<path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
    eyeOff: '<path d="M9.9 4.2A10.8 10.8 0 0 1 12 4c6.5 0 10 8 10 8a18 18 0 0 1-2.2 3.2"/><path d="M6.6 6.6A17.6 17.6 0 0 0 2 12s3.5 8 10 8a9.7 9.7 0 0 0 5.4-1.6"/><path d="M14.1 14.1a3 3 0 1 1-4.2-4.2"/><path d="m2 2 20 20"/>',
    key: '<circle cx="7.5" cy="15.5" r="5.5"/><path d="m21 2-9.6 9.6"/><path d="m15.5 7.5 3 3L22 7l-3-3"/>',
    lock: '<rect x="3" y="11" width="18" height="11" rx="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/>',
    shield: '<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/><path d="M12 8v4"/><path d="M12 16h.01"/>',
    grip: '<circle cx="9" cy="6" r="1"/><circle cx="15" cy="6" r="1"/><circle cx="9" cy="12" r="1"/><circle cx="15" cy="12" r="1"/><circle cx="9" cy="18" r="1"/><circle cx="15" cy="18" r="1"/>',
    chevUp: '<path d="m18 15-6-6-6 6"/>',
    chevDown: '<path d="m6 9 6 6 6-6"/>',
    arrowRight: '<path d="M5 12h14"/><path d="m12 5 7 7-7 7"/>',
    arrowDown: '<path d="M12 5v14"/><path d="m19 12-7 7-7-7"/>',
    arrowUp: '<path d="M12 19V5"/><path d="m5 12 7-7 7 7"/>',
    rotate: '<path d="M3 12a9 9 0 1 0 2.64-6.36"/><path d="M3 3v6h6"/>',
    power: '<path d="M18.36 6.64a9 9 0 1 1-12.73 0"/><path d="M12 2v10"/>',
    clipboard: '<rect x="8" y="2" width="8" height="4" rx="1"/><path d="M16 4h2a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h2"/><path d="M9 12h6"/><path d="M9 16h6"/>',
    wrap: '<path d="M3 6h18"/><path d="M3 12h15a3 3 0 1 1 0 6h-4"/><path d="m16 16-2 2 2 2"/><path d="M3 18h7"/>',
    gauge: '<path d="M12 14 15.5 9.5"/><path d="M3.3 19a10 10 0 1 1 17.4 0"/>',
    database: '<ellipse cx="12" cy="5" rx="9" ry="3"/><path d="M3 5v14c0 1.7 4 3 9 3s9-1.3 9-3V5"/><path d="M3 12c0 1.7 4 3 9 3s9-1.3 9-3"/>',
    inbox: '<path d="M22 12h-6l-2 3h-4l-2-3H2"/><path d="M5.45 5.11 2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.45-6.89A2 2 0 0 0 16.76 4H7.24a2 2 0 0 0-1.79 1.11z"/>',
    folder: '<path d="M4 20h16a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-7.9a2 2 0 0 1-1.7-.9L9.6 3.9A2 2 0 0 0 7.9 3H4a2 2 0 0 0-2 2v13c0 1.1.9 2 2 2z"/>',
    download: '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><path d="m7 10 5 5 5-5"/><path d="M12 15V3"/>',
    external: '<path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"/><path d="M15 3h6v6"/><path d="M10 14 21 3"/>',
  };

  function icon(name, cls = "") {
    const p = ICONS[name];
    if (!p) return "";
    return `<svg class="ico ${cls}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${p}</svg>`;
  }

  function hydrateIcons(root = document) {
    $$("i[data-icon]", root).forEach((el) => {
      const name = el.dataset.icon === "theme" ? themeIconName() : el.dataset.icon;
      el.innerHTML = icon(name);
    });
  }

  /* ---------------------------------------------------------
     Utils
     --------------------------------------------------------- */
  function esc(s) {
    return String(s ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  const UNITS = ["B", "KB", "MB", "GB", "TB", "PB"];
  function bytesParts(b) {
    const n = Number(b || 0);
    if (n <= 0) return ["0", "B"];
    let idx = 0;
    let val = n;
    while (val >= 1024 && idx < UNITS.length - 1) {
      val /= 1024;
      idx++;
    }
    const num = idx === 0 ? String(Math.round(val)) : (val >= 100 ? val.toFixed(1) : val.toFixed(2));
    return [num, UNITS[idx]];
  }
  function fmtBytes(b) {
    const [v, u] = bytesParts(b);
    return `${v} ${u}`;
  }

  function fmtUptime(sec) {
    sec = Number(sec || 0);
    if (!sec) return "—";
    const d = Math.floor(sec / 86400);
    const h = Math.floor((sec % 86400) / 3600);
    const m = Math.floor((sec % 3600) / 60);
    if (d > 0) return `${d}天 ${h}时`;
    if (h > 0) return `${h}时 ${m}分`;
    return `${m}分`;
  }

  function fmtAgo(ts) {
    if (!ts) return "从未上报";
    const diff = Math.max(0, Math.floor(Date.now() / 1000) - Number(ts));
    if (diff < 60) return `${diff} 秒前`;
    if (diff < 3600) return `${Math.floor(diff / 60)} 分钟前`;
    if (diff < 86400) return `${Math.floor(diff / 3600)} 小时前`;
    return `${Math.floor(diff / 86400)} 天前`;
  }

  function fmtDateTime(ts) {
    if (!ts) return "";
    const d = new Date(Number(ts) * 1000);
    const p = (n) => String(n).padStart(2, "0");
    return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`;
  }

  function fmtClock(ms) {
    const d = new Date(ms);
    const p = (n) => String(n).padStart(2, "0");
    return `${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`;
  }

  function weekday(day) {
    const d = new Date(`${day}T00:00:00`);
    return isNaN(d) ? "" : "周" + "日一二三四五六"[d.getDay()];
  }

  function protoText(p) {
    p = String(p || "tcp").toLowerCase();
    return p === "both" ? "TCP+UDP" : p.toUpperCase();
  }

  function pctClass(p) {
    return p >= 90 ? "danger" : p >= 70 ? "warn" : "";
  }

  function isAgentOutdated(cur, latest) {
    if (!cur || !latest) return false;
    const pa = String(cur).replace(/^v/i, "").split(".").map((n) => parseInt(n, 10) || 0);
    const pb = String(latest).replace(/^v/i, "").split(".").map((n) => parseInt(n, 10) || 0);
    const len = Math.max(pa.length, pb.length);
    for (let i = 0; i < len; i++) {
      const a = pa[i] || 0;
      const b = pb[i] || 0;
      if (a !== b) return a < b;
    }
    return false;
  }

  function debounce(fn, ms) {
    let t;
    return (...a) => {
      clearTimeout(t);
      t = setTimeout(() => fn(...a), ms);
    };
  }

  /* ---------------------------------------------------------
     Toasts
     --------------------------------------------------------- */
  const TOAST_ICONS = { success: "check", error: "x", warn: "alert", info: "info" };
  function toast(msg, type = "info") {
    const box = $("#toast-container");
    const life = type === "error" ? 5200 : 3800;
    const el = document.createElement("div");
    el.className = `toast ${type}`;
    el.style.setProperty("--life", `${life}ms`);
    el.innerHTML = `
      <span class="toast-ico">${icon(TOAST_ICONS[type] || "info")}</span>
      <span class="toast-msg"></span>
      <button class="toast-close" aria-label="关闭">${icon("x")}</button>`;
    $(".toast-msg", el).textContent = msg;
    const remove = () => {
      if (el.classList.contains("out")) return;
      el.classList.add("out");
      setTimeout(() => el.remove(), 220);
    };
    $(".toast-close", el).onclick = remove;
    box.appendChild(el);
    while (box.children.length > 4) box.firstElementChild.remove();
    setTimeout(remove, life);
  }

  async function copyText(text, label = "已复制到剪贴板") {
    if (!text) return;
    try {
      await navigator.clipboard.writeText(text);
      toast(label, "success");
    } catch {
      const ta = document.createElement("textarea");
      ta.value = text;
      ta.setAttribute("readonly", "");
      ta.style.cssText = "position:fixed;top:-1000px;opacity:0;";
      document.body.appendChild(ta);
      ta.select();
      try {
        document.execCommand("copy");
        toast(label, "success");
      } catch {
        toast("复制失败，请手动选择复制", "error");
      }
      ta.remove();
    }
  }

  async function withBusy(btn, fn) {
    if (!btn) return fn();
    if (btn.classList.contains("is-busy")) return;
    btn.classList.add("is-busy");
    btn.disabled = true;
    try {
      return await fn();
    } finally {
      btn.classList.remove("is-busy");
      btn.disabled = false;
    }
  }

  function showFwBanner(text) {
    $("#fw-banner-text").textContent = text;
    $("#fw-banner").classList.remove("hidden");
  }
  $("#fw-banner-close").addEventListener("click", () => $("#fw-banner").classList.add("hidden"));

  /* ---------------------------------------------------------
     API
     --------------------------------------------------------- */
  function setSync(mode) {
    const pill = $("#sync-pill");
    const txt = $("#sync-text");
    pill.classList.remove("loading", "error");
    if (mode === "loading") {
      pill.classList.add("loading");
      txt.textContent = "同步中…";
    } else if (mode === "error") {
      pill.classList.add("error");
      txt.textContent = "同步失败";
    } else {
      state.lastSync = Date.now();
      txt.textContent = `更新于 ${fmtClock(state.lastSync)}`;
    }
  }

  async function api(path, opts = {}) {
    const res = await fetch(path, {
      credentials: "same-origin",
      headers: { "Content-Type": "application/json", ...(opts.headers || {}) },
      ...opts,
    });
    const data = await res.json().catch(() => ({}));
    if (res.status === 401 && path !== "/api/auth/login") {
      showLogin();
      throw new Error(data.error || "会话已过期，请重新登录");
    }
    if (!res.ok) {
      throw new Error(data.error || `请求失败 (${res.status})`);
    }
    return data;
  }

  async function tracked(fn) {
    state.loading++;
    setSync("loading");
    $("#btn-refresh").classList.add("spinning");
    let ok = true;
    try {
      return await fn();
    } catch (e) {
      ok = false;
      throw e;
    } finally {
      state.loading = Math.max(0, state.loading - 1);
      if (!state.loading) {
        $("#btn-refresh").classList.remove("spinning");
        setSync(ok ? "ok" : "error");
      }
    }
  }

  /* ---------------------------------------------------------
     Theme
     --------------------------------------------------------- */
  function currentTheme() {
    return document.documentElement.getAttribute("data-theme") === "light" ? "light" : "dark";
  }
  function themeIconName() {
    return currentTheme() === "dark" ? "sun" : "moon";
  }
  function applyTheme(t, persist = true) {
    document.documentElement.setAttribute("data-theme", t);
    $('meta[name="theme-color"]').setAttribute("content", t === "dark" ? "#0a0c10" : "#f5f6f9");
    if (persist) {
      try {
        localStorage.setItem("mosub-theme", t);
      } catch {}
    }
    $$("[data-theme-toggle] i[data-icon]").forEach((el) => (el.innerHTML = icon(themeIconName())));
    $$(".theme-label").forEach((el) => (el.textContent = t === "dark" ? "浅色" : "深色"));
    if (state.traffic) renderTrafficChart();
  }
  document.addEventListener("click", (e) => {
    const b = e.target.closest("[data-theme-toggle]");
    if (b) applyTheme(currentTheme() === "dark" ? "light" : "dark");
  });

  /* ---------------------------------------------------------
     Modal
     --------------------------------------------------------- */
  let modalReturnFocus = null;
  function lockScroll(on) {
    document.body.style.overflow = on ? "hidden" : "";
  }

  function openModal({ title, subtitle = "", bodyHtml, footerHtml = "", wide = false, onMount = null }) {
    const bd = $("#modal-backdrop");
    const dlg = $("#modal-dialog");
    const wasOpen = !bd.classList.contains("hidden");
    if (!wasOpen) modalReturnFocus = document.activeElement;
    dlg.classList.toggle("wide", !!wide);
    $("#modal-title").textContent = title;
    $("#modal-subtitle").textContent = subtitle;
    $("#modal-body").innerHTML = bodyHtml;
    $("#modal-footer").innerHTML = footerHtml;
    hydrateIcons(dlg);
    bd.classList.remove("hidden");
    bd.setAttribute("aria-hidden", "false");
    lockScroll(true);
    requestAnimationFrame(() => bd.classList.add("open"));
    $("#modal-body").scrollTop = 0;
    if (onMount) onMount($("#modal-body"), $("#modal-footer"));
    setTimeout(() => {
      const f = $("#modal-body input:not([readonly]):not([type=hidden]), #modal-body textarea, #modal-body select", dlg);
      if (f && window.matchMedia("(hover: hover)").matches) f.focus();
    }, 60);
  }

  function closeModal() {
    const bd = $("#modal-backdrop");
    if (bd.classList.contains("hidden")) return;
    bd.classList.remove("open");
    bd.setAttribute("aria-hidden", "true");
    setTimeout(() => {
      if (!bd.classList.contains("open")) {
        bd.classList.add("hidden");
        $("#modal-body").innerHTML = "";
        if ($("#confirm-backdrop").classList.contains("hidden")) lockScroll(false);
      }
    }, 200);
    if (modalReturnFocus && modalReturnFocus.focus) modalReturnFocus.focus({ preventScroll: true });
  }

  $("#modal-close").addEventListener("click", closeModal);
  $("#modal-backdrop").addEventListener("mousedown", (e) => {
    if (e.target === e.currentTarget) closeModal();
  });
  // Enter inside single-line inputs submits; Ctrl/Cmd+Enter anywhere submits
  $("#modal-dialog").addEventListener("keydown", (e) => {
    if (e.key !== "Enter" || e.isComposing) return;
    const save = $("#m-save", $("#modal-footer"));
    if (!save) return;
    const tag = e.target.tagName;
    if (e.ctrlKey || e.metaKey || (tag === "INPUT" && e.target.type !== "checkbox")) {
      e.preventDefault();
      save.click();
    }
  });

  function modalFooter(saveText, { cancelText = "取消", hint = true, saveIcon = "check" } = {}) {
    return `
      ${hint ? `<span class="hint"><kbd>Ctrl</kbd>+<kbd>Enter</kbd> 提交</span><span class="spacer"></span>` : ""}
      <button class="btn btn-ghost" id="m-cancel">${cancelText}</button>
      <button class="btn btn-primary" id="m-save">${icon(saveIcon)}<span>${saveText}</span></button>`;
  }

  /* Confirm dialog → Promise<false | { checked }> */
  let confirmResolve = null;
  function confirmDialog({ title, message = "", okText = "确定", cancelText = "取消", tone = "danger", checkbox = null }) {
    const bd = $("#confirm-backdrop");
    $("#confirm-title").textContent = title;
    $("#confirm-msg").textContent = message;
    const ico = $("#confirm-ico");
    ico.className = `confirm-ico ${tone}`;
    ico.innerHTML = icon(tone === "danger" ? "trash" : tone === "warn" ? "alert" : "info");
    const ok = $("#confirm-ok");
    ok.textContent = okText;
    ok.className = `btn ${tone === "danger" ? "btn-danger" : "btn-primary"}`;
    $("#confirm-cancel").textContent = cancelText;
    const row = $("#confirm-check-row");
    if (checkbox) {
      row.classList.remove("hidden");
      $("#confirm-check-label").textContent = checkbox.label;
      $("#confirm-check").checked = !!checkbox.checked;
    } else {
      row.classList.add("hidden");
    }
    if (confirmResolve) confirmResolve(false);
    bd.classList.remove("hidden");
    bd.setAttribute("aria-hidden", "false");
    lockScroll(true);
    requestAnimationFrame(() => bd.classList.add("open"));
    const prevFocus = document.activeElement;
    setTimeout(() => ok.focus(), 50);
    return new Promise((resolve) => {
      confirmResolve = (val) => {
        confirmResolve = null;
        bd.classList.remove("open");
        bd.setAttribute("aria-hidden", "true");
        setTimeout(() => {
          bd.classList.add("hidden");
          if ($("#modal-backdrop").classList.contains("hidden")) lockScroll(false);
        }, 200);
        if (prevFocus && prevFocus.focus) prevFocus.focus({ preventScroll: true });
        resolve(val);
      };
    });
  }
  $("#confirm-ok").addEventListener("click", () => confirmResolve && confirmResolve({ checked: $("#confirm-check").checked }));
  $("#confirm-cancel").addEventListener("click", () => confirmResolve && confirmResolve(false));
  $("#confirm-backdrop").addEventListener("mousedown", (e) => {
    if (e.target === e.currentTarget && confirmResolve) confirmResolve(false);
  });

  /* ---------------------------------------------------------
     Reveal password toggles
     --------------------------------------------------------- */
  document.addEventListener("click", (e) => {
    const b = e.target.closest("[data-reveal]");
    if (!b) return;
    const inp = document.getElementById(b.dataset.reveal);
    if (!inp) return;
    const show = inp.type === "password";
    inp.type = show ? "text" : "password";
    b.innerHTML = icon(show ? "eyeOff" : "eye");
  });

  /* ---------------------------------------------------------
     Auth
     --------------------------------------------------------- */
  function hideBoot() {
    const b = $("#boot-view");
    if (!b) return;
    b.classList.add("fade");
    setTimeout(() => b.remove(), 320);
  }

  function showLogin() {
    hideBoot();
    closeModal();
    $("#app-view").classList.add("hidden");
    $("#login-view").classList.remove("hidden");
    setTimeout(() => $("#login-password").focus(), 50);
  }

  function showApp() {
    hideBoot();
    $("#login-view").classList.add("hidden");
    $("#app-view").classList.remove("hidden");
  }

  $("#login-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const errEl = $("#login-error");
    errEl.classList.add("hidden");
    await withBusy($("#login-btn"), async () => {
      try {
        await api("/api/auth/login", {
          method: "POST",
          body: JSON.stringify({ password: $("#login-password").value }),
        });
        $("#login-password").value = "";
        showApp();
        switchTab(tabFromHash() || state.tab, { load: false });
        await loadAll();
      } catch (err) {
        errEl.textContent = err.message;
        errEl.classList.remove("hidden");
        $("#login-password").select();
      }
    });
  });

  $("#btn-logout").addEventListener("click", async () => {
    await api("/api/auth/logout", { method: "POST" }).catch(() => {});
    showLogin();
    toast("已安全退出", "info");
  });

  /* ---------------------------------------------------------
     Tabs / routing
     --------------------------------------------------------- */
  const TAB_META = {
    traffic: ["流量统计", "实时监控各落地机与中转端口流量"],
    nodes: ["节点 & 订阅", "管理代理节点、一键 YD 中转并生成 Clash Meta 订阅"],
    realm: ["Realm 中转", "服务状态、端口转发规则与运行日志"],
    settings: ["系统设置", "订阅参数、中转主机、Agent 密钥与密码"],
  };
  const TABS = Object.keys(TAB_META);

  function tabFromHash() {
    const h = location.hash.replace(/^#\/?/, "");
    return TABS.includes(h) ? h : null;
  }

  function switchTab(tab, { load = true } = {}) {
    if (!TABS.includes(tab)) tab = "traffic";
    const changed = state.tab !== tab;
    state.tab = tab;
    $$("[data-tab]").forEach((el) => el.classList.toggle("active", el.dataset.tab === tab));
    $$(".tab-panel").forEach((el) => el.classList.toggle("hidden", el.id !== `tab-${tab}`));
    const [title, meta] = TAB_META[tab];
    $("#page-title").textContent = title;
    $("#page-meta").textContent = meta;
    document.title = `${title} · MoSubPanel`;
    if (location.hash !== `#${tab}`) history.replaceState(null, "", `#${tab}`);
    if (changed) window.scrollTo(0, 0);
    if (!load) return;
    if (tab === "traffic") loadTraffic();
    if (tab === "nodes") loadNodes();
    if (tab === "realm") loadRealm();
    if (tab === "settings") loadSettings();
    if (tab === "traffic" && state.traffic) requestAnimationFrame(renderTrafficChart);
  }

  $$("[data-tab]").forEach((btn) => btn.addEventListener("click", () => switchTab(btn.dataset.tab)));
  window.addEventListener("hashchange", () => {
    const t = tabFromHash();
    if (t && t !== state.tab && !$("#app-view").classList.contains("hidden")) switchTab(t);
  });
  $("#btn-refresh").addEventListener("click", () => switchTab(state.tab));

  window.addEventListener("scroll", () => {
    $(".topbar").classList.toggle("scrolled", window.scrollY > 4);
  }, { passive: true });

  /* ---------------------------------------------------------
     Loaders
     --------------------------------------------------------- */
  async function loadAll() {
    const extra = state.tab === "realm" ? [loadRealm()] : [];
    await Promise.all([loadSettings(), loadNodes(), loadTraffic(), ...extra]);
    if (state.tab !== "realm") loadRealm({ silent: true });
  }

  async function loadSettings() {
    try {
      const s = await tracked(() => api("/api/settings"));
      state.settings = s;
      renderSettings();
    } catch (e) {
      toast(e.message, "error");
    }
  }

  async function loadNodes() {
    if (!state.nodes.length && !$("#nodes-list").children.length) {
      $("#nodes-list").innerHTML = Array(3).fill('<div class="skeleton sk-node"></div>').join("");
    }
    try {
      const data = await tracked(() => api("/api/nodes"));
      state.nodes = data.nodes || [];
      state.relayHost = data.relay_host || "";
      state.nextRelayPort = data.next_relay_port || 24431;
      renderNodes();
      if (state.traffic) renderKpis();
    } catch (e) {
      toast(e.message, "error");
    }
  }

  async function loadRealm({ silent = false } = {}) {
    try {
      const data = await (silent ? api("/api/realm") : tracked(() => api("/api/realm")));
      state.realm = data;
      renderRealm();
    } catch (e) {
      if (!silent) toast(e.message, "error");
    }
  }

  async function loadTraffic({ silent = false } = {}) {
    if (!state.traffic) {
      $("#traffic-kpis").innerHTML = Array(4).fill('<div class="skeleton sk-card"></div>').join("");
      $("#hosts-grid").innerHTML = Array(2).fill('<div class="skeleton sk-host"></div>').join("");
    }
    const qs = new URLSearchParams();
    if (state.chartDays === "custom" && (state.chartStart || state.chartEnd)) {
      if (state.chartStart) qs.set("start", state.chartStart);
      if (state.chartEnd) qs.set("end", state.chartEnd);
    } else {
      qs.set("days", String(state.chartDays));
    }
    const url = `/api/traffic/dashboard?${qs.toString()}`;
    try {
      const data = await (silent ? api(url) : tracked(() => api(url)));
      state.traffic = data;
      const startInp = $("#chart-start");
      const endInp = $("#chart-end");
      if (startInp && endInp && data.range) {
        startInp.value = data.range.start || "";
        endInp.value = data.range.end || "";
        if (data.date_bounds) {
          startInp.min = data.date_bounds.earliest || "";
          endInp.min = data.date_bounds.earliest || "";
        }
      }
      if (silent) setSync("ok");
      renderTraffic();
    } catch (e) {
      if (!silent) toast(e.message, "error");
      else setSync("error");
    }
  }

  /* ---------------------------------------------------------
     Render: Traffic
     --------------------------------------------------------- */
  function renderKpis() {
    const t = state.traffic;
    if (!t) return;
    const s = t.summary;
    const enabledNodes = state.nodes.reduce(
      (acc, n) => acc + (n.enabled ? 1 + (n.relay && n.relay.enabled ? 1 : 0) : 0),
      0
    );
    const relayCount = state.nodes.filter((n) => n.enabled && n.relay && n.relay.enabled).length;
    const split = (a, b, labelA = "落地", labelB = "中转") => {
      const tot = a + b;
      const r = tot ? (a / tot) * 100 : 50;
      return `<div class="kpi-split" title="${labelA} ${r.toFixed(0)}% · ${labelB} ${(100 - r).toFixed(0)}%"><i class="rx" style="width:${tot ? r : 0}%"></i><i class="tx" style="width:${tot ? 100 - r : 0}%"></i></div>`;
    };
    const big = (b) => {
      const [v, u] = bytesParts(b);
      return `${v}<small>${u}</small>`;
    };
    const offline = s.hosts_total - s.hosts_online;
    const todayBilled = s.today_billed ?? (s.today_rx + s.today_tx);
    const cycleBilled = s.cycle_billed ?? (s.cycle_rx + s.cycle_tx);
    const lToday = s.landing_today_billed ?? 0;
    const rToday = s.relay_today_billed ?? 0;
    const lCycle = s.landing_cycle_billed ?? 0;
    const rCycle = s.relay_cycle_billed ?? 0;
    $("#traffic-kpis").innerHTML = `
      <div class="kpi-card" style="--kpi-glow:var(--green-soft);--kpi-color:var(--green)">
        <div class="kpi-head"><span class="kpi-label">在线服务器</span><span class="kpi-ico">${icon("server")}</span></div>
        <div class="kpi-value">${s.hosts_online}<small>/ ${s.hosts_total} 台</small></div>
        <div class="kpi-sub">${offline > 0 ? `<span style="color:var(--red)">● ${offline} 台离线</span>` : `<span style="color:var(--green)">● 全部在线</span>`}<span>心跳 30s</span></div>
      </div>
      <div class="kpi-card" style="--kpi-glow:var(--rx-soft);--kpi-color:var(--rx)">
        <div class="kpi-head"><span class="kpi-label">今日计费流量</span><span class="kpi-ico">${icon("activity")}</span></div>
        <div class="kpi-value">${big(todayBilled)}</div>
        <div class="kpi-sub"><span class="rx-c">落地 ${fmtBytes(lToday)}</span><span class="tx-c">中转 ${fmtBytes(rToday)}</span></div>
        ${split(lToday, rToday)}
      </div>
      <div class="kpi-card" style="--kpi-glow:var(--tx-soft);--kpi-color:var(--tx)">
        <div class="kpi-head"><span class="kpi-label">本周期计费累计</span><span class="kpi-ico">${icon("calendar")}</span></div>
        <div class="kpi-value">${big(cycleBilled)}</div>
        <div class="kpi-sub"><span class="rx-c">落地 ${fmtBytes(lCycle)}</span><span class="tx-c">中转 ${fmtBytes(rCycle)}</span></div>
        ${split(lCycle, rCycle)}
      </div>
      <div class="kpi-card">
        <div class="kpi-head"><span class="kpi-label">订阅生效节点</span><span class="kpi-ico">${icon("layers")}</span></div>
        <div class="kpi-value">${enabledNodes}<small>个</small></div>
        <div class="kpi-sub"><span>直连 ${enabledNodes - relayCount}</span><span>YD 中转 ${relayCount}</span></div>
      </div>`;
  }

  function renderTraffic() {
    const t = state.traffic;
    if (!t) return;
    renderKpis();

    // chart host selector
    const sel = $("#chart-host-select");
    const prev = state.chartHost;
    sel.innerHTML = `<option value="__all__">全部服务器</option>` +
      t.hosts.map((h) => `<option value="${esc(h.host_id)}">${esc(h.display_name || h.host_id)}</option>`).join("");
    if (prev === "__all__" || t.hosts.some((h) => h.host_id === prev)) {
      sel.value = prev;
    } else {
      state.chartHost = "__all__";
      sel.value = "__all__";
    }
    renderTrafficChart();
    renderHosts();
  }

  function renderHosts() {
    const t = state.traffic;
    const grid = $("#hosts-grid");
    const hosts = t.hosts.filter((h) => state.hostFilter === "all" || h.role === state.hostFilter);
    const landing = t.hosts.filter((h) => h.role !== "relay").length;
    $("#hosts-caption").textContent = t.hosts.length
      ? `共 ${t.hosts.length} 台 · 落地 ${landing} · 中转 ${t.hosts.length - landing}`
      : "网卡与端口流量明细";

    if (!t.hosts.length) {
      grid.innerHTML = emptyState({
        icon: "server",
        title: "还没有监控服务器",
        text: "添加服务器后复制一键安装命令到落地机 / 中转机执行，即可自动接入流量统计。",
        action: `<button class="btn btn-primary btn-sm" data-empty-add-host>${icon("plus")}添加服务器</button>`,
      });
      $("[data-empty-add-host]", grid).onclick = () => openHostModal(null);
      return;
    }
    if (!hosts.length) {
      grid.innerHTML = emptyState({ icon: "search", title: "没有匹配的服务器", text: "切换筛选条件查看其他服务器。" });
      return;
    }

    grid.innerHTML = hosts.map(hostCardHtml).join("");
    $$("[data-host-act]", grid).forEach((btn) => {
      btn.addEventListener("click", () => handleHostAction(btn.dataset.hostAct, btn.dataset.id, btn));
    });
    $$("[data-del-port]", grid).forEach((btn) => {
      btn.addEventListener("click", () => handleDeletePortCounter(btn.dataset.hostId, btn.dataset.delPort, btn.dataset.portLabel, btn));
    });
    $$("[data-ports-toggle]", grid).forEach((btn) => {
      btn.addEventListener("click", () => {
        const id = btn.dataset.portsToggle;
        const box = btn.closest(".ports");
        const collapsed = box.classList.toggle("collapsed");
        if (collapsed) state.collapsedPorts.add(id);
        else state.collapsedPorts.delete(id);
      });
    });
  }

  function hostCardHtml(h) {
    const isRelay = h.role === "relay";
    const roleBadge = isRelay
      ? `<span class="badge badge-amber">中转机</span>`
      : `<span class="badge badge-cyan">落地机</span>`;
    const qModeLabel = h.quota_mode === "tx" ? "仅出站 TX" : h.quota_mode === "rx" ? "仅入站 RX" : "双向合计";
    const qPct = Number(h.quota_percent || 0);
    const qClass = qPct >= 100 ? "danger" : qPct >= 80 ? "warn" : "";
    const cpu = Number(h.cpu_percent || 0);
    const mem = Number(h.mem_percent || 0);
    const nic = h.nic_stats || {};

    const quotaHtml = h.monthly_quota_gb > 0
      ? `<div class="quota-box">
           <div class="quota-head">
             <span>月额度 · ${qModeLabel} · 每月 ${h.reset_day} 日重置</span>
             <span class="quota-pct" style="${qClass ? `color:var(--${qClass === "danger" ? "red" : "amber"})` : ""}">${qPct}%</span>
           </div>
           <div class="progress-track"><div class="progress-fill ${qClass}" style="width:${Math.min(100, qPct)}%"></div></div>
           <div class="quota-head" style="margin-top:8px">
             <span>自 ${esc(h.cycle_start)} 起</span>
             <span class="num"><strong>${fmtBytes(h.quota_used_bytes)}</strong> / ${h.monthly_quota_gb} GB</span>
           </div>
         </div>`
      : `<div class="quota-box">
           <div class="quota-head">
             <span>本周期 · ${qModeLabel} · 自 ${esc(h.cycle_start)}</span>
             <span class="num"><strong style="color:var(--text)">计费 ${fmtBytes(nic.cycle_billed ?? h.quota_used_bytes)}</strong></span>
           </div>
           <div class="quota-dual"><span class="rx-c">↓ ${fmtBytes(nic.cycle_rx)}</span><span class="tx-c">↑ ${fmtBytes(nic.cycle_tx)}</span><span class="faint">未设额度</span></div>
         </div>`;

    const ports = h.port_stats || [];
    const ps = h.port_summary || null;
    const collapsed = state.collapsedPorts.has(h.host_id);
    const latestAgentVer = state.traffic?.latest_agent_version || "";
    const agentOutdated = isAgentOutdated(h.agent_version, latestAgentVer);
    const activePortCount = ports.filter((p) => p.active !== false).length;

    const renderPortRow = (p) => {
      const inactive = p.active === false;
      const isSvc = p.kind === "service";
      const cycleBilled = p.cycle_billed ?? ((p.cycle_rx || 0) + (p.cycle_tx || 0));
      const histTip = `本周期按 ${qModeLabel} 计费 · 历史总累计 入 ${fmtBytes(p.total_rx)} / 出 ${fmtBytes(p.total_tx)}`;
      return `
        <tr class="${inactive ? "port-inactive" : ""}">
          <td data-label="">
            <span class="port-label">
              <strong>${esc(p.label)}</strong>
              <span class="badge mono">${esc(String(p.proto || "").toUpperCase())}/${esc(p.port)}</span>
              ${isSvc ? `<span class="badge">本机</span>` : ""}
              ${inactive ? `<span class="badge">已停用</span><button type="button" class="btn-icon sm danger port-del-btn" data-host-id="${esc(h.host_id)}" data-del-port="${esc(p.metric_key)}" data-port-label="${esc(p.label)}" title="清理已停用端口记录">${icon("trash")}</button>` : ""}
            </span>
          </td>
          <td class="num" data-label="今日"><span class="pair"><span class="rx-c">${fmtBytes(p.today_rx)}</span><span class="sep">/</span><span class="tx-c">${fmtBytes(p.today_tx)}</span></span></td>
          <td class="num" data-label="本周期"><span class="pair"><span class="rx-c">${fmtBytes(p.cycle_rx)}</span><span class="sep">/</span><span class="tx-c">${fmtBytes(p.cycle_tx)}</span></span></td>
          <td class="num text-right" data-label="本周期计费" title="${esc(histTip)}"><span class="cell-strong">${fmtBytes(cycleBilled)}</span></td>
        </tr>`;
    };

    const summaryRowsHtml = ps ? (() => {
      const showRelayNicEst = isRelay && h.quota_mode === "total" && (ps.proxy_cycle_nic_billed > ps.proxy_cycle_billed);
      const relayTip = "中转机双向转发：每 1 GB 代理流量会经 eth0 出入各一次，实际占网卡约 2×";
      const unpWarnTip = `本周期未代理流量占比约 ${ps.unproxied_cycle_ratio}%（包含本机其他未监控服务、系统更新或少量包头/重传）`;
      let html = `
        <tr class="port-summary-row">
          <td data-label=""><span class="port-label"><strong>代理流量合计</strong>${showRelayNicEst ? `<span class="badge badge-amber" title="${esc(relayTip)}">双程占网卡 ×2</span>` : ""}</span></td>
          <td class="num" data-label="今日"><span class="pair"><span class="rx-c">${fmtBytes(ps.proxy_today_rx)}</span><span class="sep">/</span><span class="tx-c">${fmtBytes(ps.proxy_today_tx)}</span></span></td>
          <td class="num" data-label="本周期"><span class="pair"><span class="rx-c">${fmtBytes(ps.proxy_cycle_rx)}</span><span class="sep">/</span><span class="tx-c">${fmtBytes(ps.proxy_cycle_tx)}</span></span></td>
          <td class="num text-right" data-label="本周期计费" title="${showRelayNicEst ? esc(relayTip) : `代理端口按 ${qModeLabel} 计费`}">
            <span class="cell-strong">${fmtBytes(ps.proxy_cycle_billed)}</span>
            ${showRelayNicEst ? `<span class="nic-est-sub">占网卡 ≈ ${fmtBytes(ps.proxy_cycle_nic_billed)}</span>` : ""}
          </td>
        </tr>`;
      if (ps.has_service_ports) {
        html += `
        <tr class="port-summary-row">
          <td data-label=""><span class="port-label"><strong>本机服务合计</strong><span class="badge">1×</span></span></td>
          <td class="num" data-label="今日"><span class="pair"><span class="rx-c">${fmtBytes(ps.service_today_rx)}</span><span class="sep">/</span><span class="tx-c">${fmtBytes(ps.service_today_tx)}</span></span></td>
          <td class="num" data-label="本周期"><span class="pair"><span class="rx-c">${fmtBytes(ps.service_cycle_rx)}</span><span class="sep">/</span><span class="tx-c">${fmtBytes(ps.service_cycle_tx)}</span></span></td>
          <td class="num text-right" data-label="本周期计费"><span class="cell-strong">${fmtBytes(ps.service_cycle_billed)}</span></td>
        </tr>`;
      }
      html += `
        <tr class="port-summary-row port-summary-unproxied ${ps.unproxied_alert ? "port-summary-warn" : ""}" title="${esc(unpWarnTip)}">
          <td data-label=""><span class="port-label"><strong>未代理流量</strong>${ps.unproxied_alert ? `<span class="badge badge-amber">占比 ${ps.unproxied_cycle_ratio}%</span>` : `<span class="badge">差额</span>`}</span></td>
          <td class="num" data-label="今日"><span class="pair"><span class="rx-c">${fmtBytes(ps.unproxied_today_rx)}</span><span class="sep">/</span><span class="tx-c">${fmtBytes(ps.unproxied_today_tx)}</span></span></td>
          <td class="num" data-label="本周期"><span class="pair"><span class="rx-c">${fmtBytes(ps.unproxied_cycle_rx)}</span><span class="sep">/</span><span class="tx-c">${fmtBytes(ps.unproxied_cycle_tx)}</span></span></td>
          <td class="num text-right" data-label="本周期计费"><span class="cell-strong">${fmtBytes(ps.unproxied_cycle_billed)}</span></td>
        </tr>`;
      return html;
    })() : "";

    const portsHtml = ports.length
      ? `<div class="ports ${collapsed ? "collapsed" : ""}">
           <button class="ports-toggle" data-ports-toggle="${esc(h.host_id)}">${icon("chevDown", "chev")}端口流量明细<span class="badge">${activePortCount}${ports.length > activePortCount ? ` + ${ports.length - activePortCount} 停用` : ""}</span></button>
           <div class="ports-body table-wrap">
             <table class="data-table compact responsive">
               <thead><tr><th>端口 / 标签</th><th>今日 入 / 出</th><th>本周期 入 / 出</th><th class="text-right">本周期计费</th></tr></thead>
               <tbody>
                 ${ports.map(renderPortRow).join("")}
                 ${summaryRowsHtml}
               </tbody>
             </table>
           </div>
         </div>`
      : `<div class="ports"><div class="ports-empty">${icon("info")}未配置端口监控，仅统计整机网卡流量</div></div>`;

    const id = esc(h.host_id);
    return `
      <article class="host-card ${h.online ? "" : "offline"}">
        <div class="host-top">
          <div class="host-id-block">
            <div class="host-avatar ${isRelay ? "relay" : "landing"}">${icon(isRelay ? "route" : "server")}<span class="status ${h.online ? "online" : "offline"}" title="${h.online ? "在线" : "离线"}"></span></div>
            <div style="min-width:0">
              <div class="host-title-row">
                <span class="host-title">${esc(h.display_name || h.host_id)}</span>
                ${roleBadge}
                <span class="badge mono">${id}</span>
              </div>
              <div class="host-meta">
                <span>${icon("globe")}<span class="mono">${esc(h.ip || "—")}</span></span>
                <span>${icon("network")}${esc(h.nic || "自动")}</span>
                <span title="${esc(fmtDateTime(h.last_seen))}" style="${h.online ? "" : "color:var(--red)"}">${icon("clock")}${fmtAgo(h.last_seen)}</span>
                ${h.agent_version ? `<span>${icon("terminal")}v${esc(h.agent_version)}</span>` : ""}
                ${agentOutdated ? `<button type="button" class="agent-upgrade-btn" data-host-act="install" data-id="${id}" title="点击复制最新一键安装/升级命令">可升级 v${esc(latestAgentVer)}</button>` : ""}
              </div>
            </div>
          </div>
          <div class="host-actions">
            <button class="btn-icon sm" data-host-act="install" data-id="${id}" title="一键安装命令">${icon("terminal")}</button>
            <button class="btn-icon sm" data-host-act="edit" data-id="${id}" title="编辑配置">${icon("edit")}</button>
            <button class="btn-icon sm" data-host-act="reset" data-id="${id}" title="清零计数">${icon("rotate")}</button>
            <button class="btn-icon sm danger" data-host-act="delete" data-id="${id}" title="删除服务器">${icon("trash")}</button>
          </div>
        </div>

        <div class="host-metrics">
          <div class="metric">
            <div class="metric-label"><span>CPU</span></div>
            <div class="metric-val">${cpu.toFixed(1)}<small>%</small></div>
            <div class="meter"><i class="${pctClass(cpu)}" style="width:${Math.min(100, cpu)}%"></i></div>
          </div>
          <div class="metric">
            <div class="metric-label"><span>内存</span></div>
            <div class="metric-val">${mem.toFixed(1)}<small>%</small></div>
            <div class="meter"><i class="${pctClass(mem)}" style="width:${Math.min(100, mem)}%"></i></div>
          </div>
          <div class="metric">
            <div class="metric-label"><span>今日网卡</span></div>
            <div class="dual num"><span class="rx-c">↓ ${fmtBytes(nic.today_rx)}</span><span class="tx-c">↑ ${fmtBytes(nic.today_tx)}</span></div>
          </div>
          <div class="metric">
            <div class="metric-label"><span>运行时长</span></div>
            <div class="metric-val">${fmtUptime(h.uptime_sec)}</div>
            <div class="metric-label" style="margin-top:3px"><span>Load ${esc(h.load_avg || "—")}</span></div>
          </div>
        </div>

        ${quotaHtml}
        ${portsHtml}
      </article>`;
  }

  function emptyState({ icon: ic, title, text, action = "" }) {
    return `<div class="empty"><div class="empty-ico">${icon(ic)}</div><h4>${esc(title)}</h4><p>${esc(text)}</p>${action}</div>`;
  }

  /* ---------- Chart ---------- */
  function niceScale(maxVal) {
    // pick a binary unit, then a "nice" step in that unit (4 intervals)
    let u = 0;
    let v = Math.max(1, maxVal);
    while (v >= 1024 && u < UNITS.length - 1) {
      v /= 1024;
      u++;
    }
    const raw = v / 4;
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const norm = raw / mag;
    const step = (norm <= 1 ? 1 : norm <= 2 ? 2 : norm <= 2.5 ? 2.5 : norm <= 5 ? 5 : 10) * mag;
    return { step, unit: u, max: step * 4 * Math.pow(1024, u) };
  }

  function topRoundedRect(x, y, w, h, r) {
    if (h <= 0) return "";
    r = Math.min(r, w / 2, h);
    return `M${x},${y + h}V${y + r}Q${x},${y} ${x + r},${y}H${x + w - r}Q${x + w},${y} ${x + w},${y + r}V${y + h}Z`;
  }

  let chartGeom = null;
  function renderTrafficChart() {
    const t = state.traffic;
    if (!t) return;
    const wrap = $("#traffic-chart");
    const series = state.chartHost === "__all__"
      ? t.daily_series
      : (t.daily_by_host[state.chartHost] || t.daily_series.map((d) => ({ day: d.day, rx: 0, tx: 0, billed: 0 })));

    const selHostObj = state.chartHost === "__all__" ? null : t.hosts.find((h) => h.host_id === state.chartHost);
    const hostName = selHostObj ? (selHostObj.display_name || selHostObj.host_id) : "全部服务器";
    const isBilledMode = state.chartMode === "billed";
    const modeDesc = isBilledMode
      ? (selHostObj
        ? (selHostObj.quota_mode === "tx" ? "仅出站 TX 计费" : selHostObj.quota_mode === "rx" ? "仅入站 RX 计费" : "双向 RX+TX 计费")
        : "按各机计费口径汇总")
      : "双向原始入站 / 出站";
    const rangeInfo = t.range || {};
    const rangeDesc = state.chartDays === "custom" && rangeInfo.start && rangeInfo.end
      ? `${rangeInfo.start} ~ ${rangeInfo.end}（${series.length} 天）`
      : state.chartDays === "all" && rangeInfo.start && rangeInfo.end
        ? `全部历史 · ${rangeInfo.start} ~ ${rangeInfo.end}（${series.length} 天）`
        : `近 ${series.length} 天`;
    $("#chart-subtitle").textContent = `${hostName} · ${rangeDesc} · ${modeDesc}`;

    const dayVal = (d) => (isBilledMode ? (d.billed ?? (d.rx + d.tx)) : (d.rx + d.tx));
    const sumRx = series.reduce((a, d) => a + d.rx, 0);
    const sumTx = series.reduce((a, d) => a + d.tx, 0);
    const sumBilled = series.reduce((a, d) => a + (d.billed ?? (d.rx + d.tx)), 0);
    const peak = series.reduce((best, d) => (dayVal(d) > best.v ? { v: dayVal(d), day: d.day } : best), { v: 0, day: "" });
    $("#chart-stats").innerHTML = isBilledMode
      ? `
        <div class="chart-stat"><span><i class="legend-dot" style="background:var(--tx)"></i>计费汇总</span><strong>${fmtBytes(sumBilled)}</strong></div>
        <div class="chart-stat"><span><i class="legend-dot" style="background:var(--rx)"></i>入站参考 RX</span><strong>${fmtBytes(sumRx)}</strong></div>
        <div class="chart-stat"><span>日均计费</span><strong>${fmtBytes(sumBilled / Math.max(1, series.length))}</strong></div>
        <div class="chart-stat"><span>峰值${peak.day ? ` · ${peak.day.slice(5)}` : ""}</span><strong>${fmtBytes(peak.v)}</strong></div>`
      : `
        <div class="chart-stat"><span><i class="legend-dot" style="background:var(--rx)"></i>入站 RX</span><strong>${fmtBytes(sumRx)}</strong></div>
        <div class="chart-stat"><span><i class="legend-dot" style="background:var(--tx)"></i>出站 TX</span><strong>${fmtBytes(sumTx)}</strong></div>
        <div class="chart-stat"><span>日均双向</span><strong>${fmtBytes((sumRx + sumTx) / Math.max(1, series.length))}</strong></div>
        <div class="chart-stat"><span>峰值${peak.day ? ` · ${peak.day.slice(5)}` : ""}</span><strong>${fmtBytes(peak.v)}</strong></div>`;

    const W = Math.max(280, wrap.clientWidth || 800);
    const H = Math.max(160, wrap.clientHeight || 240);
    const compact = W < 520;
    const padL = compact ? 44 : 58, padR = 4, padT = 10, padB = 24;
    const plotW = W - padL - padR;
    const plotH = H - padT - padB;
    const n = Math.max(1, series.length);
    const step = plotW / n;
    const barW = Math.max(1.8, Math.min(30, step * (n > 60 ? 0.78 : 0.58)));
    const maxTotal = Math.max(0, ...series.map(dayVal));
    const scale = niceScale(maxTotal || 1024);
    const maxVal = scale.max;
    const multiYear = series.length > 1 && series[0].day.slice(0, 4) !== series[series.length - 1].day.slice(0, 4);

    let grid = "";
    for (let i = 0; i <= 4; i++) {
      const y = padT + (plotH * i) / 4;
      const val = scale.step * (4 - i);
      const label = val === 0 ? "0" : `${+val.toFixed(2)} ${UNITS[scale.unit]}`;
      grid += `<line class="grid-line" x1="${padL}" y1="${y}" x2="${W - padR}" y2="${y}" ${i === 4 ? 'style="stroke-dasharray:none"' : ""}/>`;
      grid += `<text class="axis-label" x="${padL - 8}" y="${y + 4}" text-anchor="end">${label}</text>`;
    }

    const labelEvery = Math.max(1, Math.ceil(n / Math.max(1, Math.floor(plotW / (compact ? 44 : (multiYear ? 64 : 52))))));
    let cols = "";
    series.forEach((d, i) => {
      const cx = padL + i * step + step / 2;
      const x = cx - barW / 2;
      const base = padT + plotH;
      const r = Math.min(4, barW / 3);
      let barsHtml = "";
      if (isBilledMode && (!selHostObj || selHostObj.quota_mode !== "total")) {
        const bVal = d.billed ?? d.tx;
        const bH = (bVal / maxVal) * plotH;
        const bY = base - bH;
        const cls = selHostObj && selHostObj.quota_mode === "rx" ? "bar-rx" : "bar-tx";
        barsHtml = bH > 0.5 ? `<path class="${cls}" d="${topRoundedRect(x, bY, barW, bH, r)}"/>` : "";
      } else {
        const rxH = (d.rx / maxVal) * plotH;
        const txH = (d.tx / maxVal) * plotH;
        const rxY = base - rxH;
        const txY = rxY - txH;
        const rxPath = txH > 0.5 ? (rxH > 0 ? `<rect class="bar-rx" x="${x}" y="${rxY}" width="${barW}" height="${rxH}"/>` : "") : `<path class="bar-rx" d="${topRoundedRect(x, rxY, barW, rxH, r)}"/>`;
        const txPath = txH > 0.5 ? `<path class="bar-tx" d="${topRoundedRect(x, txY, barW, txH + 0.5, r)}"/>` : "";
        barsHtml = rxPath + txPath;
      }
      const showLabel = (n - 1 - i) % labelEvery === 0;
      const delayMs = n > 60 ? 0 : Math.min(i * 16, 260);
      const axisText = multiYear ? d.day.slice(2) : d.day.slice(5);
      cols += `
        <g class="col" data-i="${i}">
          <rect class="col-bg" x="${padL + i * step + (step > 4 ? 1 : 0)}" y="${padT}" width="${Math.max(1, step - (step > 4 ? 2 : 0))}" height="${plotH}" rx="${step > 8 ? 6 : 2}"/>
          <g class="bars" style="animation-delay:${delayMs}ms">${barsHtml}</g>
          ${showLabel ? `<text class="axis-label" x="${cx}" y="${H - 6}" text-anchor="middle">${axisText}</text>` : ""}
        </g>`;
    });

    wrap.innerHTML = `
      <svg viewBox="0 0 ${W} ${H}" width="${W}" height="${H}" role="img" aria-label="流量趋势柱状图">
        ${grid}
        ${cols}
        <rect class="col-hit" x="${padL}" y="${padT}" width="${plotW}" height="${plotH + padB}"/>
      </svg>
      ${maxTotal === 0 ? `<div class="chart-empty">暂无流量数据</div>` : ""}`;

    // stagger bar animation per column
    const stepDelay = n > 60 ? 0 : 14;
    $$(".bars", wrap).forEach((g, i) => $$("rect,path", g).forEach((el) => (el.style.animationDelay = `${Math.min(i * stepDelay, 260)}ms`)));
    chartGeom = { series, padL, step, n, W };
  }

  (function bindChartHover() {
    const wrap = $("#traffic-chart");
    const tip = $("#tooltip");
    let lastIdx = -1;
    const hide = () => {
      tip.classList.add("hidden");
      const svg = $("svg", wrap);
      if (svg) svg.classList.remove("hovering");
      $$("g.col.hover", wrap).forEach((g) => g.classList.remove("hover"));
      lastIdx = -1;
    };
    const move = (e) => {
      if (!chartGeom) return;
      const svg = $("svg", wrap);
      if (!svg) return;
      const rect = svg.getBoundingClientRect();
      const x = ((e.clientX - rect.left) / rect.width) * chartGeom.W;
      const i = Math.floor((x - chartGeom.padL) / chartGeom.step);
      if (i < 0 || i >= chartGeom.n) return hide();
      const d = chartGeom.series[i];
      if (i !== lastIdx) {
        $$("g.col.hover", wrap).forEach((g) => g.classList.remove("hover"));
        const g = $(`g.col[data-i="${i}"]`, wrap);
        if (g) g.classList.add("hover");
        svg.classList.add("hovering");
        tip.innerHTML = `
          <div class="tt-day">${esc(d.day)} <span class="faint">${weekday(d.day)}</span></div>
          <div class="tt-row"><span>计费流量</span><b>${fmtBytes(d.billed ?? (d.rx + d.tx))}</b></div>
          <div class="tt-sep"></div>
          <div class="tt-row"><span><i class="legend-dot" style="background:var(--rx)"></i>入站 RX</span><b>${fmtBytes(d.rx)}</b></div>
          <div class="tt-row"><span><i class="legend-dot" style="background:var(--tx)"></i>出站 TX</span><b>${fmtBytes(d.tx)}</b></div>
          <div class="tt-row"><span class="faint">双向合计</span><b class="faint">${fmtBytes(d.rx + d.tx)}</b></div>`;
        tip.classList.remove("hidden");
        lastIdx = i;
      }
      const tw = tip.offsetWidth, th = tip.offsetHeight;
      let left = e.clientX + 14;
      let top = e.clientY - th - 12;
      if (left + tw > window.innerWidth - 8) left = e.clientX - tw - 14;
      if (top < 8) top = e.clientY + 16;
      tip.style.left = `${Math.max(8, left)}px`;
      tip.style.top = `${top}px`;
    };
    wrap.addEventListener("pointermove", move);
    wrap.addEventListener("pointerdown", move);
    wrap.addEventListener("pointerleave", hide);
    window.addEventListener("scroll", hide, { passive: true });

    let lastW = 0;
    const ro = new ResizeObserver(() => {
      const w = wrap.clientWidth;
      if (w && Math.abs(w - lastW) > 2 && state.traffic) {
        lastW = w;
        requestAnimationFrame(renderTrafficChart);
      }
    });
    ro.observe(wrap);
  })();

  $("#chart-mode").addEventListener("click", (e) => {
    const b = e.target.closest("[data-mode]");
    if (!b || b.classList.contains("active")) return;
    $$("#chart-mode button").forEach((x) => x.classList.toggle("active", x === b));
    state.chartMode = b.dataset.mode;
    renderTrafficChart();
  });
  $("#chart-days").addEventListener("click", (e) => {
    const b = e.target.closest("[data-days]");
    if (!b || b.classList.contains("active")) return;
    $$("#chart-days button").forEach((x) => x.classList.toggle("active", x === b));
    state.chartDays = b.dataset.days === "all" ? "all" : Number(b.dataset.days);
    state.chartStart = "";
    state.chartEnd = "";
    loadTraffic();
  });
  const onDateRangeChange = () => {
    const s = ($("#chart-start")?.value || "").trim();
    const e = ($("#chart-end")?.value || "").trim();
    if (!s && !e) return;
    $$("#chart-days button").forEach((x) => x.classList.remove("active"));
    state.chartDays = "custom";
    state.chartStart = s;
    state.chartEnd = e;
    loadTraffic();
  };
  $("#chart-start")?.addEventListener("change", onDateRangeChange);
  $("#chart-end")?.addEventListener("change", onDateRangeChange);
  $("#chart-host-select").addEventListener("change", (e) => {
    state.chartHost = e.target.value;
    renderTrafficChart();
  });
  $("#host-filter").addEventListener("click", (e) => {
    const b = e.target.closest("[data-filter]");
    if (!b) return;
    $$("#host-filter button").forEach((x) => x.classList.toggle("active", x === b));
    state.hostFilter = b.dataset.filter;
    if (state.traffic) renderHosts();
  });

  /* ---------------------------------------------------------
     Host modals & actions
     --------------------------------------------------------- */
  function openHostModal(host = null) {
    const isEdit = !!host;
    const ports = host && host.ports && host.ports.length ? host.ports : [];
    const renderPortRow = (p = { proto: "tcp", port: "", label: "", kind: "proxy", source: "manual" }) => `
      <div class="port-edit-row" data-source="${esc(p.source || "manual")}">
        <select class="input input-sm p-proto" aria-label="协议">
          <option value="tcp" ${p.proto === "tcp" ? "selected" : ""}>TCP</option>
          <option value="udp" ${p.proto === "udp" ? "selected" : ""}>UDP</option>
          <option value="both" ${p.proto === "both" ? "selected" : ""}>TCP+UDP</option>
        </select>
        <input class="input input-sm mono p-port" type="number" min="1" max="65535" placeholder="端口" value="${esc(p.port)}" />
        <select class="input input-sm p-kind" aria-label="流量类型" title="代理/中转端口按代理流量统计，本机服务端口按 1× 单独统计">
          <option value="proxy" ${(p.kind || "proxy") === "proxy" ? "selected" : ""}>代理/中转</option>
          <option value="service" ${p.kind === "service" ? "selected" : ""}>本机服务</option>
        </select>
        <input class="input input-sm p-label" placeholder="标签，如 US-GC-01" value="${esc(p.label)}" />
        <button type="button" class="btn-icon sm danger p-del" title="移除">${icon("x")}</button>
      </div>`;

    openModal({
      title: isEdit ? "编辑服务器" : "添加监控服务器",
      subtitle: isEdit ? `${host.display_name} · ${host.host_id}` : "保存后可生成一键安装命令",
      wide: true,
      bodyHtml: `
        <div class="form-stack">
          <div class="form-grid">
            <label class="field">
              <span class="field-label">主机标识 <em>host_id</em></span>
              <input id="h-id" class="input mono" value="${esc(host ? host.host_id : "")}" ${isEdit ? "readonly" : ""} placeholder="英文 / 数字，如 googleus" />
            </label>
            <label class="field">
              <span class="field-label">显示名称</span>
              <input id="h-name" class="input" value="${esc(host ? host.display_name : "")}" placeholder="如 GCP 美国" />
            </label>
            <label class="field">
              <span class="field-label">服务器角色</span>
              <select id="h-role" class="input">
                <option value="landing" ${!host || host.role === "landing" ? "selected" : ""}>落地机 (landing)</option>
                <option value="relay" ${host && host.role === "relay" ? "selected" : ""}>中转机 (relay)</option>
              </select>
            </label>
            <label class="field">
              <span class="field-label">IP 地址 <em>可选</em></span>
              <input id="h-ip" class="input mono" value="${esc(host ? host.ip : "")}" placeholder="留空由 Agent 自动上报" />
            </label>
            <label class="field">
              <span class="field-label">月流量额度（GB，0 = 不限）</span>
              <input id="h-quota" type="number" step="0.1" min="0" class="input mono" value="${host ? host.monthly_quota_gb : 0}" />
            </label>
            <label class="field">
              <span class="field-label">额度计费模式</span>
              <select id="h-qmode" class="input">
                <option value="tx" ${!host || host.quota_mode === "tx" ? "selected" : ""}>仅出站 TX（GCP / Azure）</option>
                <option value="total" ${host && host.quota_mode === "total" ? "selected" : ""}>双向合计 RX+TX（国内中转）</option>
                <option value="rx" ${host && host.quota_mode === "rx" ? "selected" : ""}>仅入站 RX</option>
              </select>
            </label>
            <label class="field">
              <span class="field-label">账单重置日（1–28）</span>
              <input id="h-rday" type="number" min="1" max="28" class="input mono" value="${host ? host.reset_day : 1}" />
            </label>
            <label class="field">
              <span class="field-label">主网卡 <em>留空自动识别</em></span>
              <input id="h-nic" class="input mono" value="${esc(host ? host.nic : "")}" placeholder="eth0 / ens4" />
            </label>
          </div>
          <div class="field">
            <div class="port-rows-head">
              <span class="field-label">端口流量监控 <em>30 秒内自动同步至 Agent</em></span>
              <button type="button" class="btn btn-soft btn-xs" id="btn-add-port-row">${icon("plus")}添加端口</button>
            </div>
            <div id="h-ports-box" class="port-rows">${ports.map(renderPortRow).join("")}</div>
            <div class="port-rows-empty ${ports.length ? "hidden" : ""}" id="h-ports-empty">暂无端口，仅统计整机网卡流量</div>
          </div>
        </div>`,
      footerHtml: modalFooter(isEdit ? "保存修改" : "添加服务器"),
      onMount(body, footer) {
        const box = $("#h-ports-box", body);
        const syncEmpty = () => $("#h-ports-empty", body).classList.toggle("hidden", !!box.children.length);
        box.addEventListener("click", (e) => {
          const del = e.target.closest(".p-del");
          if (del) {
            del.closest(".port-edit-row").remove();
            syncEmpty();
          }
        });
        $("#btn-add-port-row", body).onclick = () => {
          box.insertAdjacentHTML("beforeend", renderPortRow());
          syncEmpty();
          const last = box.lastElementChild;
          if (last) $(".p-port", last).focus();
        };
        $("#m-cancel", footer).onclick = closeModal;
        $("#m-save", footer).onclick = (e) => withBusy(e.currentTarget, async () => {
          const hostId = $("#h-id", body).value.trim();
          if (!hostId) {
            toast("请填写主机标识 host_id", "warn");
            $("#h-id", body).focus();
            return;
          }
          const portRows = $$(".port-edit-row", body)
            .map((r) => ({
              proto: $(".p-proto", r).value,
              port: Number($(".p-port", r).value),
              kind: $(".p-kind", r)?.value || "proxy",
              source: r.dataset.source || "manual",
              label: $(".p-label", r).value.trim(),
            }))
            .filter((p) => p.port > 0);
          try {
            await api("/api/traffic/hosts", {
              method: "POST",
              body: JSON.stringify({
                host_id: hostId,
                display_name: $("#h-name", body).value.trim(),
                role: $("#h-role", body).value,
                ip: $("#h-ip", body).value.trim(),
                nic: $("#h-nic", body).value.trim(),
                monthly_quota_gb: Number($("#h-quota", body).value || 0),
                quota_mode: $("#h-qmode", body).value,
                reset_day: Number($("#h-rday", body).value || 1),
                ports: portRows,
              }),
            });
            closeModal();
            toast(isEdit ? "服务器配置已保存" : "服务器已添加，可点击「安装命令」接入 Agent", "success");
            await loadTraffic();
            if (!isEdit) handleHostAction("install", hostId);
          } catch (err) {
            toast(err.message, "error");
          }
        });
      },
    });
  }

  async function handleDeletePortCounter(hostId, metricKey, portLabel, btn) {
    const ok = await confirmDialog({
      title: "清理已停用端口记录",
      message: `将永久删除「${portLabel || metricKey}」的历史端口流量记录，不影响整机网卡统计。`,
      okText: "确认清理",
      tone: "danger",
    });
    if (!ok) return;
    try {
      await withBusy(btn, () =>
        api(`/api/traffic/hosts/${encodeURIComponent(hostId)}/ports/${encodeURIComponent(metricKey)}`, {
          method: "DELETE",
        })
      );
      toast("已清理历史端口记录", "success");
      loadTraffic();
    } catch (e) {
      toast(e.message, "error");
    }
  }

  async function handleHostAction(act, hostId, btn) {
    const host = (state.traffic?.hosts || []).find((h) => h.host_id === hostId);
    const name = host ? host.display_name || hostId : hostId;

    if (act === "edit" && host) {
      openHostModal(host);
      return;
    }

    if (act === "install") {
      try {
        const res = await withBusy(btn, () => api(`/api/traffic/install-cmd?host_id=${encodeURIComponent(hostId)}`));
        if (!res) return;
        openModal({
          title: "一键部署流量 Agent",
          subtitle: `${name} · ${hostId}`,
          wide: true,
          bodyHtml: `
            <div class="cmd-steps">
              <div class="info-strip">${icon("info")}<span>在目标服务器 SSH 中以 root 执行以下命令，将自动安装为 systemd 服务。纯 Python 零依赖，使用 mangle 纯计数链，不影响现有防火墙规则。</span></div>
              <pre class="code-block wrap" id="install-cmd-text">${esc(res.command)}</pre>
            </div>`,
          footerHtml: `
            <button class="btn btn-ghost" id="m-close">关闭</button>
            <button class="btn btn-primary" id="m-copy">${icon("copy")}<span>复制安装命令</span></button>`,
          onMount(body, footer) {
            $("#m-close", footer).onclick = closeModal;
            $("#m-copy", footer).onclick = () => copyText(res.command, "一键安装命令已复制");
          },
        });
      } catch (e) {
        toast(e.message, "error");
      }
      return;
    }

    if (act === "reset") {
      const ok = await confirmDialog({
        title: "清零流量计数",
        message: `将清零「${name}」的累计流量计数，此操作不可撤销。`,
        okText: "确认清零",
        tone: "warn",
        checkbox: { label: "同时清空历史每日统计（图表数据）", checked: false },
      });
      if (!ok) return;
      try {
        await api(`/api/traffic/hosts/${encodeURIComponent(hostId)}/reset`, {
          method: "POST",
          body: JSON.stringify({ clear_daily: !!ok.checked }),
        });
        toast(ok.checked ? "计数与每日统计已清零" : "累计计数已清零", "success");
        await loadTraffic();
      } catch (e) {
        toast(e.message, "error");
      }
      return;
    }

    if (act === "delete") {
      const ok = await confirmDialog({
        title: "删除服务器",
        message: `确定删除「${name}」及其全部流量历史吗？已部署的 Agent 将无法继续上报。`,
        okText: "删除",
        tone: "danger",
      });
      if (!ok) return;
      try {
        await api(`/api/traffic/hosts/${encodeURIComponent(hostId)}`, { method: "DELETE" });
        toast("服务器已删除", "success");
        await loadTraffic();
      } catch (e) {
        toast(e.message, "error");
      }
    }
  }

  function openBatchInstallModal(createdHosts, subtitle = "以下监控服务器已自动创建，复制命令到对应机器执行即可上线") {
    if (!createdHosts || !createdHosts.length) return;
    openModal({
      title: `一键部署流量 Agent（新增 ${createdHosts.length} 台）`,
      subtitle,
      wide: true,
      bodyHtml: `
        <div class="form-stack">
          <div class="info-strip">${icon("info")}<span>纯 Python 零依赖、通过独立 mangle 计数链统计，不改动防火墙。执行后 30 秒内即在流量页显示在线。</span></div>
          ${createdHosts.map((h, i) => `
            <div class="sync-install-item">
              <div class="sync-install-head">
                <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
                  <strong>${esc(h.display_name)}</strong>
                  <span class="badge mono">${esc(h.host_id)}</span>
                  <span class="muted mono">${esc(h.ip)}</span>
                </div>
                <button type="button" class="btn btn-primary btn-xs" data-copy-idx="${i}">${icon("copy")}<span>复制命令</span></button>
              </div>
              <div class="sync-port-tags">
                ${(h.ports || []).map((p) => `<span class="badge badge-cyan">${esc((p.proto || "tcp").toUpperCase())}/${p.port} · ${esc(p.label)}</span>`).join("")}
              </div>
              <pre class="code-block wrap" style="margin:0">${esc(h.install_cmd)}</pre>
            </div>
          `).join("")}
        </div>`,
      footerHtml: `<button class="btn btn-primary" id="m-close">完成</button>`,
      onMount(body, footer) {
        $$("[data-copy-idx]", body).forEach((b) => {
          b.onclick = () => {
            const item = createdHosts[Number(b.dataset.copyIdx)];
            if (item) copyText(item.install_cmd, `已复制 ${item.display_name} 的安装命令`);
          };
        });
        $("#m-close", footer).onclick = closeModal;
      },
    });
  }

  async function openSyncHostsModal(triggerBtn) {
    try {
      const plan = await withBusy(triggerBtn, () => api("/api/traffic/sync-nodes/preview"));
      if (!plan) return;
      const toCreate = plan.to_create || [];
      const toUpdate = plan.to_update || [];

      if (!toCreate.length && !toUpdate.length) {
        openModal({
          title: "从订阅节点同步服务器",
          subtitle: "扫描结果",
          bodyHtml: `
            <div class="empty-state" style="padding:28px 12px">
              <div class="empty-ico" style="color:var(--green)">${icon("check")}</div>
              <h4>全部已同步</h4>
              <p>当前所有自建节点（共匹配 ${plan.up_to_date || 0} 台服务器）均已在流量监控中，无需新增或修改。</p>
            </div>`,
          footerHtml: `<button class="btn btn-primary" id="m-close">知道了</button>`,
          onMount(body, footer) {
            $("#m-close", footer).onclick = closeModal;
          },
        });
        return;
      }

      openModal({
        title: "从订阅节点同步服务器",
        subtitle: `发现 ${toCreate.length} 台新服务器、${toUpdate.length} 台待更新端口`,
        wide: true,
        bodyHtml: `
          <div class="form-stack">
            <div class="info-strip">${icon("info")}<span>已按落地真实 IP 自动归并同机多节点（域名已自动解析，中转机自身已跳过）。如包含套 CDN 或他人节点，取消勾选即可跳过。</span></div>
            ${toCreate.length ? `
              <div class="sync-section">
                <div class="sync-section-head">
                  <span>待新增落地服务器（${toCreate.length}）</span>
                  <span class="badge badge-green">新建后提供一键安装命令</span>
                </div>
                ${toCreate.map((c, idx) => `
                  <div class="sync-item" data-create-card="${idx}">
                    <div class="sync-item-head">
                      <label class="sync-check">
                        <input type="checkbox" class="sc-chk" checked />
                        <span>${esc(c.ip)}</span>
                        ${(c.original_servers || []).some((s) => s !== c.ip)
                          ? `<span class="badge mono">${esc(c.original_servers.join(", "))}</span>`
                          : ""}
                      </label>
                      <span class="badge badge-cyan">落地机 · 仅出站 TX</span>
                    </div>
                    <div class="sync-item-grid">
                      <label class="field">
                        <span class="field-label">显示名称</span>
                        <input class="input input-sm sc-name" value="${esc(c.display_name)}" />
                      </label>
                      <label class="field">
                        <span class="field-label">主机 ID</span>
                        <input class="input input-sm mono sc-id" value="${esc(c.host_id)}" />
                      </label>
                      <label class="field">
                        <span class="field-label">月额度 (GB)</span>
                        <input type="number" step="0.1" min="0" class="input input-sm mono sc-quota" value="${c.monthly_quota_gb || 0}" />
                      </label>
                    </div>
                    <div class="sync-port-tags">
                      <span class="muted">监控端口：</span>
                      ${(c.ports || []).map((p) => `<span class="badge badge-primary">${esc(p.proto.toUpperCase())}/${p.port} · ${esc(p.label)}</span>`).join("")}
                    </div>
                  </div>
                `).join("")}
              </div>
            ` : ""}
            ${toUpdate.length ? `
              <div class="sync-section">
                <div class="sync-section-head">
                  <span>已有服务器待更新端口（${toUpdate.length}）</span>
                  <span class="badge badge-cyan">在线 Agent 30s 内自动热更新</span>
                </div>
                ${toUpdate.map((u, idx) => `
                  <div class="sync-item" data-update-card="${idx}">
                    <div class="sync-item-head">
                      <label class="sync-check">
                        <input type="checkbox" class="su-chk" checked />
                        <span>${esc(u.display_name)}</span>
                        <span class="badge mono">${esc(u.host_id)}</span>
                        <span class="muted mono">${esc(u.ip)}</span>
                      </label>
                      <span class="badge ${u.online ? "badge-green" : ""}">${u.online ? "在线" : "离线"}</span>
                    </div>
                    <div class="sync-port-tags">
                      ${(u.added_ports || []).map((p) => `<span class="badge badge-green">+ ${esc(p.proto.toUpperCase())}/${p.port} · ${esc(p.label)}</span>`).join("")}
                      ${(u.renamed_ports || []).map((r) => `<span class="badge badge-amber">改名 ${esc(r.proto.toUpperCase())}/${r.port}: ${esc(r.old_label)} → ${esc(r.new_label)}</span>`).join("")}
                    </div>
                  </div>
                `).join("")}
              </div>
            ` : ""}
          </div>`,
        footerHtml: modalFooter("确认同步", { saveIcon: "zap" }),
        onMount(body, footer) {
          $$(".sc-chk, .su-chk", body).forEach((chk) => {
            chk.addEventListener("change", () => {
              chk.closest(".sync-item").classList.toggle("unchecked", !chk.checked);
            });
          });
          $("#m-cancel", footer).onclick = closeModal;
          $("#m-save", footer).onclick = (e) => withBusy(e.currentTarget, async () => {
            const createList = [];
            $$("[data-create-card]", body).forEach((card) => {
              if (!$(".sc-chk", card).checked) return;
              const orig = toCreate[Number(card.dataset.createCard)];
              createList.push({
                ...orig,
                display_name: $(".sc-name", card).value.trim() || orig.display_name,
                host_id: $(".sc-id", card).value.trim() || orig.host_id,
                monthly_quota_gb: Number($(".sc-quota", card).value || 0),
              });
            });
            const updateList = [];
            $$("[data-update-card]", body).forEach((card) => {
              if (!$(".su-chk", card).checked) return;
              updateList.push(toUpdate[Number(card.dataset.updateCard)]);
            });
            if (!createList.length && !updateList.length) {
              toast("请至少勾选一项要同步的内容", "warn");
              return;
            }
            try {
              const res = await api("/api/traffic/sync-nodes/apply", {
                method: "POST",
                body: JSON.stringify({ create: createList, update: updateList }),
              });
              closeModal();
              await loadTraffic();
              const msgParts = [];
              if (res.created?.length) msgParts.push(`新增 ${res.created.length} 台服务器`);
              if (res.updated?.length) msgParts.push(`更新 ${res.updated.length} 台服务器端口`);
              toast(`同步完成：${msgParts.join("，")}`, "success");
              if (res.created?.length) {
                openBatchInstallModal(res.created);
              }
            } catch (err) {
              toast(err.message, "error");
            }
          });
        },
      });
    } catch (e) {
      toast(e.message, "error");
    }
  }

  $("#btn-sync-hosts").addEventListener("click", (e) => openSyncHostsModal(e.currentTarget));
  $("#btn-add-host").addEventListener("click", () => openHostModal(null));

  /* ---------------------------------------------------------
     Render: Nodes
     --------------------------------------------------------- */
  const PROTO_SHORT = { vless: "VL", hysteria2: "HY2", hy2: "HY2", trojan: "TJ", vmess: "VM", ss: "SS", shadowsocks: "SS", tuic: "TU" };

  function nodeMatches(n) {
    const f = state.nodeFilter;
    if (f === "enabled" && !n.enabled) return false;
    if (f === "disabled" && n.enabled) return false;
    if (f === "relay" && !(n.relay && n.relay.enabled)) return false;
    const q = state.nodeQuery.trim().toLowerCase();
    if (!q) return true;
    const p = n.parsed || {};
    return [n.name, p.server, p.sni, p.type, p.port, n.path, n.relay && n.relay.name, n.relay && n.relay.listen_port]
      .some((v) => String(v ?? "").toLowerCase().includes(q));
  }

  function isNodeFiltered() {
    return state.nodeFilter !== "all" || !!state.nodeQuery.trim();
  }

  function renderNodes() {
    const list = $("#nodes-list");
    const total = state.nodes.length;
    const enabled = state.nodes.filter((n) => n.enabled).length;
    const relays = state.nodes.filter((n) => n.enabled && n.relay && n.relay.enabled).length;
    $("#nav-count-nodes").textContent = total ? String(total) : "";
    $("#sub-node-count").textContent = total ? `${enabled + relays} 个生效节点（直连 ${enabled} · 中转 ${relays}）` : "";

    const hint = $("#nodes-hint");
    if (!total) {
      hint.classList.add("hidden");
      list.innerHTML = emptyState({
        icon: "layers",
        title: "还没有节点",
        text: "粘贴 vless / hysteria2 / trojan / vmess / ss 分享链接，或指定服务器本地 Xray 配置文件。",
        action: `<div style="display:flex;gap:8px;flex-wrap:wrap;justify-content:center"><button class="btn btn-soft btn-sm" data-empty-batch>${icon("clipboard")}批量导入</button><button class="btn btn-primary btn-sm" data-empty-add>${icon("plus")}添加节点</button></div>`,
      });
      $("[data-empty-add]", list).onclick = openNodeAddModal;
      $("[data-empty-batch]", list).onclick = openBatchImportModal;
      return;
    }

    const filtered = isNodeFiltered();
    const shown = state.nodes.filter(nodeMatches);
    if (filtered) {
      hint.classList.remove("hidden");
      hint.innerHTML = `${icon("info")}显示 ${shown.length} / ${total} 个节点 · 筛选状态下已禁用排序`;
    } else {
      hint.classList.add("hidden");
    }

    if (!shown.length) {
      list.innerHTML = emptyState({ icon: "search", title: "没有匹配的节点", text: "尝试更换关键词或筛选条件。" });
      return;
    }

    list.innerHTML = shown.map((n) => nodeCardHtml(n, state.nodes.indexOf(n), filtered)).join("");
    $$("[data-node-act]", list).forEach((btn) => {
      const evt = btn.tagName === "INPUT" ? "change" : "click";
      btn.addEventListener(evt, (e) => handleNodeAction(btn.dataset.nodeAct, btn.dataset.id, e.currentTarget));
    });
  }

  function nodeCardHtml(n, idx, filtered) {
    const p = n.parsed;
    const id = esc(n.id);
    const badges = [];
    if (p) {
      badges.push(`<span class="badge badge-primary">${esc(String(p.type || "").toUpperCase())}</span>`);
      if (p.has_reality) badges.push(`<span class="badge badge-cyan">REALITY</span>`);
      if (p.has_encryption) badges.push(`<span class="badge badge-amber">VLESS-ENC</span>`);
      if (p.has_fingerprint) badges.push(`<span class="badge badge-violet">PinSHA256</span>`);
    } else {
      badges.push(`<span class="badge badge-red">解析失败</span>`);
    }
    badges.push(n.source_type === "xray_file"
      ? `<span class="badge badge-outline">${icon("folder")}Xray 文件</span>`
      : `<span class="badge badge-outline">${icon("link")}URI</span>`);
    if (!n.enabled) badges.push(`<span class="badge badge-red">已禁用</span>`);

    const type = p ? String(p.type || "").toLowerCase() : "bad";
    const short = p ? (PROTO_SHORT[type] || type.slice(0, 3).toUpperCase()) : "!";

    const rel = n.relay || {};
    const relActive = !!rel.enabled;
    const relHtml = relActive
      ? `<div class="node-relay active">
           <span class="relay-ico">${icon("route")}</span>
           <div class="relay-text">
             <span class="relay-title">YD 中转 · ${esc(protoText(rel.protocol))}</span>
             <span class="relay-sub mono" title="${esc(rel.name)} → ${esc(state.relayHost)}:${esc(rel.listen_port)}">${esc(rel.name)} → ${esc(state.relayHost)}:${esc(rel.listen_port)}</span>
           </div>
           <div class="relay-actions">
             <button class="btn-icon sm" data-node-act="relay-cfg" data-id="${id}" title="配置中转">${icon("sliders")}</button>
             <button class="btn-icon sm danger" data-node-act="relay-off" data-id="${id}" title="关闭中转">${icon("power")}</button>
           </div>
         </div>`
      : `<div class="node-relay">
           <span class="relay-ico">${icon("route")}</span>
           <div class="relay-text">
             <span class="relay-title muted">未开启中转</span>
             <span class="relay-sub">一键分配端口 · 生成 ${esc(rel.name || "YD-" + n.name)}</span>
           </div>
           <button class="btn btn-green btn-xs" data-node-act="relay-cfg" data-id="${id}" ${p ? "" : "disabled"}>${icon("zap")}开启</button>
         </div>`;

    const endpoint = p
      ? `${esc(p.server)}:${esc(p.port)}${p.sni ? `<span class="sni"> · SNI ${esc(p.sni)}</span>` : ""}`
      : esc(n.path || "无效配置");

    const last = state.nodes.length - 1;
    const orderDisabled = filtered;
    return `
      <article class="node-card ${n.enabled ? "" : "disabled"}" data-id="${id}">
        <div class="node-order">
          <button class="btn-icon" data-node-act="up" data-id="${id}" title="上移" ${idx === 0 || orderDisabled ? "disabled" : ""}>${icon("chevUp")}</button>
          <span class="node-grip ${orderDisabled ? "disabled" : ""}" title="${orderDisabled ? "筛选状态下不可排序" : "拖拽排序"}">${icon("grip")}</span>
          <button class="btn-icon" data-node-act="down" data-id="${id}" title="下移" ${idx === last || orderDisabled ? "disabled" : ""}>${icon("chevDown")}</button>
        </div>
        <div class="node-main">
          <div class="proto-avatar p-${esc(type)}">${esc(short)}</div>
          <div class="node-info">
            <div class="node-title-row"><span class="node-name">${esc(n.name)}</span>${badges.join("")}</div>
            <div class="node-endpoint mono">${endpoint}</div>
          </div>
        </div>
        ${relHtml}
        <div class="node-actions">
          <span class="node-mobile-order">
            <button class="btn-icon sm" data-node-act="up" data-id="${id}" title="上移" ${idx === 0 || orderDisabled ? "disabled" : ""}>${icon("chevUp")}</button>
            <button class="btn-icon sm" data-node-act="down" data-id="${id}" title="下移" ${idx === last || orderDisabled ? "disabled" : ""}>${icon("chevDown")}</button>
          </span>
          <label class="switch sm" title="${n.enabled ? "已启用，点击禁用" : "已禁用，点击启用"}">
            <input type="checkbox" data-node-act="toggle" data-id="${id}" ${n.enabled ? "checked" : ""} aria-label="启用节点" />
            <span class="switch-track"></span>
          </label>
          <button class="btn-icon sm" data-node-act="edit" data-id="${id}" title="编辑">${icon("edit")}</button>
          <button class="btn-icon sm danger" data-node-act="delete" data-id="${id}" title="删除">${icon("trash")}</button>
        </div>
      </article>`;
  }

  async function reorderNodes(ids, msg = "顺序已更新") {
    try {
      const res = await api("/api/nodes/reorder", { method: "POST", body: JSON.stringify({ ids }) });
      state.nodes = res.nodes;
      renderNodes();
      toast(msg, "success");
    } catch (e) {
      toast(e.message, "error");
      renderNodes();
    }
  }

  async function handleNodeAction(act, id, el) {
    const idx = state.nodes.findIndex((n) => n.id === id);
    const node = state.nodes[idx];
    if (!node) return;

    if (act === "up" || act === "down") {
      const targetIdx = act === "up" ? idx - 1 : idx + 1;
      if (targetIdx < 0 || targetIdx >= state.nodes.length) return;
      const ids = state.nodes.map((n) => n.id);
      [ids[idx], ids[targetIdx]] = [ids[targetIdx], ids[idx]];
      await reorderNodes(ids);
      return;
    }

    if (act === "toggle") {
      const wanted = el && el.type === "checkbox" ? el.checked : !node.enabled;
      if (el) el.disabled = true;
      try {
        const res = await api(`/api/nodes/${encodeURIComponent(id)}`, {
          method: "PUT",
          body: JSON.stringify({ enabled: wanted }),
        });
        state.nodes = res.nodes;
        renderNodes();
        toast(wanted ? `已启用「${node.name}」` : `已禁用「${node.name}」`, "success");
      } catch (e) {
        if (el) {
          el.checked = !wanted;
          el.disabled = false;
        }
        toast(e.message, "error");
      }
      return;
    }

    if (act === "edit") {
      openNodeEditModal(node);
      return;
    }

    if (act === "delete") {
      const ok = await confirmDialog({
        title: "删除节点",
        message: `确定删除「${node.name}」吗？${node.relay?.enabled ? "对应的 Realm 转发规则也会一并移除。" : ""}`,
        okText: "删除",
        tone: "danger",
      });
      if (!ok) return;
      try {
        const res = await api(`/api/nodes/${encodeURIComponent(id)}`, { method: "DELETE" });
        state.nodes = res.nodes;
        renderNodes();
        toast("节点已删除", "success");
      } catch (e) {
        toast(e.message, "error");
      }
      return;
    }

    if (act === "relay-cfg") {
      openRelayModal(node);
      return;
    }

    if (act === "relay-off") {
      const ok = await confirmDialog({
        title: "关闭 YD 中转",
        message: `关闭「${node.name}」的中转，并从 Realm 移除监听端口 ${node.relay.listen_port}？`,
        okText: "关闭中转",
        tone: "warn",
      });
      if (!ok) return;
      try {
        const res = await api(`/api/nodes/${encodeURIComponent(id)}/relay`, {
          method: "POST",
          body: JSON.stringify({ enabled: false }),
        });
        state.nodes = res.nodes;
        renderNodes();
        toast(`中转已关闭（Realm: ${res.realm?.message ?? "OK"}）`, "success");
        loadRealm({ silent: true });
      } catch (e) {
        toast(e.message, "error");
      }
    }
  }

  /* Drag & drop reorder (desktop) */
  (function bindNodeDnD() {
    const list = $("#nodes-list");
    let dragId = null;
    let dropTarget = null;
    let dropBefore = false;
    const clearMarks = () => $$(".drop-before, .drop-after", list).forEach((c) => c.classList.remove("drop-before", "drop-after"));

    list.addEventListener("pointerdown", (e) => {
      const grip = e.target.closest(".node-grip");
      if (!grip || grip.classList.contains("disabled")) return;
      const card = grip.closest(".node-card");
      if (card) card.setAttribute("draggable", "true");
    });
    list.addEventListener("pointerup", () => $$('.node-card[draggable="true"]', list).forEach((c) => c.removeAttribute("draggable")));
    list.addEventListener("dragstart", (e) => {
      const card = e.target.closest && e.target.closest(".node-card");
      if (!card || card.getAttribute("draggable") !== "true") return;
      dragId = card.dataset.id;
      e.dataTransfer.effectAllowed = "move";
      try { e.dataTransfer.setData("text/plain", dragId); } catch {}
      requestAnimationFrame(() => card.classList.add("dragging"));
    });
    list.addEventListener("dragover", (e) => {
      if (!dragId) return;
      e.preventDefault();
      const card = e.target.closest(".node-card");
      clearMarks();
      if (!card || card.dataset.id === dragId) {
        dropTarget = null;
        return;
      }
      const r = card.getBoundingClientRect();
      dropBefore = e.clientY < r.top + r.height / 2;
      dropTarget = card.dataset.id;
      card.classList.add(dropBefore ? "drop-before" : "drop-after");
    });
    list.addEventListener("drop", (e) => {
      if (!dragId) return;
      e.preventDefault();
      const from = dragId;
      const target = dropTarget;
      const before = dropBefore;
      dragId = null;
      clearMarks();
      if (!target) return;
      const ids = state.nodes.map((n) => n.id).filter((x) => x !== from);
      let at = ids.indexOf(target);
      if (!before) at += 1;
      ids.splice(at, 0, from);
      if (ids.join("|") === state.nodes.map((n) => n.id).join("|")) return;
      reorderNodes(ids);
    });
    list.addEventListener("dragend", () => {
      dragId = null;
      clearMarks();
      $$(".node-card", list).forEach((c) => {
        c.classList.remove("dragging");
        c.removeAttribute("draggable");
      });
    });
  })();

  $("#node-search").addEventListener("input", debounce((e) => {
    state.nodeQuery = e.target.value;
    renderNodes();
  }, 120));
  $("#node-filter").addEventListener("click", (e) => {
    const b = e.target.closest("[data-filter]");
    if (!b) return;
    $$("#node-filter button").forEach((x) => x.classList.toggle("active", x === b));
    state.nodeFilter = b.dataset.filter;
    renderNodes();
  });

  /* ---------------------------------------------------------
     Node modals
     --------------------------------------------------------- */
  const URI_SCHEMES = ["vless", "hysteria2", "hy2", "trojan", "vmess", "ss"];
  function inspectUri(uri) {
    const s = String(uri || "").trim();
    const m = s.match(/^([a-z0-9]+):\/\//i);
    if (!m) return null;
    const scheme = m[1].toLowerCase();
    let name = "";
    const hash = s.indexOf("#");
    if (hash >= 0) {
      try { name = decodeURIComponent(s.slice(hash + 1)); } catch { name = s.slice(hash + 1); }
    }
    const qs = s.split("#")[0];
    if (!name) {
      const qIdx = qs.indexOf("?");
      if (qIdx >= 0) {
        try {
          name = new URLSearchParams(qs.slice(qIdx + 1)).get("remarks") || "";
        } catch {
          name = "";
        }
      }
    }
    return {
      scheme,
      known: URI_SCHEMES.includes(scheme),
      name,
      reality: /[?&](?:security=reality(?:&|$)|pbk=[^&]+)/i.test(qs),
      enc: /[?&]encryption=(?!(?:none|auto)(?:&|$))[^&]+/i.test(qs),
      pin: /[?&]pinsha256=/i.test(qs),
    };
  }
  function uriPreviewHtml(uri) {
    const info = inspectUri(uri);
    if (!String(uri || "").trim()) return `<span class="faint">粘贴链接后将自动识别协议</span>`;
    if (!info) return `<span class="badge badge-red">无法识别的链接格式</span>`;
    const b = [`<span class="badge ${info.known ? "badge-primary" : "badge-red"}">${esc(info.scheme.toUpperCase())}</span>`];
    if (info.reality) b.push(`<span class="badge badge-cyan">REALITY</span>`);
    if (info.enc) b.push(`<span class="badge badge-amber">VLESS-ENC</span>`);
    if (info.pin) b.push(`<span class="badge badge-violet">PinSHA256</span>`);
    if (info.name) b.push(`<span>名称：<b style="color:var(--text)">${esc(info.name)}</b></span>`);
    if (!info.known) b.push(`<span>不支持的协议</span>`);
    return b.join("");
  }

  function openRelayModal(node) {
    const rel = node.relay || {};
    const defaultPort = rel.listen_port || state.nextRelayPort;
    const defaultProto = rel.protocol || (node.parsed?.type === "hysteria2" ? "udp" : "tcp");
    const defaultName = rel.name || `YD-${node.name}`;
    const editing = !!rel.enabled;

    openModal({
      title: editing ? "配置 YD 中转" : "开启 YD 中转",
      subtitle: node.name,
      bodyHtml: `
        <div class="form-stack">
          <div class="info-strip">${icon("route")}<span>落地目标 <b class="mono" style="color:var(--text)">${esc(node.parsed?.server)}:${esc(node.parsed?.port)}</b> · ${esc((node.parsed?.type || "").toUpperCase())}</span></div>
          <label class="field">
            <span class="field-label">中转节点名称（订阅中显示）</span>
            <input id="r-name" class="input" value="${esc(defaultName)}" />
          </label>
          <div class="form-grid">
            <label class="field">
              <span class="field-label">监听端口 <em>${esc(state.relayHost || "relay_host 未设置")}</em></span>
              <span class="input-group">
                <input id="r-port" type="number" class="input mono" min="1024" max="65535" value="${esc(defaultPort)}" />
                ${!editing ? "" : `<button type="button" class="btn btn-soft btn-sm" id="r-port-auto" title="使用推荐空闲端口 ${state.nextRelayPort}">推荐</button>`}
              </span>
            </label>
            <label class="field">
              <span class="field-label">转发协议</span>
              <select id="r-proto" class="input">
                <option value="tcp" ${defaultProto === "tcp" ? "selected" : ""}>仅 TCP（VLESS / Trojan）</option>
                <option value="udp" ${defaultProto === "udp" ? "selected" : ""}>仅 UDP（Hysteria2）</option>
                <option value="both" ${defaultProto === "both" ? "selected" : ""}>TCP + UDP</option>
              </select>
            </label>
          </div>
          <div class="info-strip warn">${icon("shield")}<span>保存后自动更新 Realm 配置并重载服务，同步监控端口到中转机 Agent。防火墙 / 安全组端口需手动放行。</span></div>
        </div>`,
      footerHtml: modalFooter("保存并重载 Realm"),
      onMount(body, footer) {
        const auto = $("#r-port-auto", body);
        if (auto) auto.onclick = () => ($("#r-port", body).value = state.nextRelayPort);
        $("#m-cancel", footer).onclick = closeModal;
        $("#m-save", footer).onclick = (e) => withBusy(e.currentTarget, async () => {
          const port = Number($("#r-port", body).value);
          const proto = $("#r-proto", body).value;
          const name = $("#r-name", body).value.trim();
          if (!port || port < 1 || port > 65535) {
            toast("请输入有效端口", "warn");
            return;
          }
          try {
            const res = await api(`/api/nodes/${encodeURIComponent(node.id)}/relay`, {
              method: "POST",
              body: JSON.stringify({ enabled: true, listen_port: port, protocol: proto, name }),
            });
            closeModal();
            await loadNodes();
            const ptxt = proto === "both" ? "TCP + UDP" : proto.toUpperCase();
            showFwBanner(`已开启 ${name}（端口 ${port}/${ptxt}），请在 1Panel 防火墙与云安全组放行 ${port}/${ptxt}。`);
            toast(`中转已生效（Realm: ${res.realm?.message ?? "OK"}）`, res.realm?.restarted ? "success" : "warn");
            loadRealm({ silent: true });
          } catch (err) {
            toast(err.message, "error");
          }
        });
      },
    });
  }

  function openNodeAddModal() {
    openModal({
      title: "添加代理节点",
      subtitle: "支持分享链接或服务器本地 Xray 配置",
      bodyHtml: `
        <div class="form-stack">
          <div class="tabs-inline" id="n-src-switch">
            <button type="button" class="tab-choice active" data-src="uri">${icon("link")}<span><b>分享链接</b><small>vless / hy2 / trojan / vmess / ss</small></span></button>
            <button type="button" class="tab-choice" data-src="xray_file">${icon("file")}<span><b>Xray 配置文件</b><small>读取服务器本地 JSON</small></span></button>
          </div>
          <input type="hidden" id="n-src-type" value="uri" />
          <label class="field">
            <span class="field-label">节点名称 <em>留空自动取链接 # 后缀或 remarks</em></span>
            <input id="n-name" class="input" placeholder="如 US-GC-03" />
          </label>
          <div class="field" id="row-uri">
            <label class="field-label" for="n-uri">代理分享链接</label>
            <textarea id="n-uri" class="input" placeholder="vless://…  或  hysteria2://…"></textarea>
            <div class="parse-preview" id="n-uri-preview">${uriPreviewHtml("")}</div>
          </div>
          <label class="field hidden" id="row-path">
            <span class="field-label">Xray 配置文件绝对路径</span>
            <input id="n-path" class="input mono" placeholder="/usr/local/etc/xray/config.json" />
          </label>
          <label class="switch-row" for="n-sync-hosts">
            <span class="switch-text">
              <strong>同步到流量监控服务器</strong>
              <span class="muted">按落地 IP 自动补齐已有机器端口，或新建监控服务器</span>
            </span>
            <span class="switch"><input type="checkbox" id="n-sync-hosts" checked /><span class="switch-track"></span></span>
          </label>
        </div>`,
      footerHtml: modalFooter("添加节点", { saveIcon: "plus" }),
      onMount(body, footer) {
        $("#n-src-switch", body).addEventListener("click", (e) => {
          const b = e.target.closest("[data-src]");
          if (!b) return;
          $$("[data-src]", body).forEach((x) => x.classList.toggle("active", x === b));
          const isUri = b.dataset.src === "uri";
          $("#n-src-type", body).value = b.dataset.src;
          $("#row-uri", body).classList.toggle("hidden", !isUri);
          $("#row-path", body).classList.toggle("hidden", isUri);
          (isUri ? $("#n-uri", body) : $("#n-path", body)).focus();
        });
        $("#n-uri", body).addEventListener("input", (e) => {
          $("#n-uri-preview", body).innerHTML = uriPreviewHtml(e.target.value);
        });
        $("#m-cancel", footer).onclick = closeModal;
        $("#m-save", footer).onclick = (e) => withBusy(e.currentTarget, async () => {
          const source_type = $("#n-src-type", body).value;
          const sync_hosts = $("#n-sync-hosts", body).checked;
          try {
            const res = await api("/api/nodes", {
              method: "POST",
              body: JSON.stringify({
                source_type,
                name: $("#n-name", body).value.trim(),
                uri: $("#n-uri", body).value.trim(),
                path: $("#n-path", body).value.trim(),
                sync_hosts,
              }),
            });
            closeModal();
            const created = res.host_sync?.created || [];
            const updated = res.host_sync?.updated || [];
            let tip = "节点添加成功";
            if (created.length) tip += `，已自动新建 ${created.length} 台监控服务器`;
            else if (updated.length) tip += `，已同步端口到 ${updated.map((u) => u.display_name).join("、")}`;
            toast(tip, "success");
            await loadNodes();
            if (sync_hosts) loadTraffic(true);
            if (created.length) openBatchInstallModal(created);
          } catch (err) {
            toast(err.message, "error");
          }
        });
      },
    });
  }

  function openBatchImportModal() {
    openModal({
      title: "批量导入代理链接",
      subtitle: "每行一条，节点名自动取链接末尾 #名称 或 remarks",
      wide: true,
      bodyHtml: `
        <div class="form-stack">
          <div class="info-strip">${icon("info")}<span>支持 vless://（含 REALITY 与 VLESS Encryption）、hysteria2:// · hy2://、trojan://、vmess://、ss://</span></div>
          <textarea id="batch-uris" class="input" style="min-height:220px" placeholder="vless://…#Node-1&#10;hysteria2://…#Node-2"></textarea>
          <div class="parse-preview" id="batch-stat"><span class="faint">等待粘贴…</span></div>
          <label class="switch-row" for="batch-sync-hosts">
            <span class="switch-text">
              <strong>同步到流量监控服务器</strong>
              <span class="muted">按落地 IP 自动合并同机多端口，新机器将弹出 Agent 一键安装命令</span>
            </span>
            <span class="switch"><input type="checkbox" id="batch-sync-hosts" checked /><span class="switch-track"></span></span>
          </label>
        </div>`,
      footerHtml: modalFooter("一键导入", { saveIcon: "zap" }),
      onMount(body, footer) {
        const ta = $("#batch-uris", body);
        const stat = () => {
          const lines = ta.value.split(/\r?\n/).map((l) => l.trim()).filter(Boolean);
          if (!lines.length) {
            $("#batch-stat", body).innerHTML = `<span class="faint">等待粘贴…</span>`;
            return;
          }
          const counts = {};
          let bad = 0;
          lines.forEach((l) => {
            const i = inspectUri(l);
            if (i && i.known) counts[i.scheme] = (counts[i.scheme] || 0) + 1;
            else bad++;
          });
          const ok = lines.length - bad;
          $("#batch-stat", body).innerHTML =
            `<span>识别 <b style="color:var(--text)">${ok}</b> 条</span>` +
            Object.entries(counts).map(([k, v]) => `<span class="badge badge-primary">${esc(k.toUpperCase())} × ${v}</span>`).join("") +
            (bad ? `<span class="badge badge-red">无法识别 ${bad}</span>` : "");
        };
        ta.addEventListener("input", stat);
        $("#m-cancel", footer).onclick = closeModal;
        $("#m-save", footer).onclick = (e) => withBusy(e.currentTarget, async () => {
          if (!ta.value.trim()) {
            toast("请先粘贴链接", "warn");
            ta.focus();
            return;
          }
          const sync_hosts = $("#batch-sync-hosts", body).checked;
          try {
            const res = await api("/api/nodes", {
              method: "POST",
              body: JSON.stringify({ uris: ta.value, sync_hosts }),
            });
            closeModal();
            const created = res.host_sync?.created || [];
            const updated = res.host_sync?.updated || [];
            let tip = `成功导入 ${res.added} 个节点`;
            if (created.length) tip += `，新增 ${created.length} 台监控服务器`;
            if (updated.length) tip += `，更新 ${updated.length} 台端口`;
            toast(tip, "success");
            await loadNodes();
            if (sync_hosts) loadTraffic(true);
            if (created.length) openBatchInstallModal(created);
          } catch (err) {
            toast(err.message, "error");
          }
        });
      },
    });
  }

  function openNodeEditModal(node) {
    const isUri = node.source_type === "uri";
    openModal({
      title: "编辑节点",
      subtitle: node.name,
      wide: isUri,
      bodyHtml: `
        <div class="form-stack">
          <label class="field">
            <span class="field-label">节点名称</span>
            <input id="e-name" class="input" value="${esc(node.name)}" />
          </label>
          ${isUri
            ? `<div class="field">
                 <label class="field-label" for="e-uri">代理分享链接</label>
                 <textarea id="e-uri" class="input" style="min-height:140px">${esc(node.uri)}</textarea>
                 <div class="parse-preview" id="e-uri-preview">${uriPreviewHtml(node.uri)}</div>
               </div>`
            : `<label class="field"><span class="field-label">Xray 配置文件路径</span><input id="e-path" class="input mono" value="${esc(node.path)}" /></label>`}
        </div>`,
      footerHtml: modalFooter("保存修改"),
      onMount(body, footer) {
        const uriEl = $("#e-uri", body);
        if (uriEl) uriEl.addEventListener("input", () => ($("#e-uri-preview", body).innerHTML = uriPreviewHtml(uriEl.value)));
        $("#m-cancel", footer).onclick = closeModal;
        $("#m-save", footer).onclick = (e) => withBusy(e.currentTarget, async () => {
          const payload = { name: $("#e-name", body).value.trim() };
          if (isUri) payload.uri = $("#e-uri", body).value.trim();
          else payload.path = $("#e-path", body).value.trim();
          try {
            await api(`/api/nodes/${encodeURIComponent(node.id)}`, {
              method: "PUT",
              body: JSON.stringify(payload),
            });
            closeModal();
            toast("节点已更新", "success");
            await loadNodes();
          } catch (err) {
            toast(err.message, "error");
          }
        });
      },
    });
  }

  $("#btn-add-node").addEventListener("click", openNodeAddModal);
  $("#btn-batch-import").addEventListener("click", openBatchImportModal);

  /* ---------------------------------------------------------
     Subscription: copy / QR / YAML
     --------------------------------------------------------- */
  document.addEventListener("click", (e) => {
    if (e.target.closest("[data-copy-sub]")) {
      if (state.settings?.sub_url) copyText(state.settings.sub_url, "Clash 订阅链接已复制");
      else toast("订阅链接尚未加载", "warn");
    }
    if (e.target.closest("[data-show-qr]")) openQrModal();
  });
  $("#btn-copy-sub-path").addEventListener("click", () => {
    if (state.settings?.sub_path_url) copyText(state.settings.sub_path_url, "路径式订阅链接已复制");
  });

  function openQrModal() {
    const s = state.settings;
    if (!s?.sub_url) {
      toast("订阅链接尚未加载", "warn");
      return;
    }
    let mode = "query";
    const urlOf = () => (mode === "query" ? s.sub_url : s.sub_path_url || s.sub_url);
    openModal({
      title: "订阅二维码",
      subtitle: "使用 Clash Meta / Mihomo 客户端扫码导入",
      bodyHtml: `
        <div class="qr-modal">
          <div class="segmented qr-switch" id="qr-mode">
            <button data-mode="query" class="active">Token 参数版</button>
            <button data-mode="path">路径版</button>
          </div>
          <div class="qr-box" id="qr-box"></div>
          <code id="qr-url"></code>
        </div>`,
      footerHtml: `
        <button class="btn btn-ghost" id="m-close">关闭</button>
        <button class="btn btn-primary" id="m-copy">${icon("copy")}<span>复制链接</span></button>`,
      onMount(body, footer) {
        const draw = () => {
          const u = urlOf();
          try {
            $("#qr-box", body).innerHTML = QR.svg(u, { margin: 1 });
          } catch {
            $("#qr-box", body).innerHTML = `<div class="chart-empty" style="color:#555">链接过长，无法生成二维码</div>`;
          }
          $("#qr-url", body).textContent = u;
        };
        draw();
        $("#qr-mode", body).addEventListener("click", (e) => {
          const b = e.target.closest("[data-mode]");
          if (!b) return;
          mode = b.dataset.mode;
          $$("#qr-mode button", body).forEach((x) => x.classList.toggle("active", x === b));
          draw();
        });
        $("#m-close", footer).onclick = closeModal;
        $("#m-copy", footer).onclick = () => copyText(urlOf(), "订阅链接已复制");
      },
    });
  }

  function highlightYaml(text) {
    return String(text || "").split("\n").map((line) => {
      const t = line.trim();
      if (t.startsWith("#")) return `<span class="y-com">${esc(line)}</span>`;
      const m = line.match(/^(\s*)(-\s+)?([^\s:'"#][^:#]*?|"[^"]*"|'[^']*'):(\s+|$)(.*)$/);
      if (m) {
        const [, ind, dash = "", key, sp, val] = m;
        const isSection = !ind && !dash;
        return `${ind}${dash ? `<span class="y-dash">${esc(dash)}</span>` : ""}<span class="${isSection ? "y-sec" : "y-key"}">${esc(key)}</span>:${sp}${yamlValue(val)}`;
      }
      const d = line.match(/^(\s*)(-\s+)(.*)$/);
      if (d) return `${d[1]}<span class="y-dash">${esc(d[2])}</span>${yamlValue(d[3])}`;
      return esc(line);
    }).join("\n");
  }
  function yamlValue(v) {
    if (!v) return "";
    if (/^-?\d+(\.\d+)?$/.test(v) || /^(true|false|null)$/.test(v)) return `<span class="y-num">${esc(v)}</span>`;
    if (/^["']/.test(v)) return `<span class="y-str">${esc(v)}</span>`;
    return esc(v);
  }

  $("#btn-preview-yaml").addEventListener("click", (e) => withBusy(e.currentTarget, async () => {
    try {
      const res = await api("/api/sub/preview");
      openModal({
        title: "Clash YAML 实时预览",
        subtitle: `共 ${res.node_count} 个生效节点 · ${String(res.yaml || "").split("\n").length} 行`,
        wide: true,
        bodyHtml: `<pre class="code-block" style="max-height:62vh">${highlightYaml(res.yaml)}</pre>`,
        footerHtml: `
          <button class="btn btn-ghost" id="m-close">关闭</button>
          <button class="btn btn-primary" id="m-copy">${icon("copy")}<span>复制全部 YAML</span></button>`,
        onMount(body, footer) {
          $("#m-close", footer).onclick = closeModal;
          $("#m-copy", footer).onclick = () => copyText(res.yaml, "YAML 已复制");
        },
      });
    } catch (err) {
      toast(err.message, "error");
    }
  }));

  /* ---------------------------------------------------------
     Render: Realm
     --------------------------------------------------------- */
  function renderRealm() {
    const r = state.realm;
    if (!r) return;
    const active = !!r.status?.active;
    const badge = $("#realm-state-badge");
    badge.innerHTML = active ? `<span class="pulse"></span>运行中` : `异常 · ${esc(r.status?.state || "unknown")}`;
    badge.className = `badge ${active ? "badge-green" : "badge-red"}`;
    $("#realm-orb").className = `realm-orb ${active ? "ok" : "bad"}`;
    const navDot = $("#nav-dot-realm");
    navDot.className = `nav-dot ${active ? "ok" : "bad"}`;
    navDot.title = active ? "Realm 运行中" : "Realm 异常";

    const eps = r.endpoints || [];
    const managed = eps.filter((e) => e.managed).length;
    $("#realm-meta").innerHTML = `
      <span>转发规则 <b>${eps.length}</b></span>
      <span>订阅托管 <b>${managed}</b></span>
      <span>自定义 <b>${eps.length - managed}</b></span>
      <span>中转主机 <b class="mono">${esc(r.relay_host || state.relayHost || "未设置")}</b></span>`;
    $("#realm-ep-caption").textContent = eps.length ? `共 ${eps.length} 条 · 来自 /etc/realm/config.toml` : "暂无规则";

    const tbody = $("#realm-endpoints-body");
    if (!eps.length) {
      tbody.innerHTML = `<tr class="empty-row"><td colspan="5">暂无转发规则，可在节点页一键开启中转或添加自定义转发</td></tr>`;
    } else {
      tbody.innerHTML = eps.map((ep) => `
        <tr>
          <td data-label="监听"><span class="ep-listen">${esc(ep.listen)}</span></td>
          <td data-label="协议"><span class="badge badge-cyan">${esc(protoText(ep.protocol))}</span></td>
          <td data-label="目标" class="mono">${esc(ep.remote)}</td>
          <td data-label="来源">${ep.managed ? `<span class="badge badge-green">${icon("layers")}订阅 · ${esc(ep.node_name)}</span>` : `<span class="badge badge-outline">自定义</span>`}</td>
          <td class="text-right" data-label="">
            ${ep.managed
              ? `<button class="btn btn-ghost btn-xs" data-goto-nodes>${icon("arrowRight")}节点页管理</button>`
              : `<button class="btn btn-danger-soft btn-xs" data-del-ep="${esc(ep.listen_port)}">${icon("trash")}删除</button>`}
          </td>
        </tr>`).join("");

      $$("[data-goto-nodes]", tbody).forEach((b) => (b.onclick = () => switchTab("nodes")));
      $$("[data-del-ep]", tbody).forEach((b) => {
        b.onclick = async () => {
          const port = b.dataset.delEp;
          const ok = await confirmDialog({
            title: "删除转发规则",
            message: `确定删除端口 ${port} 的自定义转发规则？Realm 将自动重载。`,
            okText: "删除",
            tone: "danger",
          });
          if (!ok) return;
          try {
            await api(`/api/realm/endpoints/${port}`, { method: "DELETE" });
            toast("已删除并重载 Realm", "success");
            await loadRealm();
          } catch (e) {
            toast(e.message, "error");
          }
        };
      });
    }

    const logs = $("#realm-logs");
    const text = r.status?.logs || "(暂无日志)";
    logs.innerHTML = text.split("\n").map((l) => {
      const cls = /\b(error|fail(ed)?|fatal|panic)\b/i.test(l) ? "l-err" : /\bwarn(ing)?\b/i.test(l) ? "l-warn" : /^--/.test(l) ? "l-dim" : "";
      return cls ? `<span class="${cls}">${esc(l)}</span>` : esc(l);
    }).join("\n");
    logs.classList.toggle("wrap", state.logsWrap);
    requestAnimationFrame(() => (logs.scrollTop = logs.scrollHeight));
  }

  $("#btn-logs-wrap").addEventListener("click", (e) => {
    state.logsWrap = !state.logsWrap;
    $("#realm-logs").classList.toggle("wrap", state.logsWrap);
    e.currentTarget.classList.toggle("on", state.logsWrap);
  });
  $("#btn-copy-logs").addEventListener("click", () => copyText(state.realm?.status?.logs || "", "日志已复制"));

  $("#btn-restart-realm").addEventListener("click", (e) => withBusy(e.currentTarget, async () => {
    try {
      const res = await api("/api/realm/restart", { method: "POST" });
      toast(`Realm 重载完成：${res.message}`, res.ok ? "success" : "warn");
      await loadRealm();
    } catch (err) {
      toast(err.message, "error");
    }
  }));

  $("#btn-view-toml").addEventListener("click", () => {
    if (!state.realm) return;
    openModal({
      title: "Realm 配置",
      subtitle: "/etc/realm/config.toml（只读）",
      wide: true,
      bodyHtml: `<pre class="code-block">${highlightToml(state.realm.toml)}</pre>`,
      footerHtml: `
        <button class="btn btn-ghost" id="m-copy">${icon("copy")}<span>复制</span></button>
        <button class="btn btn-primary" id="m-close">关闭</button>`,
      onMount(body, footer) {
        $("#m-close", footer).onclick = closeModal;
        $("#m-copy", footer).onclick = () => copyText(state.realm.toml, "TOML 已复制");
      },
    });
  });

  function highlightToml(text) {
    return String(text || "").split("\n").map((line) => {
      const t = line.trim();
      if (t.startsWith("#")) return `<span class="y-com">${esc(line)}</span>`;
      if (/^\[\[?.+\]\]?$/.test(t)) return `<span class="y-sec">${esc(line)}</span>`;
      const m = line.match(/^(\s*)([\w.-]+)(\s*=\s*)(.*)$/);
      if (m) return `${m[1]}<span class="y-key">${esc(m[2])}</span>${esc(m[3])}${yamlValue(m[4])}`;
      return esc(line);
    }).join("\n");
  }

  $("#btn-add-realm-ep").addEventListener("click", () => {
    openModal({
      title: "添加自定义转发",
      subtitle: "不关联订阅节点的独立 Realm 转发规则",
      bodyHtml: `
        <div class="form-stack">
          <div class="form-grid">
            <label class="field">
              <span class="field-label">本机监听端口</span>
              <input id="ep-lport" type="number" class="input mono" min="1" max="65535" value="${esc(state.nextRelayPort)}" />
            </label>
            <label class="field">
              <span class="field-label">协议</span>
              <select id="ep-proto" class="input">
                <option value="tcp">仅 TCP</option>
                <option value="udp">仅 UDP</option>
                <option value="both">TCP + UDP</option>
              </select>
            </label>
            <label class="field">
              <span class="field-label">目标地址（IP / 域名）</span>
              <input id="ep-rhost" class="input mono" placeholder="例如 34.4.208.81" />
            </label>
            <label class="field">
              <span class="field-label">目标端口</span>
              <input id="ep-rport" type="number" class="input mono" min="1" max="65535" placeholder="443" />
            </label>
          </div>
          <div class="info-strip">${icon("route")}<span class="mono" id="ep-preview"></span></div>
        </div>`,
      footerHtml: modalFooter("添加并重载", { saveIcon: "plus" }),
      onMount(body, footer) {
        const prev = () => {
          const l = $("#ep-lport", body).value || "?";
          const h = $("#ep-rhost", body).value.trim() || "目标地址";
          const p = $("#ep-rport", body).value || "?";
          $("#ep-preview", body).textContent = `${state.relayHost || "0.0.0.0"}:${l}  →  ${h}:${p}  (${protoText($("#ep-proto", body).value)})`;
        };
        prev();
        $$("input,select", body).forEach((el) => el.addEventListener("input", prev));
        $("#m-cancel", footer).onclick = closeModal;
        $("#m-save", footer).onclick = (e) => withBusy(e.currentTarget, async () => {
          const listen_port = Number($("#ep-lport", body).value);
          const protocol = $("#ep-proto", body).value;
          try {
            const res = await api("/api/realm/endpoints", {
              method: "POST",
              body: JSON.stringify({
                listen_port,
                remote_host: $("#ep-rhost", body).value.trim(),
                remote_port: Number($("#ep-rport", body).value),
                protocol,
              }),
            });
            closeModal();
            const ptxt = (res.firewall_hint?.protocols || [protoText(protocol)]).join(" + ");
            showFwBanner(`已新增自定义转发端口 ${listen_port}/${ptxt}，请在 1Panel 防火墙与云安全组放行。`);
            toast("转发规则已生效", "success");
            await loadRealm();
          } catch (err) {
            toast(err.message, "error");
          }
        });
      },
    });
  });

  /* ---------------------------------------------------------
     Settings
     --------------------------------------------------------- */
  function renderSettings() {
    const s = state.settings;
    if (!s) return;
    $("#sidebar-profile").textContent = s.profile_name || "MoVPN";
    $("#sub-url-display").textContent = s.sub_url || "";
    $("#sub-url-display").title = s.sub_url || "";
    $("#sidebar-sub-url").textContent = s.sub_url || "—";
    $("#sidebar-sub-url").title = s.sub_url || "";
    try {
      $("#sub-hero-qr").innerHTML = s.sub_url ? QR.svg(s.sub_url, { margin: 0 }) : "";
    } catch {
      $("#sub-hero-qr").innerHTML = "";
    }
    // Avoid clobbering a form the user is currently editing
    const form = $("#settings-form");
    if (!form.contains(document.activeElement)) {
      $("#set-profile-name").value = s.profile_name || "";
      $("#set-public-url").value = s.public_base_url || "";
      $("#set-relay-host").value = s.relay_host || "";
      $("#set-relay-port-start").value = s.relay_port_start || 24431;
      $("#set-token").value = s.token || "";
      $("#set-upstream-url").value = s.upstream_url || "";
      $("#set-prepend-nodes").checked = !!s.prepend_nodes;
      const scopeSel = $("#set-sub-traffic-scope");
      if (scopeSel) {
        const baseOpts = [
          `<option value="landing">汇总全部落地机（推荐）</option>`,
          `<option value="relay">仅统计中转机</option>`,
          `<option value="all">汇总全部服务器</option>`,
          `<option value="off">关闭回传</option>`,
        ];
        const hostOpts = (s.hosts_options || []).map(
          (h) => `<option value="${esc(h.host_id)}">仅单机：${esc(h.display_name || h.host_id)}</option>`
        );
        scopeSel.innerHTML = baseOpts.join("") + (hostOpts.length ? `<optgroup label="指定单台服务器">${hostOpts.join("")}</optgroup>` : "");
        scopeSel.value = s.sub_traffic_scope || "landing";
      }
      const prevEl = $("#set-sub-userinfo-preview");
      if (prevEl) {
        const u = s.sub_userinfo;
        prevEl.textContent = u
          ? `当前回传：已用 ${fmtBytes(u.used)} / 总额度 ${u.total > 0 ? fmtBytes(u.total) : "不限 (0)"} · Header: ${u.header}`
          : "已关闭订阅流量头回传";
      }
    }
    $("#set-agent-token").value = s.agent_token || "";
    const verEl = $("#set-current-version");
    if (verEl) verEl.textContent = s.version || "v0.0.0";
    const repoLink = $("#set-github-repo-link");
    if (repoLink && s.github_repo) {
      repoLink.textContent = s.github_repo;
      repoLink.href = `https://github.com/${s.github_repo}`;
    }
    const proxyEl = $("#set-github-proxy");
    if (proxyEl && document.activeElement !== proxyEl) {
      proxyEl.value = s.github_proxy || "";
    }
    renderUpdateInfo();
  }

  function renderUpdateInfo() {
    const info = state.updateInfo;
    const badgeEl = $("#update-version-badge");
    const box = $("#update-result");
    if (!badgeEl || !box) return;
    if (!info) {
      badgeEl.innerHTML = "";
      box.classList.add("hidden");
      box.innerHTML = "";
      return;
    }
    if (info.has_update) {
      badgeEl.innerHTML = `<span class="badge badge-amber">发现新版本 ${esc(info.latest_version)}</span>`;
    } else {
      badgeEl.innerHTML = `<span class="badge badge-green">已是最新</span>`;
    }

    const pubTime = info.published_at ? info.published_at.replace("T", " ").replace("Z", " UTC") : "";
    const notesText = info.changelog || "（该 Release 未附带更新说明）";
    const sizeText = info.asset_size ? fmtBytes(info.asset_size) : "";
    box.classList.remove("hidden");
    box.innerHTML = `
      <div class="update-result-head">
        <div class="update-result-meta">
          <b class="mono" style="color:var(--text)">${esc(info.release_name || info.latest_version)}</b>
          ${pubTime ? `<span>${esc(pubTime)}</span>` : ""}
          ${sizeText ? `<span>· ${esc(sizeText)}</span>` : ""}
          ${info.has_checksum ? `<span class="badge badge-cyan">SHA256 校验</span>` : ""}
        </div>
        ${info.release_url ? `<a class="update-link" href="${esc(info.release_url)}" target="_blank" rel="noopener noreferrer">${icon("external")}<span>GitHub Release</span></a>` : ""}
      </div>
      <pre class="update-notes">${esc(notesText)}</pre>
      <div class="update-actions">
        ${info.has_update
          ? `<button type="button" class="btn btn-primary btn-sm" id="btn-apply-update">${icon("download")}<span>一键更新到 ${esc(info.latest_version)}</span></button>`
          : `<button type="button" class="btn btn-soft btn-sm" id="btn-apply-update" data-force="1">${icon("download")}<span>重新安装 ${esc(info.latest_version)}</span></button>`}
      </div>`;

    const applyBtn = $("#btn-apply-update", box);
    if (applyBtn) {
      applyBtn.addEventListener("click", () => handleApplyUpdate(applyBtn, info, applyBtn.dataset.force === "1"));
    }
  }

  async function waitForPanelRestart(targetVersion) {
    toast("面板正在平滑重启，等待恢复连接…", "info");
    const deadline = Date.now() + 35000;
    await new Promise((r) => setTimeout(r, 1800));
    while (Date.now() < deadline) {
      try {
        const resp = await fetch("/health?_=" + Date.now(), { cache: "no-store" });
        if (resp.ok) {
          const data = await resp.json().catch(() => ({}));
          if (!targetVersion || data.version === targetVersion || Date.now() > deadline - 20000) {
            toast(`已重启上线（${data.version || targetVersion || "新版本"}），正在刷新页面…`, "success");
            setTimeout(() => window.location.reload(), 600);
            return;
          }
        }
      } catch {
        // Still restarting
      }
      await new Promise((r) => setTimeout(r, 1200));
    }
    toast("重启耗时较长，请手动刷新页面检查状态", "warn");
  }

  async function handleApplyUpdate(btn, info, force) {
    const ok = await confirmDialog({
      title: force ? `重新安装 ${info.latest_version}` : `更新到 ${info.latest_version}`,
      message: `将从 ${info.repo} 下载 ${info.asset_name} 并覆盖程序文件（自动备份旧版，保留 config.json、流量数据库与日志），完成后面板自动平滑重启。`,
      okText: force ? "确认重装" : "立即更新",
      tone: "primary",
    });
    if (!ok) return;
    await withBusy(btn, async () => {
      try {
        const res = await api("/api/system/update/apply", {
          method: "POST",
          body: JSON.stringify({
            github_proxy: $("#set-github-proxy").value.trim(),
            tag: info.latest_version,
            force: !!force,
          }),
        });
        if (res.restarting) {
          toast(res.message || `已更新至 ${res.target_version}`, "success");
          await waitForPanelRestart(res.target_version);
        } else {
          toast(res.message || "当前已是最新版本", "info");
        }
      } catch (err) {
        toast(err.message, "error");
      }
    });
  }

  $("#btn-save-update-cfg").addEventListener("click", (e) => withBusy(e.currentTarget, async () => {
    try {
      await api("/api/settings", {
        method: "PUT",
        body: JSON.stringify({
          github_proxy: $("#set-github-proxy").value.trim(),
        }),
      });
      toast("下载加速源已保存", "success");
      await loadSettings();
    } catch (err) {
      toast(err.message, "error");
    }
  }));

  $("#btn-check-update").addEventListener("click", (e) => withBusy(e.currentTarget, async () => {
    try {
      const proxy = $("#set-github-proxy").value.trim();
      const qs = new URLSearchParams();
      if (proxy) qs.set("proxy", proxy);
      const qstr = qs.toString();
      const info = await api(`/api/system/update/check${qstr ? "?" + qstr : ""}`);
      state.updateInfo = info;
      renderUpdateInfo();
      if (info.has_update) {
        toast(`发现新版本 ${info.latest_version}（当前 ${info.current_version}）`, "success");
      } else {
        toast(`当前已是最新版本 ${info.current_version}`, "info");
      }
    } catch (err) {
      toast(err.message, "error");
    }
  }));

  $("#settings-form").addEventListener("submit", (e) => {
    e.preventDefault();
    return withBusy($("#btn-save-settings"), async () => {
      try {
        await api("/api/settings", {
          method: "PUT",
          body: JSON.stringify({
            profile_name: $("#set-profile-name").value.trim(),
            public_base_url: $("#set-public-url").value.trim(),
            relay_host: $("#set-relay-host").value.trim(),
            relay_port_start: Number($("#set-relay-port-start").value || 24431),
            token: $("#set-token").value.trim(),
            sub_traffic_scope: $("#set-sub-traffic-scope").value,
            upstream_url: $("#set-upstream-url").value.trim(),
            prepend_nodes: $("#set-prepend-nodes").checked,
          }),
        });
        toast("配置已保存", "success");
        document.activeElement && document.activeElement.blur && document.activeElement.blur();
        await loadSettings();
      } catch (err) {
        toast(err.message, "error");
      }
    });
  });

  $("#btn-regen-token").addEventListener("click", async (e) => {
    const btn = e.currentTarget;
    const ok = await confirmDialog({
      title: "重新生成订阅 Token",
      message: "原订阅链接将立即失效，所有客户端需要更新为新链接。",
      okText: "重新生成",
      tone: "warn",
    });
    if (!ok) return;
    await withBusy(btn, async () => {
      try {
        const res = await api("/api/settings", { method: "PUT", body: JSON.stringify({ regenerate_token: true }) });
        $("#set-token").value = res.token;
        toast("已生成新的订阅 Token", "success");
        await loadSettings();
      } catch (err) {
        toast(err.message, "error");
      }
    });
  });

  $("#btn-copy-agent-token").addEventListener("click", () => {
    copyText($("#set-agent-token").value, "Agent Token 已复制");
  });

  $("#btn-regen-agent-token").addEventListener("click", async (e) => {
    const btn = e.currentTarget;
    const ok = await confirmDialog({
      title: "重置 Agent Token",
      message: "重置后所有已部署的 Agent 将无法上报，需要重新执行安装命令更新密钥。",
      okText: "确认重置",
      tone: "danger",
    });
    if (!ok) return;
    await withBusy(btn, async () => {
      try {
        const res = await api("/api/settings", { method: "PUT", body: JSON.stringify({ regenerate_agent_token: true }) });
        $("#set-agent-token").value = res.agent_token;
        if (state.settings) state.settings.agent_token = res.agent_token;
        toast("Agent Token 已重置", "warn");
      } catch (err) {
        toast(err.message, "error");
      }
    });
  });

  $("#pw-new").addEventListener("input", (e) => {
    const v = e.target.value;
    let lv = 0;
    if (v.length >= 6) lv++;
    if (v.length >= 10) lv++;
    if (/[A-Z]/.test(v) && /[a-z]/.test(v)) lv++;
    if (/\d/.test(v) && /[^A-Za-z0-9]/.test(v)) lv++;
    $("#pw-meter").dataset.level = v ? String(Math.max(1, lv)) : "0";
  });

  $("#password-form").addEventListener("submit", (e) => {
    e.preventDefault();
    const old_password = $("#pw-old").value;
    const new_password = $("#pw-new").value;
    const confirm_pw = $("#pw-confirm").value;
    if (new_password !== confirm_pw) {
      toast("两次输入的新密码不一致", "error");
      $("#pw-confirm").focus();
      return;
    }
    return withBusy($("#btn-save-password"), async () => {
      try {
        await api("/api/auth/password", {
          method: "POST",
          body: JSON.stringify({ old_password, new_password }),
        });
        $("#pw-old").value = "";
        $("#pw-new").value = "";
        $("#pw-confirm").value = "";
        $("#pw-meter").dataset.level = "0";
        toast("管理员密码已更新", "success");
      } catch (err) {
        toast(err.message, "error");
      }
    });
  });

  /* ---------------------------------------------------------
     Keyboard shortcuts
     --------------------------------------------------------- */
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      if (confirmResolve) {
        confirmResolve(false);
        return;
      }
      if (!$("#modal-backdrop").classList.contains("hidden")) {
        closeModal();
        return;
      }
    }
    if ($("#app-view").classList.contains("hidden")) return;
    if (e.ctrlKey || e.metaKey || e.altKey || e.isComposing) return;
    if (confirmResolve || !$("#modal-backdrop").classList.contains("hidden")) return;
    const tag = (e.target.tagName || "").toLowerCase();
    if (tag === "input" || tag === "textarea" || tag === "select" || e.target.isContentEditable) {
      if (e.key === "Escape") e.target.blur();
      return;
    }
    if (/^[1-4]$/.test(e.key)) {
      switchTab(TABS[Number(e.key) - 1]);
      e.preventDefault();
    } else if (e.key === "r" || e.key === "R") {
      switchTab(state.tab);
      e.preventDefault();
    } else if (e.key === "/") {
      e.preventDefault();
      if (state.tab !== "nodes") switchTab("nodes");
      setTimeout(() => $("#node-search").focus(), 30);
    }
  });

  /* ---------------------------------------------------------
     QR Code encoder (byte mode · ECC level M · versions 1–40)
     --------------------------------------------------------- */
  const QR = (() => {
    const ECC_M = [-1, 10, 16, 26, 18, 24, 16, 18, 22, 22, 26, 30, 22, 22, 24, 24, 28, 28, 26, 26, 26, 26, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28];
    const BLK_M = [-1, 1, 1, 1, 2, 2, 4, 4, 4, 5, 5, 5, 8, 9, 9, 10, 10, 11, 13, 14, 16, 17, 17, 18, 20, 21, 23, 25, 26, 28, 29, 31, 33, 35, 37, 38, 40, 43, 45, 47, 49];
    const rawModules = (v) => {
      let r = (16 * v + 128) * v + 64;
      if (v >= 2) {
        const n = Math.floor(v / 7) + 2;
        r -= (25 * n - 10) * n - 55;
        if (v >= 7) r -= 36;
      }
      return r;
    };
    const dataCw = (v) => Math.floor(rawModules(v) / 8) - ECC_M[v] * BLK_M[v];
    const gmul = (x, y) => {
      let z = 0;
      for (let i = 7; i >= 0; i--) {
        z = (z << 1) ^ ((z >>> 7) * 0x11d);
        z ^= ((y >>> i) & 1) * x;
      }
      return z;
    };
    const rsDivisor = (deg) => {
      const r = new Array(deg).fill(0);
      r[deg - 1] = 1;
      let root = 1;
      for (let i = 0; i < deg; i++) {
        for (let j = 0; j < r.length; j++) {
          r[j] = gmul(r[j], root);
          if (j + 1 < r.length) r[j] ^= r[j + 1];
        }
        root = gmul(root, 0x02);
      }
      return r;
    };
    const rsRemainder = (data, div) => {
      const r = div.map(() => 0);
      for (const b of data) {
        const f = b ^ r.shift();
        r.push(0);
        div.forEach((c, i) => (r[i] ^= gmul(c, f)));
      }
      return r;
    };
    const MASKS = [
      (x, y) => (x + y) % 2 === 0,
      (x, y) => y % 2 === 0,
      (x, y) => x % 3 === 0,
      (x, y) => (x + y) % 3 === 0,
      (x, y) => (Math.floor(x / 3) + Math.floor(y / 2)) % 2 === 0,
      (x, y) => ((x * y) % 2) + ((x * y) % 3) === 0,
      (x, y) => (((x * y) % 2) + ((x * y) % 3)) % 2 === 0,
      (x, y) => (((x + y) % 2) + ((x * y) % 3)) % 2 === 0,
    ];

    function encode(text, forceMask = -1) {
      const bytes = Array.from(new TextEncoder().encode(text));
      let ver = 1;
      for (; ver <= 40; ver++) {
        const cc = ver <= 9 ? 8 : 16;
        if (4 + cc + bytes.length * 8 <= dataCw(ver) * 8) break;
      }
      if (ver > 40) throw new Error("data too long");
      const ccBits = ver <= 9 ? 8 : 16;

      const bits = [];
      const push = (val, len) => {
        for (let i = len - 1; i >= 0; i--) bits.push((val >>> i) & 1);
      };
      push(0x4, 4);
      push(bytes.length, ccBits);
      bytes.forEach((b) => push(b, 8));
      const cap = dataCw(ver) * 8;
      push(0, Math.min(4, cap - bits.length));
      push(0, (8 - (bits.length % 8)) % 8);
      for (let pad = 0xec; bits.length < cap; pad ^= 0xec ^ 0x11) push(pad, 8);
      const data = [];
      for (let i = 0; i < bits.length; i += 8) {
        let b = 0;
        for (let j = 0; j < 8; j++) b = (b << 1) | bits[i + j];
        data.push(b);
      }

      // Error correction + interleave
      const nb = BLK_M[ver];
      const eccLen = ECC_M[ver];
      const raw = Math.floor(rawModules(ver) / 8);
      const nShort = nb - (raw % nb);
      const shortLen = Math.floor(raw / nb);
      const div = rsDivisor(eccLen);
      const blocks = [];
      for (let i = 0, k = 0; i < nb; i++) {
        const dat = data.slice(k, k + shortLen - eccLen + (i < nShort ? 0 : 1));
        k += dat.length;
        const ecc = rsRemainder(dat, div);
        if (i < nShort) dat.push(0);
        blocks.push(dat.concat(ecc));
      }
      const all = [];
      for (let i = 0; i < blocks[0].length; i++) {
        blocks.forEach((b, j) => {
          if (i !== shortLen - eccLen || j >= nShort) all.push(b[i]);
        });
      }

      // Matrix
      const size = ver * 4 + 17;
      const m = Array.from({ length: size }, () => new Array(size).fill(false));
      const fn = Array.from({ length: size }, () => new Array(size).fill(false));
      const set = (x, y, d) => {
        m[y][x] = d;
        fn[y][x] = true;
      };
      for (let i = 0; i < size; i++) {
        set(6, i, i % 2 === 0);
        set(i, 6, i % 2 === 0);
      }
      const finder = (cx, cy) => {
        for (let dy = -4; dy <= 4; dy++) {
          for (let dx = -4; dx <= 4; dx++) {
            const d = Math.max(Math.abs(dx), Math.abs(dy));
            const x = cx + dx, y = cy + dy;
            if (x >= 0 && x < size && y >= 0 && y < size) set(x, y, d !== 2 && d !== 4);
          }
        }
      };
      finder(3, 3);
      finder(size - 4, 3);
      finder(3, size - 4);
      if (ver > 1) {
        const n = Math.floor(ver / 7) + 2;
        const step = Math.floor((ver * 8 + n * 3 + 5) / (n * 4 - 4)) * 2;
        const pos = [6];
        for (let p = size - 7; pos.length < n; p -= step) pos.splice(1, 0, p);
        for (let i = 0; i < n; i++) {
          for (let j = 0; j < n; j++) {
            if ((i === 0 && j === 0) || (i === 0 && j === n - 1) || (i === n - 1 && j === 0)) continue;
            for (let dy = -2; dy <= 2; dy++) {
              for (let dx = -2; dx <= 2; dx++) set(pos[i] + dx, pos[j] + dy, Math.max(Math.abs(dx), Math.abs(dy)) !== 1);
            }
          }
        }
      }
      const drawFormat = (mask) => {
        const d = (0 << 3) | mask; // ECC level M = 0b00
        let r = d;
        for (let i = 0; i < 10; i++) r = (r << 1) ^ ((r >>> 9) * 0x537);
        const b = ((d << 10) | r) ^ 0x5412;
        const g = (i) => ((b >>> i) & 1) !== 0;
        for (let i = 0; i <= 5; i++) set(8, i, g(i));
        set(8, 7, g(6));
        set(8, 8, g(7));
        set(7, 8, g(8));
        for (let i = 9; i < 15; i++) set(14 - i, 8, g(i));
        for (let i = 0; i < 8; i++) set(size - 1 - i, 8, g(i));
        for (let i = 8; i < 15; i++) set(8, size - 15 + i, g(i));
        set(8, size - 8, true);
      };
      drawFormat(0);
      if (ver >= 7) {
        let r = ver;
        for (let i = 0; i < 12; i++) r = (r << 1) ^ ((r >>> 11) * 0x1f25);
        const b = (ver << 12) | r;
        for (let i = 0; i < 18; i++) {
          const bit = ((b >>> i) & 1) !== 0;
          const a = size - 11 + (i % 3), c = Math.floor(i / 3);
          set(a, c, bit);
          set(c, a, bit);
        }
      }
      let bi = 0;
      for (let right = size - 1; right >= 1; right -= 2) {
        if (right === 6) right = 5;
        for (let vert = 0; vert < size; vert++) {
          for (let j = 0; j < 2; j++) {
            const x = right - j;
            const up = ((right + 1) & 2) === 0;
            const y = up ? size - 1 - vert : vert;
            if (!fn[y][x] && bi < all.length * 8) {
              m[y][x] = ((all[bi >>> 3] >>> (7 - (bi & 7))) & 1) !== 0;
              bi++;
            }
          }
        }
      }

      const applyMask = (k) => {
        for (let y = 0; y < size; y++) {
          for (let x = 0; x < size; x++) if (!fn[y][x] && MASKS[k](x, y)) m[y][x] = !m[y][x];
        }
      };
      const PAT = [1, 0, 1, 1, 1, 0, 1, 0, 0, 0, 0];
      const penalty = () => {
        let p = 0;
        const line = (get) => {
          let run = 1;
          for (let i = 1; i < size; i++) {
            if (get(i) === get(i - 1)) {
              run++;
              if (run === 5) p += 3;
              else if (run > 5) p++;
            } else run = 1;
          }
          for (let i = 0; i + 10 < size; i++) {
            let a = true, b = true;
            for (let k = 0; k < 11; k++) {
              const v = get(i + k) ? 1 : 0;
              if (v !== PAT[k]) a = false;
              if (v !== PAT[10 - k]) b = false;
              if (!a && !b) break;
            }
            if (a) p += 40;
            if (b) p += 40;
          }
        };
        for (let y = 0; y < size; y++) line((i) => m[y][i]);
        for (let x = 0; x < size; x++) line((i) => m[i][x]);
        for (let y = 0; y < size - 1; y++) {
          for (let x = 0; x < size - 1; x++) {
            const c = m[y][x];
            if (c === m[y][x + 1] && c === m[y + 1][x] && c === m[y + 1][x + 1]) p += 3;
          }
        }
        let dark = 0;
        m.forEach((r) => r.forEach((c) => c && dark++));
        const total = size * size;
        const k = Math.ceil(Math.abs(dark * 20 - total * 10) / total) - 1;
        p += Math.max(0, k) * 10;
        return p;
      };

      let best = forceMask;
      if (best < 0) {
        let bestP = Infinity;
        for (let k = 0; k < 8; k++) {
          applyMask(k);
          drawFormat(k);
          const p = penalty();
          if (p < bestP) {
            bestP = p;
            best = k;
          }
          applyMask(k);
        }
      }
      applyMask(best);
      drawFormat(best);
      return { size, modules: m, version: ver, mask: best };
    }

    function svg(text, { margin = 2, color = "#0b0d12" } = {}) {
      const { size, modules } = encode(text);
      const s = size + margin * 2;
      let d = "";
      for (let y = 0; y < size; y++) {
        for (let x = 0; x < size; x++) {
          if (modules[y][x]) d += `M${x + margin} ${y + margin}h1v1h-1z`;
        }
      }
      return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${s} ${s}" shape-rendering="crispEdges"><rect width="${s}" height="${s}" fill="#fff"/><path d="${d}" fill="${color}"/></svg>`;
    }

    return { encode, svg };
  })();
  window.__MoQR = QR; // exposed for diagnostics

  /* ---------------------------------------------------------
     Bootstrap
     --------------------------------------------------------- */
  hydrateIcons();
  applyTheme(currentTheme(), false);

  async function init() {
    try {
      const me = await api("/api/auth/me");
      if (me.authenticated) {
        showApp();
        switchTab(tabFromHash() || "traffic", { load: false });
        await loadAll();
      } else {
        showLogin();
      }
    } catch {
      showLogin();
    }
  }

  // Auto-refresh traffic every 30s while visible on the traffic tab
  setInterval(() => {
    if (document.hidden) return;
    if ($("#app-view").classList.contains("hidden")) return;
    if (state.tab === "traffic") loadTraffic({ silent: true });
  }, 30000);

  // Keep relative times fresh
  setInterval(() => {
    if (!document.hidden && state.tab === "traffic" && state.traffic && !$("#app-view").classList.contains("hidden")) {
      const tip = $("#tooltip");
      if (tip.classList.contains("hidden")) renderHosts();
    }
  }, 60000);

  document.addEventListener("visibilitychange", () => {
    if (!document.hidden && !$("#app-view").classList.contains("hidden") && state.tab === "traffic" && Date.now() - state.lastSync > 30000) {
      loadTraffic({ silent: true });
    }
  });

  init();
})();
