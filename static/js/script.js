/* =============================================================================
   IRONLOG front-end
   Handles: view navigation, API calls to the Flask backend, chart rendering,
   goal dial drawing, and polling the simulated IoT wearable feed.
   ============================================================================= */

const API = {
  exercises: "/api/exercises",
  workouts: "/api/workouts",
  measurements: "/api/measurements",
  goals: "/api/goals",
  iotLatest: "/api/iot/latest",
  iotHistory: "/api/iot/history",
  dashboard: "/api/dashboard",
};

let EXERCISE_PRESETS = {};
let hrChart, weightChart, caloriesChart, categoryChart;
const hrHistory = [];

// ---------------------------------------------------------------------------
// Navigation
// ---------------------------------------------------------------------------
function setView(view) {
  document.querySelectorAll(".nav-item").forEach((b) => b.classList.toggle("active", b.dataset.view === view));
  document.querySelectorAll(".view").forEach((v) => v.classList.toggle("active", v.id === `view-${view}`));
}

document.querySelectorAll(".nav-item").forEach((btn) => {
  btn.addEventListener("click", () => setView(btn.dataset.view));
});
document.querySelectorAll("[data-goto]").forEach((btn) => {
  btn.addEventListener("click", () => setView(btn.dataset.goto));
});

// ---------------------------------------------------------------------------
// Header date / greeting
// ---------------------------------------------------------------------------
function renderHeader() {
  const now = new Date();
  document.getElementById("dateLabel").textContent = now.toLocaleDateString(undefined, {
    weekday: "long", year: "numeric", month: "long", day: "numeric",
  });
  const hour = now.getHours();
  const greeting = hour < 12 ? "Good morning. Let's move." : hour < 18 ? "Good afternoon. Keep the streak alive." : "Good evening. Finish strong.";
  document.getElementById("greeting").textContent = greeting;
}

// ---------------------------------------------------------------------------
// Exercises + workout form
// ---------------------------------------------------------------------------
async function loadExercises() {
  const res = await fetch(API.exercises);
  EXERCISE_PRESETS = await res.json();
  const select = document.getElementById("exerciseSelect");
  select.innerHTML = Object.keys(EXERCISE_PRESETS)
    .map((name) => `<option value="${name}">${name} (${EXERCISE_PRESETS[name].category})</option>`)
    .join("");
  updateEstimatedCalories();
}

function updateEstimatedCalories() {
  const name = document.getElementById("exerciseSelect").value;
  const preset = EXERCISE_PRESETS[name];
  if (!preset) return;
  const sets = parseFloat(document.getElementById("workoutSets").value) || 0;
  const reps = parseFloat(document.getElementById("workoutReps").value) || 0;
  const duration = parseFloat(document.getElementById("workoutDuration").value) || 0;
  const effectiveMin = duration > 0 ? duration : (sets * reps * 40) / 60;
  const bodyWeight = 70; // client-side estimate only; server uses latest logged weight
  const kcal = Math.round(preset.met * bodyWeight * (effectiveMin / 60) * 10) / 10;
  document.getElementById("estCalories").textContent = `${kcal} kcal (approx.)`;
}

["exerciseSelect", "workoutSets", "workoutReps", "workoutDuration"].forEach((id) => {
  document.getElementById(id).addEventListener("input", updateEstimatedCalories);
});

document.getElementById("workoutForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const payload = {
    exercise_name: document.getElementById("exerciseSelect").value,
    date: document.getElementById("workoutDate").value,
    sets: document.getElementById("workoutSets").value,
    reps: document.getElementById("workoutReps").value,
    weight_kg: document.getElementById("workoutWeight").value,
    duration_min: document.getElementById("workoutDuration").value,
    notes: document.getElementById("workoutNotes").value,
  };
  await fetch(API.workouts, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  document.getElementById("workoutForm").reset();
  document.getElementById("workoutDate").value = todayStr();
  updateEstimatedCalories();
  await Promise.all([loadWorkouts(), loadDashboard(), loadGoals()]);
});

