const state = {
  sessionId: getOrCreateSessionId(),
  doctors: [],
  specialties: [],
  selectedSpecialty: "All",
};

function getOrCreateSessionId() {
  const key = "medibot_session_id";
  let sid = localStorage.getItem(key);
  if (!sid) {
    sid = "sess-" + Math.random().toString(36).slice(2, 10);
    localStorage.setItem(key, sid);
  }
  return sid;
}

function escapeHtml(text) {
  const div = document.createElement("div");
  div.textContent = text == null ? "" : String(text);
  return div.innerHTML;
}

function renderMarkdown(md) {
  const escaped = escapeHtml(md || "");
  const lines = escaped.split(/\r?\n/);
  const html = [];
  let inList = false;

  const formatInline = (line) =>
    line
      .replace(/`([^`]+)`/g, "<code>$1</code>")
      .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
      .replace(/\*([^*]+)\*/g, "<em>$1</em>")
      .replace(/_([^_]+)_/g, "<em>$1</em>");

  for (const rawLine of lines) {
    const line = rawLine.trim();
    if (line.startsWith("- ")) {
      if (!inList) {
        html.push("<ul>");
        inList = true;
      }
      html.push(`<li>${formatInline(line.slice(2))}</li>`);
      continue;
    }

    if (inList) {
      html.push("</ul>");
      inList = false;
    }

    if (!line) {
      continue;
    }
    if (line.startsWith("### ")) {
      html.push(`<h4>${formatInline(line.slice(4))}</h4>`);
    } else {
      html.push(`<p>${formatInline(line)}</p>`);
    }
  }

  if (inList) {
    html.push("</ul>");
  }
  return html.join("");
}

// Opening Page -> MediBot Logo Splash -> Target Section Flow
let splashTimer = null;

function openSectionWithLogoSplash(targetTab = "chat") {
  const introPage = document.getElementById("intro-page");
  const logoSplash = document.getElementById("logo-splash");
  const appShell = document.getElementById("app-shell");
  const barFill = logoSplash.querySelector(".splash-bar-fill");

  if (splashTimer) {
    clearTimeout(splashTimer);
  }

  introPage.hidden = true;
  logoSplash.hidden = false;

  // Restart progress bar animation cleanly every time it opens
  barFill.style.animation = "none";
  void barFill.offsetWidth;
  barFill.style.animation = "loadBar 1.35s ease-in-out forwards";

  splashTimer = setTimeout(() => {
    logoSplash.hidden = true;
    appShell.classList.remove("is-hidden");
    switchTab(targetTab);
    if (targetTab === "chat") {
      document.getElementById("chat-input").focus();
    }
    splashTimer = null;
  }, 1400);
}

function showIntroPage() {
  if (splashTimer) {
    clearTimeout(splashTimer);
    splashTimer = null;
  }
  document.getElementById("app-shell").classList.add("is-hidden");
  document.getElementById("logo-splash").hidden = true;
  document.getElementById("intro-page").hidden = false;
}

document.getElementById("launch-chatbot-btn").addEventListener("click", () => openSectionWithLogoSplash("chat"));
document.querySelectorAll(".intro-feat[data-open-tab]").forEach((card) => {
  card.addEventListener("click", () => openSectionWithLogoSplash(card.dataset.openTab));
});
document.getElementById("home-logo-btn").addEventListener("click", showIntroPage);
document.getElementById("sidebar-exit-btn").addEventListener("click", showIntroPage);
document.getElementById("chat-exit-btn").addEventListener("click", showIntroPage);

// Navigation Tabs
function switchTab(tabName) {
  document.querySelectorAll(".nav-btn").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.tab === tabName);
  });
  document.querySelectorAll(".tab-panel").forEach((panel) => {
    panel.classList.toggle("active", panel.id === `tab-${tabName}`);
  });
}

document.querySelectorAll(".nav-btn").forEach((btn) => {
  btn.addEventListener("click", () => switchTab(btn.dataset.tab));
});

// Health check
async function loadHealthStatus() {
  const pill = document.getElementById("ai-status-pill");
  try {
    const res = await fetch("/api/health");
    const data = await res.json();
    if (res.ok && data.status === "ok") {
      pill.textContent = "MediBot Online";
      pill.classList.remove("local");
    } else {
      pill.textContent = "Service Unavailable";
      pill.classList.add("local");
    }
  } catch {
    pill.textContent = "Offline";
    pill.classList.add("local");
  }
}

// Chat Logic
const chatMessagesEl = document.getElementById("chat-messages");
const chatInputEl = document.getElementById("chat-input");
const chatFormEl = document.getElementById("chat-form");

function appendChatMessage(role, text, options = {}) {
  const wrapper = document.createElement("div");
  wrapper.className = `msg ${role}${options.emergency ? " emergency" : ""}`;

  const body = document.createElement("div");
  body.className = "msg-body";
  body.innerHTML = role === "user" ? `<p>${escapeHtml(text)}</p>` : renderMarkdown(text);
  wrapper.appendChild(body);

  if (options.sources && options.sources.length) {
    const meta = document.createElement("div");
    meta.className = "msg-meta";
    options.sources.forEach((src) => {
      const tag = document.createElement("span");
      tag.className = "source-tag";
      tag.textContent = `PDF p.${src.page}: ${src.heading}`;
      meta.appendChild(tag);
    });
    wrapper.appendChild(meta);
  }

  if (options.suggestions && options.suggestions.length) {
    const row = document.createElement("div");
    row.className = "suggestion-row";
    options.suggestions.forEach((s) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "suggestion-btn";
      btn.textContent = s;
      btn.addEventListener("click", () => sendChatMessage(s));
      row.appendChild(btn);
    });
    wrapper.appendChild(row);
  }

  chatMessagesEl.appendChild(wrapper);
  chatMessagesEl.scrollTop = chatMessagesEl.scrollHeight;
  return wrapper;
}

async function loadChatHistory() {
  try {
    const res = await fetch(`/api/chat/history?session_id=${encodeURIComponent(state.sessionId)}`);
    const data = await res.json();
    chatMessagesEl.innerHTML = "";
    if (!data.messages || data.messages.length === 0) {
      appendChatMessage(
        "assistant",
        "Welcome to **MediBot**! Ask me about **hospital timings, doctors, insurance, lab reports**, or say **Book an appointment** to schedule a visit.",
        { suggestions: ["Book an appointment", "Show all doctors", "Visiting hours"] }
      );
      return;
    }
    data.messages.forEach((m) => appendChatMessage(m.role, m.message));
  } catch {
    appendChatMessage("assistant", "Hello! Ask MediBot how we can help you today.");
  }
}

async function sendChatMessage(text) {
  const trimmed = text.trim();
  if (!trimmed) return;

  appendChatMessage("user", trimmed);
  chatInputEl.value = "";

  const typingNode = appendChatMessage("assistant", "_Thinking..._");
  try {
    const res = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message: trimmed, session_id: state.sessionId }),
    });
    const data = await res.json();
    typingNode.remove();

    if (!res.ok) {
      appendChatMessage("assistant", data.error || "Something went wrong.");
      return;
    }

    appendChatMessage("assistant", data.reply, {
      emergency: data.emergency,
      sources: data.sources,
      suggestions: data.suggestions,
    });

    if (data.intent === "booking_confirmed" || data.intent === "appointment_cancel") {
      loadAppointments();
      refreshAvailableSlots();
    }
  } catch {
    typingNode.remove();
    appendChatMessage("assistant", "Unable to reach the MediBot server. Please ensure the backend is running.");
  }
}

chatFormEl.addEventListener("submit", (e) => {
  e.preventDefault();
  sendChatMessage(chatInputEl.value);
});

document.querySelectorAll(".chip[data-prompt]").forEach((chip) => {
  chip.addEventListener("click", () => sendChatMessage(chip.dataset.prompt));
});

document.getElementById("new-chat-btn").addEventListener("click", () => {
  state.sessionId = "sess-" + Math.random().toString(36).slice(2, 10);
  localStorage.setItem("medibot_session_id", state.sessionId);
  loadChatHistory();
});

// Doctors Directory
async function loadDoctors() {
  const res = await fetch("/api/doctors");
  const data = await res.json();
  state.doctors = data.doctors || [];
  state.specialties = ["All", ...(data.specialties || [])];
  renderSpecialtyFilters();
  renderDoctorsGrid();
  populateDoctorSelect();
}

function renderSpecialtyFilters() {
  const container = document.getElementById("specialty-filters");
  container.innerHTML = "";
  state.specialties.forEach((spec) => {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = `pill${state.selectedSpecialty === spec ? " active" : ""}`;
    btn.textContent = spec;
    btn.addEventListener("click", () => {
      state.selectedSpecialty = spec;
      renderSpecialtyFilters();
      renderDoctorsGrid();
    });
    container.appendChild(btn);
  });
}

function renderDoctorsGrid() {
  const grid = document.getElementById("doctors-grid");
  const q = document.getElementById("doctor-search").value.trim().toLowerCase();

  const filtered = state.doctors.filter((doc) => {
    const matchesSpec = state.selectedSpecialty === "All" || doc.specialty === state.selectedSpecialty;
    const matchesQuery =
      !q ||
      doc.name.toLowerCase().includes(q) ||
      doc.specialty.toLowerCase().includes(q) ||
      doc.department.toLowerCase().includes(q) ||
      doc.bio.toLowerCase().includes(q);
    return matchesSpec && matchesQuery;
  });

  if (filtered.length === 0) {
    grid.innerHTML = `<p class="muted">No doctors match your filter.</p>`;
    return;
  }

  grid.innerHTML = "";
  filtered.forEach((doc) => {
    const card = document.createElement("article");
    card.className = "doctor-card";
    card.innerHTML = `
      <div class="doctor-top">
        <div>
          <h3>${escapeHtml(doc.name)}</h3>
          <p class="muted small">${escapeHtml(doc.qualification)}</p>
        </div>
        <span class="badge">${escapeHtml(doc.specialty)}</span>
      </div>
      <p class="small">${escapeHtml(doc.bio)}</p>
      <div class="doctor-meta">
        <span><strong>Department:</strong> ${escapeHtml(doc.department)} (Room ${escapeHtml(doc.room_number)})</span>
        <span><strong>Experience:</strong> ${doc.experience_years} years | <strong>Fee:</strong> $${doc.consultation_fee}</span>
        <span><strong>Clinic Days:</strong> ${escapeHtml(doc.available_days.join(", "))}</span>
      </div>
      <button type="button" class="btn btn-primary">Book Appointment</button>
    `;
    card.querySelector("button").addEventListener("click", () => {
      document.getElementById("book-doctor").value = String(doc.id);
      switchTab("appointments");
      refreshAvailableSlots();
    });
    grid.appendChild(card);
  });
}

document.getElementById("doctor-search").addEventListener("input", renderDoctorsGrid);

// Appointments
function populateDoctorSelect() {
  const select = document.getElementById("book-doctor");
  select.innerHTML = "";
  state.doctors.forEach((doc) => {
    const opt = document.createElement("option");
    opt.value = String(doc.id);
    opt.textContent = `${doc.name} — ${doc.specialty} ($${doc.consultation_fee})`;
    select.appendChild(opt);
  });
  refreshAvailableSlots();
}

async function refreshAvailableSlots() {
  const doctorId = document.getElementById("book-doctor").value;
  const dateStr = document.getElementById("book-date").value;
  const picker = document.getElementById("slot-picker");
  const hiddenTime = document.getElementById("book-time");
  hiddenTime.value = "";

  if (!doctorId || !dateStr) {
    picker.innerHTML = `<p class="muted small">Select a doctor and date to view available slots.</p>`;
    return;
  }

  try {
    const res = await fetch(`/api/doctors/${encodeURIComponent(doctorId)}/slots?date=${encodeURIComponent(dateStr)}`);
    const data = await res.json();
    if (!res.ok) {
      picker.innerHTML = `<p class="muted small">${escapeHtml(data.error || "Unable to fetch slots.")}</p>`;
      return;
    }

    if (!data.works_on_date) {
      picker.innerHTML = `<p class="muted small">${escapeHtml(data.doctor_name)} is off on ${escapeHtml(data.weekday)}. Clinic days: ${escapeHtml(data.available_days.join(", "))}.</p>`;
      return;
    }

    if (!data.open_slots.length) {
      picker.innerHTML = `<p class="muted small">All slots are booked for ${escapeHtml(dateStr)}.</p>`;
      return;
    }

    picker.innerHTML = "";
    data.open_slots.forEach((slot) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "slot-btn";
      btn.textContent = slot;
      btn.addEventListener("click", () => {
        picker.querySelectorAll(".slot-btn").forEach((b) => b.classList.remove("selected"));
        btn.classList.add("selected");
        hiddenTime.value = slot;
      });
      picker.appendChild(btn);
    });
  } catch {
    picker.innerHTML = `<p class="muted small">Could not load slots.</p>`;
  }
}

document.getElementById("book-doctor").addEventListener("change", refreshAvailableSlots);
document.getElementById("book-date").addEventListener("change", refreshAvailableSlots);

document.getElementById("booking-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const feedback = document.getElementById("booking-feedback");
  feedback.hidden = true;

  const timeVal = document.getElementById("book-time").value;
  if (!timeVal) {
    feedback.className = "feedback err";
    feedback.textContent = "Please choose an available time slot.";
    feedback.hidden = false;
    return;
  }

  const payload = {
    doctor_id: Number(document.getElementById("book-doctor").value),
    appointment_date: document.getElementById("book-date").value,
    appointment_time: timeVal,
    patient_name: document.getElementById("book-name").value,
    patient_phone: document.getElementById("book-phone").value,
    patient_email: document.getElementById("book-email").value,
    reason: document.getElementById("book-reason").value,
  };

  try {
    const res = await fetch("/api/appointments", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await res.json();
    if (!res.ok) {
      feedback.className = "feedback err";
      feedback.textContent = data.error || "Booking failed.";
      feedback.hidden = false;
      return;
    }

    const appt = data.appointment;
    feedback.className = "feedback ok";
    feedback.innerHTML = `Confirmed! Booking Code: <strong>${escapeHtml(appt.booking_code)}</strong> — ${escapeHtml(appt.doctor_name)} on ${escapeHtml(appt.appointment_date)} at ${escapeHtml(appt.appointment_time)}.`;
    feedback.hidden = false;

    document.getElementById("book-reason").value = "";
    refreshAvailableSlots();
    loadAppointments();
  } catch {
    feedback.className = "feedback err";
    feedback.textContent = "Server error while booking appointment.";
    feedback.hidden = false;
  }
});

async function loadAppointments(query = "") {
  const listEl = document.getElementById("appointments-list");
  const trimmed = query.trim();
  const params = new URLSearchParams();
  if (trimmed.toUpperCase().startsWith("MED-")) {
    params.set("booking_code", trimmed.toUpperCase());
  } else if (trimmed) {
    params.set("phone", trimmed);
  }

  try {
    const res = await fetch(`/api/appointments?${params.toString()}`);
    const data = await res.json();
    const appts = data.appointments || [];

    if (!appts.length) {
      listEl.innerHTML = `<p class="muted small">No appointments found.</p>`;
      return;
    }

    listEl.innerHTML = "";
    appts.forEach((appt) => {
      const item = document.createElement("div");
      item.className = "appt-item";
      const statusClass = appt.status.toLowerCase();
      item.innerHTML = `
        <div>
          <div><strong>${escapeHtml(appt.booking_code)}</strong> <span class="badge ${statusClass}">${escapeHtml(appt.status)}</span></div>
          <div class="small"><strong>${escapeHtml(appt.doctor_name)}</strong> (${escapeHtml(appt.doctor_specialty)})</div>
          <div class="small muted">${escapeHtml(appt.appointment_date)} at ${escapeHtml(appt.appointment_time)} | Room ${escapeHtml(appt.room_number)}</div>
          <div class="small muted">Patient: ${escapeHtml(appt.patient_name)} (${escapeHtml(appt.patient_phone)})</div>
        </div>
        ${
          appt.status !== "Cancelled"
            ? `<button type="button" class="btn btn-danger">Cancel</button>`
            : ""
        }
      `;
      const cancelBtn = item.querySelector("button");
      if (cancelBtn) {
        cancelBtn.addEventListener("click", () => cancelAppointment(appt.booking_code));
      }
      listEl.appendChild(item);
    });
  } catch {
    listEl.innerHTML = `<p class="muted small">Could not load appointments.</p>`;
  }
}

async function cancelAppointment(code) {
  await fetch(`/api/appointments/${encodeURIComponent(code)}/cancel`, { method: "PATCH" });
  loadAppointments(document.getElementById("lookup-query").value);
  refreshAvailableSlots();
}

document.getElementById("lookup-form").addEventListener("submit", (e) => {
  e.preventDefault();
  loadAppointments(document.getElementById("lookup-query").value);
});

// Lab Report Explainer
document.getElementById("load-sample-report").addEventListener("click", () => {
  document.getElementById("report-text").value = [
    "Patient Lab Panel - MediCare Diagnostic Center",
    "Hemoglobin: 11.2 g/dL",
    "WBC: 7.4 K/uL",
    "Platelets: 245 K/uL",
    "Fasting Glucose: 114 mg/dL",
    "HbA1c: 6.1 %",
    "Total Cholesterol: 215 mg/dL",
    "LDL Cholesterol: 132 mg/dL",
    "HDL Cholesterol: 48 mg/dL",
    "Triglycerides: 140 mg/dL",
    "TSH: 2.1 mIU/L",
    "Creatinine: 0.9 mg/dL",
  ].join("\n");
});

document.getElementById("report-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const resultsEl = document.getElementById("report-results");
  const fileInput = document.getElementById("report-file");
  const textVal = document.getElementById("report-text").value.trim();

  if (!textVal && (!fileInput.files || !fileInput.files.length)) {
    resultsEl.innerHTML = `<p class="feedback err">Please upload a PDF/TXT file or paste report text first.</p>`;
    return;
  }

  resultsEl.innerHTML = `<p class="muted">Analyzing lab report...</p>`;

  try {
    let res;
    if (fileInput.files && fileInput.files.length) {
      const formData = new FormData();
      formData.append("file", fileInput.files[0]);
      formData.append("report_text", textVal);
      res = await fetch("/api/report/analyze", { method: "POST", body: formData });
    } else {
      res = await fetch("/api/report/analyze", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ report_text: textVal }),
      });
    }

    const data = await res.json();
    if (!res.ok) {
      resultsEl.innerHTML = `<p class="feedback err">${escapeHtml(data.error || "Analysis failed.")}</p>`;
      return;
    }

    let html = "";
    if (data.findings && data.findings.length) {
      html += `
        <table class="findings-table">
          <thead>
            <tr><th>Marker</th><th>Result</th><th>Reference</th><th>Status</th></tr>
          </thead>
          <tbody>
            ${data.findings
              .map(
                (f) => `
              <tr>
                <td><strong>${escapeHtml(f.test)}</strong></td>
                <td>${escapeHtml(f.value)} ${escapeHtml(f.unit)}</td>
                <td>${escapeHtml(f.reference)}</td>
                <td><span class="badge ${f.status.toLowerCase()}">${escapeHtml(f.status)}</span></td>
              </tr>`
              )
              .join("")}
          </tbody>
        </table>
      `;
    }
    html += `<div class="msg-body">${renderMarkdown(data.summary)}</div>`;
    resultsEl.innerHTML = html;
  } catch {
    resultsEl.innerHTML = `<p class="feedback err">Server error while analyzing report.</p>`;
  }
});

// Bootstrap on page load
(function init() {
  const today = new Date().toISOString().split("T")[0];
  document.getElementById("book-date").value = today;
  document.getElementById("book-date").min = today;

  loadHealthStatus();
  loadChatHistory();
  loadDoctors();
  loadAppointments();
})();
