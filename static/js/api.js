// Shared helpers: CSRF-aware fetch wrapper, toasts, and XSS-safe escaping.
(function () {
  "use strict";

  function getCookie(name) {
    var match = document.cookie.split("; ").find(function (c) { return c.startsWith(name + "="); });
    return match ? decodeURIComponent(match.split("=")[1]) : null;
  }

  function csrfToken() {
    var meta = document.querySelector('meta[name="csrf-token"]');
    return getCookie("csrftoken") || (meta ? meta.content : "");
  }

  // XSS defence: escape anything that is interpolated into innerHTML.
  function esc(value) {
    var div = document.createElement("div");
    div.textContent = value === null || value === undefined ? "" : String(value);
    return div.innerHTML.replace(/"/g, "&quot;").replace(/'/g, "&#39;");
  }

  function toast(message, type) {
    var host = document.getElementById("toastHost");
    if (!host) return;
    var el = document.createElement("div");
    el.className = "toast align-items-center border-0 text-bg-" + (type === "error" ? "danger" : "success");
    el.setAttribute("role", type === "error" ? "alert" : "status");
    el.innerHTML = '<div class="d-flex"><div class="toast-body"></div>' +
      '<button type="button" class="btn-close btn-close-white me-2 m-auto" data-bs-dismiss="toast" aria-label="Close"></button></div>';
    el.querySelector(".toast-body").textContent = message;           // textContent = safe
    host.appendChild(el);
    var t = new bootstrap.Toast(el, { delay: 4000 });
    el.addEventListener("hidden.bs.toast", function () { el.remove(); });
    t.show();
  }

  // api(url, {method, json, form}) -> resolves {ok, ...data} ; never throws on HTTP errors
  async function api(url, opts) {
    opts = opts || {};
    var headers = { "X-Requested-With": "XMLHttpRequest" };
    var init = { method: opts.method || "GET", headers: headers, credentials: "same-origin" };
    if (init.method !== "GET") headers["X-CSRFToken"] = csrfToken();   // CSRF token on every unsafe request
    if (opts.json !== undefined) {
      headers["Content-Type"] = "application/json";
      init.body = JSON.stringify(opts.json);
    } else if (opts.form) {
      init.body = opts.form;                                            // FormData: browser sets boundary
    }
    try {
      var res = await fetch(url, init);
      if (res.status === 401) { window.location.href = "/login/"; return { ok: false, error: "Session expired." }; }
      var data = await res.json().catch(function () { return {}; });
      if (!res.ok && data.ok === undefined) data = { ok: false, error: "Request failed (" + res.status + ")." };
      return data;
    } catch (e) {
      return { ok: false, error: "Network error. Check your connection and try again." };
    }
  }

  function debounce(fn, ms) {
    var t;
    return function () { var a = arguments, c = this; clearTimeout(t); t = setTimeout(function () { fn.apply(c, a); }, ms); };
  }

  window.App = { api: api, esc: esc, toast: toast, debounce: debounce };
})();
