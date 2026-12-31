const state = {
  token: localStorage.getItem("token") || "",
  user: null,
  profile: null,
  resume: null,
  page: "dashboard",
  error: "",
  jobs: [],
  applications: [],
  dashboard: null,
  selectedJob: null,
};

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function safeUrl(value) {
  try {
    const parsed = new URL(String(value || ""), window.location.origin);
    if (parsed.protocol === "http:" || parsed.protocol === "https:") {
      return escapeHtml(parsed.href);
    }
  } catch {
    return "";
  }
  return "";
}

const STATUSES = [
  "shortlisted", "ready_to_apply", "applied", "recruiter_responded", "hr_screening",
  "technical_interview", "final_interview", "offer_received", "offer_accepted", "joined",
  "rejected", "on_hold", "withdrawn", "no_response", "offer_declined",
];

async function api(path, options = {}) {
  const headers = Object.assign({}, options.headers || {});
  if (!(options.body instanceof FormData)) {
    headers["Content-Type"] = headers["Content-Type"] || "application/json";
  }
  if (state.token) headers.Authorization = `Bearer ${state.token}`;
  const response = await fetch(path, { ...options, headers });
  const text = await response.text();
  let data = null;
  try { data = text ? JSON.parse(text) : null; } catch { data = { detail: text }; }
  if (!response.ok) {
    const detail = data && (data.detail || data.error || data.message);
    throw new Error(typeof detail === "string" ? detail : "Request failed");
  }
  return data;
}

function setError(error) {
  state.error = error ? String(error.message || error) : "";
  render();
}

async function bootstrap() {
  if (!state.token) return render();
  try {
    const me = await api("/api/v1/auth/me");
    state.user = me.user;
    state.profile = me.profile;
    state.resume = me.resume;
    await loadPage();
  } catch (error) {
    state.token = "";
    localStorage.removeItem("token");
    setError(error);
  }
}

async function loadPage() {
  state.error = "";
  if (state.page === "dashboard") state.dashboard = await api("/api/v1/me/dashboard");
  if (state.page === "jobs") {
    const q = document.getElementById("job-q")?.value || "";
    const location = document.getElementById("job-location")?.value || "";
    const params = new URLSearchParams({ sort: "match_score", limit: "50" });
    if (q) params.set("q", q);
    if (location) params.set("location", location);
    const data = await api(`/api/v1/me/jobs?${params.toString()}`);
    state.jobs = data.jobs || [];
  }
  if (state.page === "applications") {
    const data = await api("/api/v1/me/applications");
    state.applications = data.applications || [];
  }
  if (state.page === "profile") {
    const me = await api("/api/v1/auth/me");
    state.profile = me.profile;
    state.resume = me.resume;
  }
  render();
}

function nav(page) {
  state.page = page;
  state.selectedJob = null;
  loadPage().catch(setError);
}

function logout() {
  state.token = "";
  state.user = null;
  localStorage.removeItem("token");
  render();
}

async function submitAuth(event, mode) {
  event.preventDefault();
  const form = new FormData(event.target);
  try {
    const data = await api(`/api/v1/auth/${mode}`, {
      method: "POST",
      body: JSON.stringify({
        email: form.get("email"),
        password: form.get("password"),
        full_name: form.get("full_name") || undefined,
      }),
    });
    state.token = data.token;
    localStorage.setItem("token", data.token);
    state.user = data.user;
    state.profile = data.profile;
    state.page = "dashboard";
    await loadPage();
  } catch (error) {
    setError(error);
  }
}

async function saveProfile(event) {
  event.preventDefault();
  const form = new FormData(event.target);
  const split = (value) => String(value || "").split(",").map((item) => item.trim()).filter(Boolean);
  try {
    state.profile = await api("/api/v1/me/profile", {
      method: "PUT",
      body: JSON.stringify({
        full_name: form.get("full_name"),
        skills: split(form.get("skills")),
        experience_years: form.get("experience_years") ? Number(form.get("experience_years")) : null,
        preferred_roles: split(form.get("preferred_roles")),
        expected_salary: form.get("expected_salary") ? Number(form.get("expected_salary")) : null,
        current_salary: form.get("current_salary") ? Number(form.get("current_salary")) : null,
        location: form.get("location"),
        notice_period_days: form.get("notice_period_days") ? Number(form.get("notice_period_days")) : null,
        work_mode: form.get("work_mode"),
        employment_type: form.get("employment_type"),
      }),
    });
    await loadPage();
  } catch (error) {
    setError(error);
  }
}

