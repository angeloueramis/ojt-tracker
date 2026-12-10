(function () {
  "use strict";
  var api = App.api, esc = App.esc, toast = App.toast;
  Chart.defaults.font.family = '"Public Sans", system-ui, sans-serif';
  Chart.defaults.color = "#55696a";
  Chart.defaults.borderColor = "#e4efec";
  var MAX_BYTES = 5 * 1024 * 1024;
  var chart = null, timer = null, openSince = null, deleteId = null;

  var $ = function (id) { return document.getElementById(id); };
  var clockOutModal = new bootstrap.Modal($("clockOutModal"));
  var deleteModal = new bootstrap.Modal($("deleteModal"));

  // ---------- summary: progress, chart, punch clock ----------
  async function loadSummary() {
    var d = await api("/api/student/summary/");
    if (!d.ok) { toast(d.error, "error"); return; }
    $("approvedHours").textContent = d.approved_hours;
    $("pendingHours").textContent = d.pending_hours;
    $("requiredHours").textContent = d.required_hours;
    $("progressBar").style.width = d.percent + "%";
    $("progressWrap").setAttribute("aria-valuenow", d.percent);
    $("percentText").textContent = d.percent + "% complete";
    var chip = $("riskChip");
    var labels = { on_track: "On track", at_risk: "At risk", completed: "Completed" };
    chip.className = "chip chip-" + d.risk;
    chip.textContent = labels[d.risk] || "";
    drawChart(d.chart);
    setPunch(d.open_since);
  }

  function drawChart(c) {
    var ctx = $("weeklyChart");
    var data = {
      labels: c.labels,
      datasets: [
        { label: "Approved", data: c.approved, backgroundColor: "#6fb0a5", borderRadius: 4 },
        { label: "Pending", data: c.pending, backgroundColor: "#f2c27b", borderRadius: 4 }
      ]
    };
    if (chart) { chart.data = data; chart.update(); return; }
    chart = new Chart(ctx, {
      type: "bar", data: data,
      options: {
        responsive: true, maintainAspectRatio: false,
        scales: { x: { stacked: true }, y: { stacked: true, beginAtZero: true, title: { display: true, text: "Hours" } } },
        plugins: { legend: { position: "bottom" } }
      }
    });
  }

  function pad(n) { return String(n).padStart(2, "0"); }
  function tick() {
    var s = Math.max(0, Math.floor((Date.now() - openSince) / 1000));
    $("punchTime").textContent = pad(Math.floor(s / 3600)) + ":" + pad(Math.floor(s / 60) % 60) + ":" + pad(s % 60);
  }
  function setPunch(openSinceIso) {
    clearInterval(timer);
    var card = $("punchCard"), btn = $("clockBtn");
    btn.disabled = false;
    if (openSinceIso) {
      openSince = new Date(openSinceIso).getTime();
      card.classList.add("is-on");
      $("punchLabel").textContent = "On the clock";
      btn.textContent = "Clock out";
      btn.dataset.mode = "out";
      tick(); timer = setInterval(tick, 1000);
    } else {
      card.classList.remove("is-on");
      $("punchLabel").textContent = "Off the clock";
      $("punchTime").textContent = "00:00:00";
      btn.textContent = "Clock in";
      btn.dataset.mode = "in";
    }
  }

  $("clockBtn").addEventListener("click", async function () {
    var btn = this;
    if (btn.dataset.mode === "out") { $("clockOutForm").classList.remove("was-validated"); clockOutModal.show(); return; }
    btn.disabled = true;
    var d = await api("/api/student/clock-in/", { method: "POST" });
    toast(d.ok ? d.message : d.error, d.ok ? "ok" : "error");
    await loadSummary(); loadLogs();
  });

  $("clockOutForm").addEventListener("submit", async function (e) {
    e.preventDefault();
    if (!this.checkValidity()) return;                     // validation.js shows the feedback
    var btn = $("clockOutSubmit"); btn.disabled = true;
    var d = await api("/api/student/clock-out/", { method: "POST", json: { tasks: $("tasksInput").value } });
    btn.disabled = false;
    if (!d.ok) { toast(d.error, "error"); return; }
    clockOutModal.hide(); this.reset(); this.classList.remove("was-validated");
    toast(d.message);
    await loadSummary(); loadLogs();
  });

  // ---------- logs table: async filter + inline delete ----------
  async function loadLogs() {
    var qs = new URLSearchParams({ q: $("logSearch").value, status: $("logStatus").value });
    var d = await api("/api/student/logs/?" + qs.toString());
    var body = $("logBody");
    if (!d.ok) { body.innerHTML = '<tr class="empty-row"><td colspan="7">' + esc(d.error) + "</td></tr>"; return; }
    if (!d.logs.length) { body.innerHTML = '<tr class="empty-row"><td colspan="7">No logs match. Clock in to record your first shift.</td></tr>'; return; }
    body.innerHTML = d.logs.map(function (l) {
      var del = (l.status === "pending" && l.clock_out)
        ? '<button class="btn btn-sm btn-outline-danger" data-del="' + esc(l.id) + '" type="button">Delete</button>' : "";
      return "<tr id='log-" + esc(l.id) + "'><td>" + esc(l.clock_in) + "</td><td>" + esc(l.clock_out || "in progress") +
        "</td><td>" + esc(l.hours) + '</td><td class="task-cell">' + esc(l.tasks) +
        '</td><td><span class="chip chip-' + esc(l.status) + '">' + esc(l.status) + "</span></td><td>" +
        esc(l.remarks) + "</td><td>" + del + "</td></tr>";
    }).join("");
  }
  $("logSearch").addEventListener("input", App.debounce(loadLogs, 300));
  $("logStatus").addEventListener("change", loadLogs);

  $("logBody").addEventListener("click", function (e) {
    var b = e.target.closest("[data-del]");
    if (b) { deleteId = b.dataset.del; deleteModal.show(); }
  });
  $("confirmDelete").addEventListener("click", async function () {
    var d = await api("/api/student/logs/" + encodeURIComponent(deleteId) + "/", { method: "DELETE" });
    deleteModal.hide();
    toast(d.ok ? d.message : d.error, d.ok ? "ok" : "error");
    if (d.ok) { var row = $("log-" + deleteId); if (row) row.remove(); loadSummary(); }
  });

  // ---------- reports: async upload with client-side checks ----------
  async function loadReports() {
    var d = await api("/api/student/reports/");
    var ul = $("reportList");
    if (!d.ok || !d.reports.length) { ul.innerHTML = '<li class="list-group-item text-muted">No reports yet.</li>'; return; }
    ul.innerHTML = d.reports.map(function (r) {
      var grade = r.grade === null ? '<span class="chip chip-pending">Not graded</span>'
        : '<span class="chip chip-approved">' + esc(r.grade) + "/100</span>";
      return '<li class="list-group-item"><div class="d-flex justify-content-between"><strong>Week ' + esc(r.week_number) +
        "</strong>" + grade + '</div><a href="' + esc(r.download_url) + '">' + esc(r.original_name) + "</a> <span class='text-muted small'>" +
        esc(r.size_kb) + " KB</span>" + (r.feedback ? '<div class="small mt-1">' + esc(r.feedback) + "</div>" : "") + "</li>";
    }).join("");
  }

  $("reportForm").addEventListener("submit", async function (e) {
    e.preventDefault();
    var file = $("fileInput").files[0], fb = $("fileFeedback");
    $("fileInput").setCustomValidity("");
    if (file) {
      var bad = null;
      if (!/\.pdf$/i.test(file.name) || file.type !== "application/pdf") bad = "Only PDF files are allowed.";
      else if (file.size > MAX_BYTES) bad = "File is larger than 5 MB.";
      if (bad) { $("fileInput").setCustomValidity(bad); fb.textContent = bad; }
    }
    if (!this.checkValidity()) return;
    var fd = new FormData();
    fd.append("week_number", $("weekInput").value);
    fd.append("file", file);
    var btn = $("uploadBtn"); btn.disabled = true;
    var d = await api("/api/student/reports/", { method: "POST", form: fd });
    btn.disabled = false;
    toast(d.ok ? d.message : d.error, d.ok ? "ok" : "error");
    if (d.ok) { this.reset(); this.classList.remove("was-validated"); loadReports(); }
  });
  $("fileInput").addEventListener("change", function () { this.setCustomValidity(""); $("fileFeedback").textContent = "Choose a PDF file."; });

  loadSummary(); loadLogs(); loadReports();
})();
