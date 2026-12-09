/**
 * VitalTrack — Vue Progression & Volume musculaire (BALI-365)
 */

const strengthProgressState = {
  exercises: [],
  selectedExerciseId: null,
  days: 90,
  muscleDays: 7,
  sessions: [],
  exerciseChart: null,
  muscleChart: null,
};

async function apiProgressJson(url, options = {}) {
  const headers = { ...(options.headers || {}) };
  if (options.body && !headers['Content-Type']) {
    headers['Content-Type'] = 'application/json';
  }
  const res = await window.apiFetch(url, { ...options, headers });
  if (res && typeof res.json === 'function') {
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    return res.json();
  }
  return res;
}

function escapeHtml(val) {
  if (val === null || val === undefined) return '';
  return String(val)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

async function initStrengthProgression() {
  const panel = document.getElementById('strength-panel-progression');
  if (!panel) return;
  try {
    const [exData, sessData] = await Promise.all([
      apiProgressJson('/api/strength/exercises'),
      apiProgressJson('/api/strength/sessions?status=completed&limit=20'),
    ]);
    strengthProgressState.exercises = Array.isArray(exData) ? exData : (exData?.items || exData?.exercises || []);
    strengthProgressState.sessions = Array.isArray(sessData) ? sessData : (sessData?.items || sessData?.sessions || []);
    if (!strengthProgressState.selectedExerciseId && strengthProgressState.exercises.length > 0) {
      strengthProgressState.selectedExerciseId = strengthProgressState.exercises[0].id;
    }
    renderStrengthProgressionShell();
    await Promise.all([loadExerciseProgressChart(), loadMuscleVolumeChart()]);
  } catch (err) {
    console.error('[StrengthProgress] Erreur init:', err);
  }
}

function renderStrengthProgressionShell() {
  const panel = document.getElementById('strength-panel-progression');
  if (!panel) return;
  if (!panel.dataset.boundClick) {
    panel.addEventListener('click', (e) => {
      const btn = e.target.closest('[data-session-id]');
      if (btn) openStrengthSessionDetail(Number(btn.dataset.sessionId));
    });
    panel.dataset.boundClick = '1';
  }

  const exOptions = strengthProgressState.exercises.map((ex) => {
    const sel = String(ex.id) === String(strengthProgressState.selectedExerciseId) ? 'selected' : '';
    return `<option value="${escapeHtml(ex.id)}" ${sel}>${escapeHtml(ex.name)}</option>`;
  }).join('');

  const sessionsHtml = strengthProgressState.sessions.length
    ? strengthProgressState.sessions.map((s) => `
        <button type="button" data-session-id="${escapeHtml(s.id)}" class="w-full text-left rounded-xl bg-[#0D0D1A]/80 hover:bg-[#1E1E38] border border-white/5 p-3 flex items-center justify-between gap-3 transition">
          <div>
            <div class="text-sm font-semibold text-white">${escapeHtml(s.title || 'Séance')}</div>
            <div class="text-xs text-slate-400">${escapeHtml((s.started_at || '').slice(0, 10))} · ${escapeHtml(s.duration_minutes ?? s.duration_min ?? 0)} min · ${escapeHtml(Math.round(s.total_tonnage_kg || 0))} kg</div>
          </div>
          <span class="text-xs text-violet-400 font-medium">Détails →</span>
        </button>
      `).join('')
    : '<div class="text-xs text-slate-400">Aucune séance terminée pour le moment.</div>';

  panel.innerHTML = `
    <div class="grid grid-cols-1 lg:grid-cols-2 gap-6">
      <div class="rounded-2xl bg-[#14142B]/80 border border-white/10 p-4 space-y-4">
        <div class="flex flex-wrap items-center justify-between gap-2">
          <h3 class="text-base font-bold text-white">Progression par exercice</h3>
          <div class="flex items-center gap-2">
            <select id="progress-exercise-select" onchange="onProgressExerciseChange(this.value)" class="rounded-xl bg-[#0D0D1A] border border-white/10 px-2.5 py-1.5 text-xs text-white max-w-[180px]"></select>
            <select id="progress-days-select" onchange="onProgressDaysChange(this.value)" class="rounded-xl bg-[#0D0D1A] border border-white/10 px-2.5 py-1.5 text-xs text-white">
              <option value="30" ${strengthProgressState.days === 30 ? 'selected' : ''}>30j</option>
              <option value="90" ${strengthProgressState.days === 90 ? 'selected' : ''}>90j</option>
              <option value="365" ${strengthProgressState.days === 365 ? 'selected' : ''}>Tout</option>
            </select>
          </div>
        </div>
        <div class="h-64"><canvas id="strength-exercise-chart"></canvas></div>
      </div>

      <div class="rounded-2xl bg-[#14142B]/80 border border-white/10 p-4 space-y-4">
        <div class="flex items-center justify-between gap-2">
          <h3 class="text-base font-bold text-white">Volume par groupe musculaire</h3>
          <select onchange="onMuscleDaysChange(this.value)" class="rounded-xl bg-[#0D0D1A] border border-white/10 px-2.5 py-1.5 text-xs text-white">
            <option value="7" ${strengthProgressState.muscleDays === 7 ? 'selected' : ''}>7 jours</option>
            <option value="30" ${strengthProgressState.muscleDays === 30 ? 'selected' : ''}>30 jours</option>
          </select>
        </div>
        <div class="h-64"><canvas id="strength-muscle-chart"></canvas></div>
      </div>
    </div>

    <div class="rounded-2xl bg-[#14142B]/80 border border-white/10 p-4 space-y-3">
      <h3 class="text-base font-bold text-white">Historique des séances</h3>
      <div id="progress-sessions-list" class="space-y-2"></div>
    </div>
  `;
  const selEl = document.getElementById('progress-exercise-select');
  if (selEl) selEl.innerHTML = exOptions;
  const sessEl = document.getElementById('progress-sessions-list');
  if (sessEl) sessEl.innerHTML = sessionsHtml;
}

async function loadExerciseProgressChart() {
  const exId = strengthProgressState.selectedExerciseId;
  const canvas = document.getElementById('strength-exercise-chart');
  if (!exId || !canvas || typeof window.Chart === 'undefined') return;
  try {
    const data = await apiProgressJson(`/api/strength/exercises/${exId}/progress?days=${strengthProgressState.days}`);
    const history = (data?.history || []).slice().reverse();
    if (strengthProgressState.exerciseChart) strengthProgressState.exerciseChart.destroy();
    strengthProgressState.exerciseChart = new window.Chart(canvas.getContext('2d'), {
      type: 'line',
      data: {
        labels: history.map((h) => (h.date || '').slice(0, 10)),
        datasets: [
          { label: 'Charge max (kg)', data: history.map((h) => h.max_weight_kg), borderColor: '#8B5CF6', tension: 0.3 },
          { label: '1RM estimé (kg)', data: history.map((h) => h.estimated_1rm), borderColor: '#10B981', tension: 0.3 },
          { label: 'Tonnage (kg)', data: history.map((h) => h.tonnage_kg), borderColor: '#3B82F6', tension: 0.3, hidden: true },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { labels: { color: '#CBD5E1', font: { size: 11 } } } },
        scales: {
          x: { ticks: { color: '#94A3B8' }, grid: { color: 'rgba(255,255,255,0.05)' } },
          y: { ticks: { color: '#94A3B8' }, grid: { color: 'rgba(255,255,255,0.05)' } },
        },
      },
    });
  } catch (err) {
    console.warn('[StrengthProgress] Erreur chart exercice:', err);
  }
}

async function loadMuscleVolumeChart() {
  const canvas = document.getElementById('strength-muscle-chart');
  if (!canvas || typeof window.Chart === 'undefined') return;
  try {
    const data = await apiProgressJson(`/api/strength/stats/muscles?days=${strengthProgressState.muscleDays}`);
    const muscles = data?.muscles || [];
    if (strengthProgressState.muscleChart) strengthProgressState.muscleChart.destroy();
    strengthProgressState.muscleChart = new window.Chart(canvas.getContext('2d'), {
      type: 'bar',
      data: {
        labels: muscles.map((m) => m.muscle_group || m.muscle || 'Autre'),
        datasets: [
          { label: 'Séries effectives', data: muscles.map((m) => m.effective_sets || m.sets || 0), backgroundColor: '#7C3AED', borderRadius: 6 },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { display: false } },
        scales: {
          x: { ticks: { color: '#94A3B8' }, grid: { display: false } },
          y: { ticks: { color: '#94A3B8' }, grid: { color: 'rgba(255,255,255,0.05)' } },
        },
      },
    });
  } catch (err) {
    console.warn('[StrengthProgress] Erreur chart muscles:', err);
  }
}

function onProgressExerciseChange(exId) {
  strengthProgressState.selectedExerciseId = Number(exId);
  loadExerciseProgressChart();
}

function onProgressDaysChange(days) {
  strengthProgressState.days = Number(days) || 90;
  loadExerciseProgressChart();
}

function onMuscleDaysChange(days) {
  strengthProgressState.muscleDays = Number(days) || 7;
  loadMuscleVolumeChart();
}

async function openStrengthSessionDetail(sessionId) {
  try {
    const sess = await apiProgressJson(`/api/strength/sessions/${sessionId}`);
    const setsHtml = (sess.sets || []).map((s) => `
      <div class="flex items-center justify-between text-xs py-1.5 border-b border-white/5">
        <span class="text-slate-200 font-medium">${escapeHtml(s.exercise_name || `Ex #${s.exercise_id}`)} (Série ${escapeHtml(s.set_number)})</span>
        <span class="text-slate-400">${escapeHtml(s.actual_weight_kg ?? 0)} kg × ${escapeHtml(s.actual_reps ?? s.actual_duration_sec ?? 0)}</span>
      </div>
    `).join('');
    let modal = document.getElementById('strength-session-detail-modal');
    if (!modal) {
      modal = document.createElement('div');
      modal.id = 'strength-session-detail-modal';
      modal.className = 'fixed inset-0 z-50 flex items-center justify-center bg-black/70 backdrop-blur-sm p-4';
      document.body.appendChild(modal);
    }
    modal.classList.remove('hidden');
    modal.innerHTML = `
      <div class="w-full max-w-md rounded-2xl bg-[#14142B] border border-white/10 p-5 space-y-3 shadow-2xl max-h-[80vh] overflow-y-auto">
        <div class="flex items-center justify-between">
          <h4 class="text-base font-bold text-white">${escapeHtml(sess.title || 'Séance')}</h4>
          <button type="button" onclick="document.getElementById('strength-session-detail-modal').classList.add('hidden')" class="text-slate-400 hover:text-white">✕</button>
        </div>
        <div id="session-detail-sets" class="space-y-1"></div>
      </div>
    `;
    const setsEl = document.getElementById('session-detail-sets');
    if (setsEl) setsEl.innerHTML = setsHtml || '<div class="text-xs text-slate-400">Aucune série</div>';
  } catch (err) {
    console.error('[StrengthProgress] Erreur détail séance:', err);
  }
}

if (typeof window !== 'undefined') {
  window.initStrengthProgression = initStrengthProgression;
  window.onProgressExerciseChange = onProgressExerciseChange;
  window.onProgressDaysChange = onProgressDaysChange;
  window.onMuscleDaysChange = onMuscleDaysChange;
  window.openStrengthSessionDetail = openStrengthSessionDetail;
}