async function uploadResume(event) {
  event.preventDefault();
  const file = event.target.file.files[0];
  if (!file) return;
  const body = new FormData();
  body.append("file", file);
  try {
    state.resume = await api("/api/v1/me/resume", { method: "POST", body, headers: {} });
    await loadPage();
  } catch (error) {
    setError(error);
  }
}

async function jobAction(jobId, payload) {
  try {
    await api(`/api/v1/me/jobs/${jobId}/actions`, { method: "POST", body: JSON.stringify(payload) });
    if (state.selectedJob && state.selectedJob.id === jobId) {
      state.selectedJob = await api(`/api/v1/me/jobs/${jobId}`);
    }
    await loadPage();
  } catch (error) {
    setError(error);
  }
}

async function openJob(jobId) {
  try {
    state.selectedJob = await api(`/api/v1/me/jobs/${jobId}`);
    state.error = "";
    render();
  } catch (error) {
    setError(error);
  }
}

function closeJob() {
  state.selectedJob = null;
  render();
}

function jobActions(job) {
  return `
    <div class="row" style="margin-top:8px" onclick="event.stopPropagation()">
      <button class="btn secondary" onclick='jobAction(${job.id}, {shortlisted: ${job.shortlisted ? "false" : "true"}})'>${job.shortlisted ? "Unshortlist" : "Shortlist"}</button>
      <button class="btn secondary" onclick="jobAction(${job.id}, {ignored: true})">Ignore</button>
      <button class="btn" onclick="createApplication(${job.id})">Track application</button>
      ${safeUrl(job.job_url) ? `<a class="btn secondary" href="${safeUrl(job.job_url)}" target="_blank" rel="noreferrer">Open posting</a>` : ""}
    </div>
  `;
}

function findJob(jobId) {
  if (state.selectedJob && state.selectedJob.id === jobId) return state.selectedJob;
  const recommended = (state.dashboard && state.dashboard.recommended_jobs) || [];
  return recommended.find((job) => job.id === jobId) || state.jobs.find((job) => job.id === jobId) || { id: jobId };
}

async function createApplication(jobId) {
  const job = findJob(jobId);
  try {
    await api("/api/v1/me/applications", {
      method: "POST",
      body: JSON.stringify({ job_id: job.id, status: "shortlisted" }),
    });
    state.selectedJob = null;
    state.page = "applications";
    await loadPage();
  } catch (error) {
    setError(error);
  }
}

async function createManualApplication(event) {
  event.preventDefault();
  const form = new FormData(event.target);
  try {
    await api("/api/v1/me/applications", {
      method: "POST",
      body: JSON.stringify({
        title: form.get("title"),
        company: form.get("company"),
        job_url: form.get("job_url"),
        status: "applied",
        notes: form.get("notes"),
        source: "manual",
      }),
    });
    event.target.reset();
    await loadPage();
  } catch (error) {
    setError(error);
  }
}

async function updateApplication(id, patch) {
  try {
    await api(`/api/v1/me/applications/${id}`, { method: "PATCH", body: JSON.stringify(patch) });
    await loadPage();
  } catch (error) {
    setError(error);
  }
}

function authView() {
  return `
    <div class="auth-wrap">
      <div class="card auth-card">
        <h1>Job Search</h1>
        <p class="muted">Register or log in with email and password.</p>
        ${state.error ? `<div class="error">${escapeHtml(state.error)}</div>` : ""}
        <form onsubmit="submitAuth(event, 'login')">
          <label>Email</label>
          <input name="email" type="email" required />
          <label>Password</label>
          <input name="password" type="password" minlength="8" required />
          <div class="row" style="margin-top:12px">
            <button class="btn" type="submit">Log in</button>
          </div>
        </form>
        <hr style="margin:20px 0" />
        <form onsubmit="submitAuth(event, 'register')">
          <h3>Create account</h3>
          <label>Full name</label>
          <input name="full_name" />
          <label>Email</label>
          <input name="email" type="email" required />
          <label>Password</label>
          <input name="password" type="password" minlength="8" required />
          <div class="row" style="margin-top:12px">
            <button class="btn secondary" type="submit">Register</button>
          </div>
        </form>
      </div>
    </div>
  `;
}

