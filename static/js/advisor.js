(function () {
  "use strict";
  var api = App.api, esc = App.esc, toast = App.toast;
  Chart.defaults.font.family = '"Public Sans", system-ui, sans-serif';
  Chart.defaults.color = "#55696a";
  Chart.defaults.borderColor = "#e4efec";
  var $ = function (id) { return document.getElementById(id); };
  var reviewModal = new bootstrap.Modal($("reviewModal"));
  var gradeModal = new bootstrap.Modal($("gradeModal"));
  var logCache = {}, reportCache = {}, activeLog = null, activeReport = null;
  var barChart = null, donutChart = null;
  var RISK_LABEL = { on_track: "On track", at_risk: "At risk", completed: "Completed" };

  // ---------- students table (AJAX search + risk filter) ----------
  async function loadStudents() {
    var qs = new URLSearchParams({ q: $("studentSearch").value, risk: $("riskFilter").value });
    var d = await api("/api/advisor/students/?" + qs.toString());
    var body = $("studentBody");
    if (!d.ok) { body.innerHTML = '<tr class="empty-row"><td colspan="5">' + esc(d.error) + "</td></tr>"; return; }
    if (!d.students.length) { body.innerHTML = '<tr class="empty-row"><td colspan="5">No students match these filters.</td></tr>'; return; }
    body.innerHTML = d.students.map(function (s) {
      return "<tr><td><div class='fw-semibold'>" + esc(s.student) + "</div><div class='small text-muted'>" + esc(s.student_number) +
        "</div></td><td>" + esc(s.company) + "</td><td><div class='progress' style='height:.6rem' role='progressbar' aria-label='Progress for " +
        esc(s.student) + "' aria-valuenow='" + esc(s.percent) + "' aria-valuemin='0' aria-valuemax='100'><div class='progress-bar' style='width:" +
        Number(s.percent) + "%'></div></div><div class='small text-muted mt-1'>" + esc(s.approved_hours) + " / " + esc(s.required_hours) +
        " h (" + esc(s.percent) + "%)</div></td><td>" + esc(s.pending_logs) + "</td><td><span class='chip chip-" + esc(s.risk) + "'>" +
        esc(RISK_LABEL[s.risk]) + "</span></td></tr>";
    }).join("");
  }
  $("studentSearch").addEventListener("input", App.debounce(loadStudents, 300));
  $("riskFilter").addEventListener("change", loadStudents);

  // ---------- charts (data from /api/advisor/chart/) ----------
  async function loadCharts() {
    var d = await api("/api/advisor/chart/");
    if (!d.ok) return;
    var bar = { labels: d.labels, datasets: [{ label: "% complete", data: d.percent, backgroundColor: "#6fb0a5", borderRadius: 4 }] };
    var rc = d.risk_counts;
    var dn = { labels: ["On track", "At risk", "Completed"], datasets: [{
      data: [rc.on_track, rc.at_risk, rc.completed],
      backgroundColor: ["#7fb8ad", "#e59a8c", "#8fabd6"],
      borderColor: "#ffffff", borderWidth: 3
    }] };
    if (barChart) { barChart.data = bar; barChart.update(); donutChart.data = dn; donutChart.update(); return; }
    barChart = new Chart($("completionChart"), { type: "bar", data: bar, options: {
      indexAxis: "y", responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false } },
      scales: { x: { min: 0, max: 100, title: { display: true, text: "% of required hours approved" } } } } });
    donutChart = new Chart($("riskChart"), { type: "doughnut", data: dn, options: {
      responsive: true, maintainAspectRatio: false, plugins: { legend: { position: "bottom" } } } });
  }

  // ---------- logs to review ----------
  async function loadLogs() {
    var d = await api("/api/advisor/logs/?status=" + encodeURIComponent($("logFilter").value));
    var body = $("logBody");
    if (!d.ok) { body.innerHTML = '<tr class="empty-row"><td colspan="7">' + esc(d.error) + "</td></tr>"; return; }
    logCache = {}; d.logs.forEach(function (l) { logCache[l.id] = l; });
    if ($("logFilter").value === "pending") $("pendingBadge").textContent = d.logs.length;
    if (!d.logs.length) { body.innerHTML = '<tr class="empty-row"><td colspan="7">Nothing here. You are all caught up.</td></tr>'; return; }
    body.innerHTML = d.logs.map(function (l) {
      return "<tr><td>" + esc(l.student) + "</td><td>" + esc(l.clock_in) + "</td><td>" + esc(l.clock_out) + "</td><td>" + esc(l.hours) +
        "</td><td class='task-cell'>" + esc(l.tasks) + "</td><td><span class='chip chip-" + esc(l.status) + "'>" + esc(l.status) +
        "</span></td><td><button class='btn btn-sm btn-outline-primary' data-review='" + esc(l.id) + "' type='button'>Review</button></td></tr>";
    }).join("");
  }
  $("logFilter").addEventListener("change", loadLogs);
  $("logBody").addEventListener("click", function (e) {
    var b = e.target.closest("[data-review]"); if (!b) return;
    activeLog = logCache[b.dataset.review];
    $("reviewWho").textContent = activeLog.student + " · " + activeLog.hours + " h";
    $("reviewTasks").textContent = activeLog.tasks;
    $("remarksInput").value = activeLog.remarks || "";
    $("remarksError").classList.add("d-none");
    reviewModal.show();
  });
  $("reviewForm").addEventListener("click", async function (e) {
    var btn = e.target.closest("[data-action]"); if (!btn || !activeLog) return;
    var action = btn.dataset.action, remarks = $("remarksInput").value.trim();
    if (action === "reject" && !remarks) { $("remarksError").classList.remove("d-none"); $("remarksInput").focus(); return; }
    btn.disabled = true;
    var d = await api("/api/advisor/logs/" + encodeURIComponent(activeLog.id) + "/review/", { method: "POST", json: { action: action, remarks: remarks } });
    btn.disabled = false;
    toast(d.ok ? d.message : d.error, d.ok ? "ok" : "error");
    if (d.ok) { reviewModal.hide(); loadLogs(); loadStudents(); loadCharts(); }
  });

  // ---------- reports ----------
  async function loadReports() {
    var d = await api("/api/advisor/reports/");
    var body = $("reportBody");
    if (!d.ok || !d.reports.length) { body.innerHTML = '<tr class="empty-row"><td colspan="6">No reports submitted yet.</td></tr>'; return; }
    reportCache = {}; d.reports.forEach(function (r) { reportCache[r.id] = r; });
    body.innerHTML = d.reports.map(function (r) {
      var grade = r.grade === null ? "<span class='chip chip-pending'>Not graded</span>" : "<span class='chip chip-approved'>" + esc(r.grade) + "/100</span>";
      return "<tr><td>" + esc(r.student) + "</td><td>" + esc(r.week_number) + "</td><td><a href='" + esc(r.download_url) + "'>" + esc(r.original_name) +
        "</a></td><td>" + esc(r.uploaded_at) + "</td><td>" + grade + "</td><td><button class='btn btn-sm btn-outline-primary' data-grade='" +
        esc(r.id) + "' type='button'>Grade</button></td></tr>";
    }).join("");
  }
  $("reportBody").addEventListener("click", function (e) {
    var b = e.target.closest("[data-grade]"); if (!b) return;
    activeReport = reportCache[b.dataset.grade];
    $("gradeWho").textContent = activeReport.student + " · Week " + activeReport.week_number;
    $("gradeInput").value = activeReport.grade === null ? "" : activeReport.grade;
    $("feedbackInput").value = activeReport.feedback || "";
    $("gradeForm").classList.remove("was-validated");
    gradeModal.show();
  });
  $("gradeForm").addEventListener("submit", async function (e) {
    e.preventDefault();
    if (!this.checkValidity() || !activeReport) return;
    var d = await api("/api/advisor/reports/" + encodeURIComponent(activeReport.id) + "/grade/", { method: "POST",
      json: { grade: $("gradeInput").value, feedback: $("feedbackInput").value } });
    toast(d.ok ? d.message : d.error, d.ok ? "ok" : "error");
    if (d.ok) { gradeModal.hide(); loadReports(); }
  });

  loadStudents(); loadCharts(); loadLogs(); loadReports();
})();