async function loadWorkouts() {
  const res = await fetch(API.workouts);
  const workouts = await res.json();

  const recentBody = document.querySelector("#recentWorkoutsTable tbody");
  recentBody.innerHTML = workouts.slice(0, 6).map(rowHtmlRecent).join("") ||
    `<tr><td colspan="6" class="empty-state">No workouts logged yet.</td></tr>`;

  const fullBody = document.querySelector("#fullWorkoutsTable tbody");
  fullBody.innerHTML = workouts.map(rowHtmlFull).join("") ||
    `<tr><td colspan="8" class="empty-state">No workouts logged yet.</td></tr>`;

  fullBody.querySelectorAll(".row-delete").forEach((btn) => {
    btn.addEventListener("click", async () => {
      await fetch(`${API.workouts}/${btn.dataset.id}`, { method: "DELETE" });
      await Promise.all([loadWorkouts(), loadDashboard(), loadGoals()]);
    });
  });

  renderCategoryChart(workouts);
  renderCaloriesChart(workouts);
}

function rowHtmlRecent(w) {
  return `<tr>
    <td>${w.date}</td><td>${w.exercise_name}</td><td>${w.category || ""}</td>
    <td>${w.sets || 0} × ${w.reps || 0}</td><td>${w.weight_kg || 0} kg</td>
    <td>${w.calories_burned || 0} kcal</td>
  </tr>`;
}
function rowHtmlFull(w) {
  return `<tr>
    <td>${w.date}</td><td>${w.exercise_name}</td><td>${w.category || ""}</td>
    <td>${w.sets || 0} × ${w.reps || 0}</td><td>${w.weight_kg || 0} kg</td>
    <td>${Math.round(w.duration_min || 0)} min</td><td>${w.calories_burned || 0} kcal</td>
    <td><button class="row-delete" data-id="${w.id}">✕</button></td>
  </tr>`;
}

// ---------------------------------------------------------------------------
// Measurements
// ---------------------------------------------------------------------------
document.getElementById("measurementForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const payload = {
    date: document.getElementById("measureDate").value,
    weight_kg: document.getElementById("measureWeight").value,
    body_fat_pct: document.getElementById("measureBodyFat").value,
    chest_cm: document.getElementById("measureChest").value,
    waist_cm: document.getElementById("measureWaist").value,
    hips_cm: document.getElementById("measureHips").value,
    arms_cm: document.getElementById("measureArms").value,
    thighs_cm: document.getElementById("measureThighs").value,
  };
  await fetch(API.measurements, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  document.getElementById("measurementForm").reset();
  document.getElementById("measureDate").value = todayStr();
  await Promise.all([loadMeasurements(), loadDashboard()]);
});

async function loadMeasurements() {
  const res = await fetch(API.measurements);
  const rows = await res.json();
  const body = document.querySelector("#measurementsTable tbody");
  body.innerHTML = rows.slice().reverse().map((m) => `
    <tr>
      <td>${m.date}</td><td>${fmt(m.weight_kg)} kg</td><td>${fmt(m.body_fat_pct)}%</td>
      <td>${fmt(m.chest_cm)}</td><td>${fmt(m.waist_cm)}</td><td>${fmt(m.hips_cm)}</td>
      <td>${fmt(m.arms_cm)}</td><td>${fmt(m.thighs_cm)}</td>
    </tr>`).join("") || `<tr><td colspan="8" class="empty-state">No measurements logged yet.</td></tr>`;

  renderWeightChart(rows);
}
function fmt(v) { return v === null || v === undefined || v === "" ? "—" : v; }

// ---------------------------------------------------------------------------
// Goals
// ---------------------------------------------------------------------------
document.getElementById("goalForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const payload = {
    goal_type: document.getElementById("goalType").value,
    label: document.getElementById("goalLabel").value,
    target_value: document.getElementById("goalTarget").value,
    unit: document.getElementById("goalUnit").value,
    deadline: document.getElementById("goalDeadline").value || null,
  };
  await fetch(API.goals, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  document.getElementById("goalForm").reset();
  await loadGoals();
});