function layout(content) {
  const pages = [
    ["dashboard", "Dashboard"],
    ["jobs", "Jobs"],
    ["applications", "Applications"],
    ["profile", "Profile"],
  ];
  return `
    <div class="shell">
      <aside class="sidebar">
        <div class="brand">Job Search</div>
        <div class="nav">
          ${pages.map(([id, label]) => `<button class="${state.page === id ? "active" : ""}" onclick="nav('${id}')">${label}</button>`).join("")}
        </div>
        <p class="muted" style="margin-top:24px">${escapeHtml(state.user?.email || "")}</p>
        <button class="btn secondary" onclick="logout()">Log out</button>
      </aside>
      <main class="main">
        ${state.error ? `<div class="error">${escapeHtml(state.error)}</div>` : ""}
        ${content}
      </main>
    </div>
  `;
}

function dashboardView() {
  const d = state.dashboard || {};
  return layout(`
    <h1>Dashboard</h1>
    <div class="grid cols-3">
      <div class="card"><div class="muted">Discovered jobs</div><div class="stat">${d.jobs_discovered || 0}</div></div>
      <div class="card"><div class="muted">Highly matched</div><div class="stat">${d.highly_matched_jobs || 0}</div></div>
      <div class="card"><div class="muted">Applications</div><div class="stat">${d.applications_total || 0}</div></div>
    </div>
    <div class="card">
      <h2>Next actions</h2>
      ${(d.next_actions || []).map((item) => `<div>${escapeHtml(item)}</div>`).join("") || "<div class='muted'>No pending actions</div>"}
    </div>
    <div class="grid cols-2">
      <div class="card">
        <h2>Recommended jobs</h2>
        ${(d.recommended_jobs || []).map((job) => `
          <div class="job clickable" onclick="openJob(${job.id})">
            <div class="row" style="justify-content:space-between">
              <div>
                <strong>${escapeHtml(job.title || "Untitled")}</strong>
                <div class="muted">${escapeHtml(job.company || "")} · ${escapeHtml(job.location || "")}</div>
              </div>
              <div class="score">${job.match_score ?? "-"}</div>
            </div>
            <div class="muted">${escapeHtml(job.reason || "")}</div>
            ${jobActions(job)}
          </div>
        `).join("") || "<div class='muted'>No recommendations yet. Existing jobs will appear here once they are in the database.</div>"}
      </div>
      <div class="card">
        <h2>Pending follow-ups</h2>
        ${(d.pending_follow_ups || []).map((item) => `
          <div class="application">
            <strong>${escapeHtml(item.title)}</strong>
            <div class="muted">${escapeHtml(item.company || "")} · ${escapeHtml(item.follow_up_date || "")}</div>
          </div>
        `).join("") || "<div class='muted'>No follow-ups due</div>"}
      </div>
    </div>
  `);
}

function jobsView() {
  return layout(`
    <h1>Jobs</h1>
    <div class="card row">
      <input id="job-q" placeholder="Filter title or company" />
      <input id="job-location" placeholder="Filter location" />
      <button class="btn secondary" onclick="loadPage()">Filter</button>
    </div>
    <div class="card">
      ${state.jobs.map((job) => `
        <div class="job">
          <div class="row" style="justify-content:space-between">
            <div>
              <strong>${escapeHtml(job.title || "Untitled")}</strong>
              <div class="muted">${escapeHtml(job.company || "")} · ${escapeHtml(job.location || "")} · ${escapeHtml(job.site || "")}</div>
            </div>
            <div class="score">${escapeHtml(job.match_score ?? "-")}</div>
          </div>
          <div>${(job.matching_skills || []).map((skill) => `<span class="badge">${escapeHtml(skill)}</span>`).join("")}</div>
          <div class="muted">${escapeHtml(job.reason || "")}</div>
          ${jobActions(job)}
        </div>
      `).join("") || "<div class='muted'>No jobs in the database yet.</div>"}
    </div>
  `);
}

function applicationsView() {
  return layout(`
    <h1>Applications</h1>
    <form class="card grid cols-2" onsubmit="createManualApplication(event)">
      <div><label>Title</label><input name="title" required /></div>
      <div><label>Company</label><input name="company" /></div>
      <div><label>Job URL</label><input name="job_url" /></div>
      <div><label>Notes</label><input name="notes" /></div>
      <div><button class="btn" type="submit">Add external application</button></div>
    </form>
    <div class="card">
      ${state.applications.map((item) => `
        <div class="application">
          <strong>${escapeHtml(item.title)}</strong>
          <div class="muted">${escapeHtml(item.company || "")} · ${escapeHtml(item.status)}</div>
          <div class="row" style="margin-top:8px">
            <select onchange="updateApplication(${item.id}, {status: this.value})">
              ${STATUSES.map((status) => `<option value="${status}" ${status === item.status ? "selected" : ""}>${status}</option>`).join("")}
            </select>
            <input type="date" value="${escapeHtml(item.follow_up_date || "")}" onchange="updateApplication(${item.id}, {follow_up_date: this.value || null})" />
          </div>
          <textarea id="notes-${item.id}">${escapeHtml(item.notes || "")}</textarea>
          <div class="row" style="margin-top:8px">
            <button class="btn secondary" onclick="updateApplication(${item.id}, {notes: document.getElementById('notes-${item.id}').value})">Save notes</button>
          </div>
        </div>
      `).join("") || "<div class='muted'>No applications yet</div>"}
    </div>
  `);
}