async function loadGoals() {
  const res = await fetch(API.goals);
  const goals = await res.json();

  const list = document.getElementById("goalsList");
  list.innerHTML = goals.map((g) => {
    const current = g.current_value || 0;
    const pct = g.target_value ? Math.min(100, Math.round((current / g.target_value) * 100)) : 0;
    return `<div class="goal-row">
      <div class="goal-row-main">
        <span class="goal-row-label">${g.label}</span>
        <span class="goal-row-sub">${current} / ${g.target_value} ${g.unit || ""}</span>
      </div>
      <div class="goal-bar-wrap"><div class="goal-bar-fill" style="width:${pct}%"></div></div>
      <button class="row-delete" data-id="${g.id}" title="Delete goal">✕</button>
    </div>`;
  }).join("") || `<p class="empty-state">No goals yet. Add one on the left.</p>`;

  list.querySelectorAll(".row-delete").forEach((btn) => {
    btn.addEventListener("click", async () => {
      await fetch(`${API.goals}/${btn.dataset.id}`, { method: "DELETE" });
      await loadGoals();
    });
  });

  renderGoalDials(goals);
}

function renderGoalDials(goals) {
  const wrap = document.getElementById("goalDials");
  if (!goals.length) {
    wrap.innerHTML = `<p class="empty-state">No goals yet. Set one from the Goals tab to see it tracked here.</p>`;
    return;
  }
  const colors = ["var(--orange)", "var(--blue)", "var(--lime)", "var(--crimson)"];
  wrap.innerHTML = goals.slice(0, 4).map((g, i) => {
    const current = g.current_value || 0;
    const pct = g.target_value ? Math.min(1, current / g.target_value) : 0;
    const r = 46, c = 2 * Math.PI * r;
    const offset = c * (1 - pct);
    return `<div class="dial">
      <svg width="110" height="110" viewBox="0 0 110 110">
        <circle class="dial-track" cx="55" cy="55" r="${r}"></circle>
        <circle class="dial-fill" cx="55" cy="55" r="${r}" stroke="${colors[i % colors.length]}"
          stroke-dasharray="${c}" stroke-dashoffset="${offset}"></circle>
      </svg>
      <span class="dial-center" style="margin-top:-72px;">${Math.round(pct * 100)}%</span>
      <span class="dial-label">${g.label}</span>
    </div>`;
  }).join("");
}

// ---------------------------------------------------------------------------
// Dashboard summary + scoreboard
// ---------------------------------------------------------------------------
async function loadDashboard() {
  const res = await fetch(API.dashboard);
  const d = await res.json();
  document.getElementById("statCalories").textContent = d.today_calories;
  document.getElementById("todayCaloriesChip").textContent = `${d.today_calories} kcal`;
  document.getElementById("statSets").textContent = d.today_sets;
  document.getElementById("statWeekWorkouts").textContent = d.week_workouts;
  document.getElementById("statSteps").textContent = d.today_steps;
  if (d.latest_iot && d.latest_iot.heart_rate) {
    document.getElementById("statHeartRate").textContent = d.latest_iot.heart_rate;
  }
}

// ---------------------------------------------------------------------------
// IoT polling (reads what iot/iot_simulator.py has been posting)
// ---------------------------------------------------------------------------
async function pollIot() {
  try {
    const res = await fetch(API.iotLatest);
    const reading = await res.json();
    if (reading && reading.heart_rate) {
      document.getElementById("iotHrLabel").textContent = `${reading.heart_rate} bpm`;
      document.getElementById("iotHrBig").innerHTML = `${reading.heart_rate} <small>bpm</small>`;
      document.getElementById("statHeartRate").textContent = reading.heart_rate;
      document.getElementById("deviceStatus").textContent = `connected · ${reading.device_id || "band"}`;
      document.getElementById("feedBadge").textContent = "live";
    }
    if (reading && reading.steps !== undefined && reading.steps !== null) {
      document.getElementById("iotStepsBig").innerHTML = `${reading.steps} <small>steps</small>`;
    }
  } catch (err) {
    document.getElementById("deviceStatus").textContent = "offline";
  }

  try {
    const histRes = await fetch(API.iotHistory);
    const hist = await histRes.json();
    if (hist.length) {
      renderHrChart(hist.map((r) => r.heart_rate || 0));
    }
  } catch (err) { /* ignore */ }
}

// ---------------------------------------------------------------------------
// Charts (Chart.js) — themed to match the app palette
// ---------------------------------------------------------------------------
const chartTheme = {
  grid: "#333843",
  text: "#9195a0",
};

function renderHrChart(values) {
  const ctx = document.getElementById("hrChart");
  const labels = values.map((_, i) => i);
  if (!hrChart) {
    hrChart = new Chart(ctx, {
      type: "line",
      data: { labels, datasets: [{ data: values, borderColor: "#4cc9f0", backgroundColor: "#4cc9f022", fill: true, tension: 0.35, pointRadius: 0, borderWidth: 2 }] },
      options: baseChartOptions(false),
    });
  } else {
    hrChart.data.labels = labels;
    hrChart.data.datasets[0].data = values;
    hrChart.update();
  }
}

function renderWeightChart(rows) {
  const ctx = document.getElementById("weightChart");
  const labels = rows.map((r) => r.date);
  const values = rows.map((r) => r.weight_kg);
  if (weightChart) weightChart.destroy();
  weightChart = new Chart(ctx, {
    type: "line",
    data: { labels, datasets: [{ label: "Weight (kg)", data: values, borderColor: "#ff6b35", backgroundColor: "#ff6b3522", fill: true, tension: 0.3, pointBackgroundColor: "#ff6b35" }] },
    options: baseChartOptions(true),
  });
}

function renderCaloriesChart(workouts) {
  const days = [...Array(14)].map((_, i) => {
    const d = new Date(); d.setDate(d.getDate() - (13 - i));
    return d.toISOString().slice(0, 10);
  });
  const totals = days.map((day) => workouts.filter((w) => w.date === day).reduce((s, w) => s + (w.calories_burned || 0), 0));
  const ctx = document.getElementById("caloriesChart");
  if (caloriesChart) caloriesChart.destroy();
  caloriesChart = new Chart(ctx, {
    type: "bar",
    data: { labels: days.map((d) => d.slice(5)), datasets: [{ label: "kcal", data: totals, backgroundColor: "#ff6b35" }] },
    options: baseChartOptions(true),
  });
}

function renderCategoryChart(workouts) {
  const counts = {};
  workouts.forEach((w) => { counts[w.category || "Other"] = (counts[w.category || "Other"] || 0) + 1; });
  const ctx = document.getElementById("categoryChart");
  if (categoryChart) categoryChart.destroy();
  categoryChart = new Chart(ctx, {
    type: "doughnut",
    data: {
      labels: Object.keys(counts),
      datasets: [{ data: Object.values(counts), backgroundColor: ["#ff6b35", "#4cc9f0", "#b9e937", "#e63950", "#9195a0", "#7c5cff", "#f0a04c"] }],
    },
    options: { plugins: { legend: { position: "bottom", labels: { color: chartTheme.text, boxWidth: 10, font: { size: 11 } } } } },
  });
}

function baseChartOptions(showGrid) {
  return {
    responsive: true,
    plugins: { legend: { display: false } },
    scales: {
      x: { grid: { display: false }, ticks: { color: chartTheme.text, font: { size: 10 } } },
      y: { grid: { color: showGrid ? chartTheme.grid : "transparent" }, ticks: { color: chartTheme.text, font: { size: 10 } } },
    },
  };
}

// ---------------------------------------------------------------------------
// Helpers + init
// ---------------------------------------------------------------------------
function todayStr() { return new Date().toISOString().slice(0, 10); }

async function init() {
  renderHeader();
  document.getElementById("workoutDate").value = todayStr();
  document.getElementById("measureDate").value = todayStr();

  await loadExercises();
  await Promise.all([loadWorkouts(), loadMeasurements(), loadGoals(), loadDashboard()]);

  pollIot();
  setInterval(pollIot, 4000);
  setInterval(loadDashboard, 15000);
}

init();