function profileView() {
  const p = state.profile || {};
  const extracted = state.resume?.extracted_data || {};
  return layout(`
    <h1>Profile</h1>
    <form class="card grid cols-2" onsubmit="saveProfile(event)">
      <div><label>Full name</label><input name="full_name" value="${escapeHtml(p.full_name || "")}" /></div>
      <div><label>Location</label><input name="location" value="${escapeHtml(p.location || "")}" /></div>
      <div><label>Skills (comma separated)</label><input name="skills" value="${escapeHtml((p.skills || []).join(", "))}" /></div>
      <div><label>Preferred roles</label><input name="preferred_roles" value="${escapeHtml((p.preferred_roles || []).join(", "))}" /></div>
      <div><label>Experience years</label><input name="experience_years" type="number" step="0.5" value="${p.experience_years ?? ""}" /></div>
      <div><label>Notice period (days)</label><input name="notice_period_days" type="number" value="${p.notice_period_days ?? ""}" /></div>
      <div><label>Expected salary</label><input name="expected_salary" type="number" value="${p.expected_salary ?? ""}" /></div>
      <div><label>Current salary</label><input name="current_salary" type="number" value="${p.current_salary ?? ""}" /></div>
      <div>
        <label>Work mode</label>
        <select name="work_mode">
          ${["", "remote", "hybrid", "onsite"].map((mode) => `<option value="${mode}" ${p.work_mode === mode ? "selected" : ""}>${mode || "Any"}</option>`).join("")}
        </select>
      </div>
      <div>
        <label>Employment type</label>
        <select name="employment_type">
          ${["", "fulltime", "parttime", "contract", "internship"].map((mode) => `<option value="${mode}" ${p.employment_type === mode ? "selected" : ""}>${mode || "Any"}</option>`).join("")}
        </select>
      </div>
      <div><button class="btn" type="submit">Save profile</button></div>
    </form>
    <form class="card" onsubmit="uploadResume(event)">
      <h2>Resume</h2>
      <p class="muted">${state.resume ? `Current file: ${escapeHtml(state.resume.filename)}` : "Upload a PDF or DOCX resume."}</p>
      <input name="file" type="file" accept=".pdf,.docx" required />
      <div class="row" style="margin-top:12px"><button class="btn" type="submit">Upload and extract</button></div>
      ${state.resume ? `<p class="muted">Extracted skills: ${escapeHtml((extracted.skills || []).join(", ") || "none")}</p>` : ""}
    </form>
  `);
}

function jobDetailView() {
  const job = state.selectedJob || {};
  return layout(`
    <button class="btn secondary" onclick="closeJob()">Back</button>
    <h1 style="margin-top:16px">${escapeHtml(job.title || "Untitled")}</h1>
    <div class="muted">${escapeHtml(job.company || "")} · ${escapeHtml(job.location || "")} · ${escapeHtml(job.site || "")}</div>
    <div class="score" style="margin:12px 0">Match score ${job.match_score ?? "-"}</div>
    <div>${(job.matching_skills || []).map((skill) => `<span class="badge">${escapeHtml(skill)}</span>`).join("")}</div>
    <p class="muted">${escapeHtml(job.reason || "")}</p>
    ${jobActions(job)}
    <div class="card job-description">${escapeHtml(job.description || "No description available.")}</div>
  `);
}

function render() {
  const root = document.getElementById("app");
  if (!state.user) {
    root.innerHTML = authView();
    return;
  }
  if (state.selectedJob) root.innerHTML = jobDetailView();
  else if (state.page === "jobs") root.innerHTML = jobsView();
  else if (state.page === "applications") root.innerHTML = applicationsView();
  else if (state.page === "profile") root.innerHTML = profileView();
  else root.innerHTML = dashboardView();
}

bootstrap();
