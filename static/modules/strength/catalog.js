// static/modules/strength/catalog.js - Catalogue d'exercices Musculation (Nuit Indigo)

const STRENGTH_MUSCLE_GROUPS = [
  'Tous',
  'Quadriceps',
  'Fessiers',
  'Pectoraux',
  'Dos',
  'Ischio-jambiers',
  'Épaules',
  'Biceps',
  'Triceps',
  'Avant-bras',
  'Abdos/Gainage',
];

const STRENGTH_EXERCISE_MUSCLES = [
  'Quadriceps',
  'Fessiers',
  'Ischio-jambiers',
  'Mollets',
  'Pectoraux',
  'Grand dorsal',
  'Dos / Rhomboïdes',
  'Épaules',
  'Biceps',
  'Triceps',
  'Avant-bras',
  'Mains / Doigts',
  'Abdos / Gainage',
  'Lombaires',
  'Trapèzes',
  'Full Body',
];

const strengthCatalogState = {
  exercises: [],
  search: '',
  muscleFilter: 'Tous',
  editingId: null,
  selectedMuscles: [],
};

function escapeHtml(val) {
  if (val === null || val === undefined) return '';
  return String(val)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

function parseMuscleList(raw) {
  if (!raw) return [];
  if (Array.isArray(raw)) return raw.map((m) => String(m).trim()).filter(Boolean);
  if (typeof raw === 'string') {
    const trimmed = raw.trim();
    if (!trimmed) return [];
    if (trimmed.startsWith('[')) {
      try {
        const parsed = JSON.parse(trimmed);
        if (Array.isArray(parsed)) return parsed.map((m) => String(m).trim()).filter(Boolean);
      } catch (_) {}
    }
    return trimmed.split(',').map((m) => m.trim()).filter(Boolean);
  }
  return [];
}

function formatMetricBadge(ex) {
  if (ex.metric_type === 'duration_sec' || ex.metric_type === 'duration') return 'gainage (s)';
  if (ex.metric_type === 'reps_per_side' || ex.load_mode === 'unilateral') return 'unilatéral /bras';
  if (ex.load_mode === 'per_hand_kg' || ex.load_mode === 'per_hand') return 'kg/main';
  if (ex.load_mode === 'bodyweight') return 'poids du corps';
  return 'kg total';
}

function formatDefaultPrescription(ex) {
  const sets = ex.default_sets || 3;
  if (ex.metric_type === 'duration_sec' || ex.metric_type === 'duration') {
    const dMin = ex.default_duration_sec_min ?? ex.default_duration_min ?? 30;
    const dMax = ex.default_duration_sec_max ?? ex.default_duration_max ?? dMin;
    const range = dMin === dMax ? `${dMin}s` : `${dMin}-${dMax}s`;
    return `${sets} × ${range}`;
  }
  const rMin = ex.default_reps_min || 8;
  const rMax = ex.default_reps_max || 12;
  const range = rMin === rMax ? `${rMin}` : `${rMin}-${rMax}`;
  return `${sets} × ${range} reps`;
}

function filterStrengthExercises(exercises, search, muscleFilter) {
  const q = (search || '').trim().toLowerCase();
  const mf = (muscleFilter || 'Tous').toLowerCase();
  return (exercises || []).filter((ex) => {
    const primary = parseMuscleList(ex.muscle_groups_primary ?? ex.primary_muscles);
    const secondary = parseMuscleList(ex.muscle_groups_secondary ?? ex.secondary_muscles);
    const allMuscles = [...primary, ...secondary].map((m) => String(m).toLowerCase());
    if (mf !== 'tous' && !allMuscles.some((m) => m.includes(mf) || mf.includes(m))) {
      return false;
    }
    if (!q) return true;
    const haystack = [ex.name, ex.equipment, ex.cues, ...allMuscles].filter(Boolean).join(' ').toLowerCase();
    return haystack.includes(q);
  });
}

async function apiCatalogJson(url, options = {}) {
  const headers = { ...(options.headers || {}) };
  if (options.body && !headers['Content-Type']) headers['Content-Type'] = 'application/json';
  const res = await window.apiFetch(url, { ...options, headers });
  if (res && typeof res.json === 'function') {
    if (!res.ok) {
      const errData = await res.json().catch(() => null);
      const detail = errData?.detail;
      const msg = Array.isArray(detail)
        ? detail.map((d) => d?.msg || JSON.stringify(d)).join(', ')
        : (detail || errData?.message || `HTTP ${res.status}`);
      throw new Error(msg);
    }
    return res.json();
  }
  return res;
}

async function loadStrengthCatalog() {
  try {
    const data = await apiCatalogJson('/api/strength/exercises');
    strengthCatalogState.exercises = Array.isArray(data) ? data : (data?.items || data?.exercises || []);
  } catch (err) {
    console.error('[StrengthCatalog] Erreur chargement exercices:', err);
    strengthCatalogState.exercises = [];
  }
  renderStrengthCatalog();
  return strengthCatalogState.exercises;
}

function setStrengthCatalogSearch(val) {
  strengthCatalogState.search = val || '';
  renderStrengthCatalog();
}

function setStrengthCatalogMuscle(group) {
  strengthCatalogState.muscleFilter = group || 'Tous';
  renderStrengthCatalog();
}

function renderStrengthCatalog() {
  const container = document.getElementById('strength-panel-catalog');
  if (!container) return;

  const filtered = filterStrengthExercises(
    strengthCatalogState.exercises,
    strengthCatalogState.search,
    strengthCatalogState.muscleFilter
  );

  const chipsHtml = STRENGTH_MUSCLE_GROUPS.map((g) => {
    const active = strengthCatalogState.muscleFilter === g;
    const cls = active
      ? 'bg-gradient-to-r from-[#7C3AED] to-[#2563FF] text-white border-transparent shadow-sm'
      : 'bg-[#1E1E38] text-slate-300 border-[#25254A] hover:border-violet-500/50';
    return `<button type="button" onclick="setStrengthCatalogMuscle('${escapeHtml(g)}')" class="px-3 py-1.5 rounded-full text-xs font-medium border transition-all ${cls}">${escapeHtml(g)}</button>`;
  }).join('');

  const cardsHtml = filtered.length
    ? filtered.map((ex) => {
        const mergedMuscles = Array.from(new Set([
          ...parseMuscleList(ex.muscle_groups_primary ?? ex.primary_muscles),
          ...parseMuscleList(ex.muscle_groups_secondary ?? ex.secondary_muscles),
        ]));
        const musclesHtml = mergedMuscles.map((m) =>
          `<span class="px-2 py-0.5 rounded-md text-[11px] font-medium bg-violet-500/20 text-violet-200 border border-violet-500/30">${escapeHtml(m)}</span>`
        ).join('');
        const isCustom = ex.is_public !== undefined ? !ex.is_public : Boolean(ex.is_custom || !ex.is_system);
        const customActions = isCustom
          ? `<button type="button" onclick="openStrengthExerciseModal('${escapeHtml(ex.id)}')" class="p-1.5 rounded-lg text-slate-400 hover:text-white hover:bg-[#26264A]" title="Modifier"><i data-lucide="pencil" class="w-3.5 h-3.5"></i></button>
             <button type="button" onclick="deleteStrengthExercise('${escapeHtml(ex.id)}')" class="p-1.5 rounded-lg text-slate-400 hover:text-rose-400 hover:bg-rose-500/10" title="Supprimer"><i data-lucide="trash-2" class="w-3.5 h-3.5"></i></button>`
          : '';
        const weightTxt = ex.default_weight_kg != null ? `${escapeHtml(ex.default_weight_kg)} kg` : 'PDC';
        const restTxt = `${escapeHtml(ex.default_rest_sec ?? 90)}s repos`;

        return `
          <article class="bg-[#14142B] border border-[#25254A] hover:border-violet-500/40 rounded-2xl p-4 flex flex-col justify-between gap-3 transition-all">
            <div class="space-y-2.5">
              <div class="flex items-start justify-between gap-2">
                <h3 class="text-sm font-semibold text-slate-100 leading-snug">${escapeHtml(ex.name)}</h3>
                <span class="shrink-0 px-2 py-0.5 rounded-full text-[10px] font-semibold bg-cyan-500/15 text-cyan-300 border border-cyan-500/30">${escapeHtml(formatMetricBadge(ex))}</span>
              </div>
              <div class="flex flex-wrap gap-1.5">${musclesHtml}</div>
              <div class="text-xs text-slate-300 flex flex-wrap items-center gap-x-3 gap-y-1">
                <span>${escapeHtml(formatDefaultPrescription(ex))}</span>
                <span class="text-slate-500">•</span>
                <span>${weightTxt}</span>
                <span class="text-slate-500">•</span>
                <span>${restTxt}</span>
              </div>
              ${ex.cues ? `<p class="text-xs text-slate-400 line-clamp-2">${escapeHtml(ex.cues)}</p>` : ''}
            </div>
            <div class="flex items-center justify-between pt-2 border-t border-[#25254A]">
              <button type="button" onclick="quickAddExerciseToRoutine('${escapeHtml(ex.id)}')" class="px-2.5 py-1.5 rounded-lg text-xs font-medium bg-violet-600/20 hover:bg-violet-600/35 text-violet-200 border border-violet-500/30 flex items-center gap-1.5 transition-all">
                <i data-lucide="plus" class="w-3.5 h-3.5"></i>
                <span>Ajouter à une routine</span>
              </button>
              <div class="flex items-center gap-1">${customActions}</div>
            </div>
          </article>
        `;
      }).join('')
    : `<div class="col-span-full bg-[#14142B] border border-[#25254A] rounded-2xl p-8 text-center text-slate-400 text-sm">Aucun exercice trouvé pour ces critères.</div>`;

  container.innerHTML = `
    <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
      <div class="relative flex-1 max-w-md">
        <i data-lucide="search" class="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2 pointer-events-none"></i>
        <input type="search" id="strength-catalog-search" value="${escapeHtml(strengthCatalogState.search)}" oninput="setStrengthCatalogSearch(this.value)" placeholder="Rechercher un exercice, muscle, équipement..." class="w-full pl-10 pr-4 py-2.5 rounded-xl bg-[#1E1E38] border border-[#25254A] focus:border-[#7C3AED] text-sm text-slate-100 placeholder-slate-500 outline-none" />
      </div>
      <button type="button" onclick="openStrengthExerciseModal(null)" class="px-4 py-2.5 rounded-xl text-xs font-semibold bg-gradient-to-r from-[#7C3AED] to-[#2563FF] text-white shadow-sm hover:opacity-95 flex items-center justify-center gap-2 transition-all">
        <i data-lucide="plus-circle" class="w-4 h-4"></i>
        <span>Nouvel exercice</span>
      </button>
    </div>
    <div id="strength-catalog-chips" class="flex flex-wrap gap-2"></div>
    <div id="strength-catalog-grid" class="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4"></div>
    <div id="strength-exercise-modal-root"></div>
  `;
  const chipsEl = document.getElementById('strength-catalog-chips');
  if (chipsEl) chipsEl.innerHTML = chipsHtml;
  const gridEl = document.getElementById('strength-catalog-grid');
  if (gridEl) gridEl.innerHTML = cardsHtml;

  if (window.lucide && window.lucide.createIcons) {
    try { window.lucide.createIcons(); } catch (_) {}
  }
}

function openStrengthExerciseModal(exerciseId) {
  strengthCatalogState.editingId = exerciseId || null;
  const ex = exerciseId ? strengthCatalogState.exercises.find((e) => String(e.id) === String(exerciseId)) : null;
  const root = document.getElementById('strength-exercise-modal-root');
  if (!root) return;

  const isDuration = ex?.metric_type === 'duration_sec' || ex?.metric_type === 'duration';
  const isPerSide = ex?.metric_type === 'reps_per_side';
  strengthCatalogState.selectedMuscles = Array.from(new Set([
    ...parseMuscleList(ex?.muscle_groups_primary ?? ex?.primary_muscles),
    ...parseMuscleList(ex?.muscle_groups_secondary ?? ex?.secondary_muscles),
  ]));
  root.innerHTML = `
    <div class="fixed inset-0 z-50 bg-black/80 backdrop-blur-sm flex items-center justify-center p-4" role="dialog" aria-modal="true">
      <div class="bg-[#14142B] border border-[#25254A] rounded-2xl w-full max-w-lg max-h-[90vh] overflow-y-auto p-5 space-y-4">
        <div class="flex items-center justify-between">
          <h3 class="text-base font-bold text-white">${ex ? 'Modifier l\'exercice' : 'Nouvel exercice'}</h3>
          <button type="button" onclick="closeStrengthExerciseModal()" class="p-1.5 rounded-lg text-slate-400 hover:text-white hover:bg-[#26264A]">✕</button>
        </div>
        <form onsubmit="saveStrengthExerciseForm(event)" class="space-y-3 text-xs">
          <div id="strength-ex-form-error" class="hidden p-2.5 rounded-xl bg-rose-500/15 border border-rose-500/40 text-rose-200 text-xs"></div>
          <div>
            <label class="block text-slate-300 mb-1">Nom *</label>
            <input name="name" required value="${escapeHtml(ex?.name || '')}" class="w-full px-3 py-2 rounded-xl bg-[#1E1E38] border border-[#25254A] text-white" />
          </div>
          <div>
            <label class="block text-slate-300 mb-1">Muscles sollicités</label>
            <select id="strength-ex-muscle-select" onchange="addStrengthExerciseMuscle(this.value); this.value='';" class="w-full px-3 py-2 rounded-xl bg-[#1E1E38] border border-[#25254A] text-white">
              <option value="">-- Ajouter un muscle --</option>
            </select>
            <div id="strength-ex-muscles-chips" class="flex flex-wrap gap-1.5 mt-2"></div>
          </div>
          <div class="grid grid-cols-3 gap-3">
            <div>
              <label class="block text-slate-300 mb-1">Équipement</label>
              <input name="equipment" value="${escapeHtml(ex?.equipment || '')}" placeholder="Haltères" class="w-full px-3 py-2 rounded-xl bg-[#1E1E38] border border-[#25254A] text-white" />
            </div>
            <div>
              <label class="block text-slate-300 mb-1">Type de mesure</label>
              <select name="metric_type" id="strength-ex-metric-type" onchange="syncStrengthExerciseModalLabels()" class="w-full px-3 py-2 rounded-xl bg-[#1E1E38] border border-[#25254A] text-white">
                <option value="reps" ${!isDuration && !isPerSide ? 'selected' : ''}>Répétitions</option>
                <option value="reps_per_side" ${isPerSide ? 'selected' : ''}>Répétitions par côté</option>
                <option value="duration_sec" ${isDuration ? 'selected' : ''}>Durée / Gainage (secondes)</option>
              </select>
            </div>
            <div>
              <label class="block text-slate-300 mb-1">Type de charge</label>
              <select name="load_mode" id="strength-ex-load-mode" onchange="syncStrengthExerciseModalLabels()" class="w-full px-3 py-2 rounded-xl bg-[#1E1E38] border border-[#25254A] text-white">
                <option value="total_kg">Poids total (kg)</option>
                <option value="per_hand_kg">Poids par main (kg)</option>
                <option value="bodyweight">Poids du corps</option>
              </select>
            </div>
          </div>
          <div class="grid grid-cols-2 sm:grid-cols-4 gap-2">
            <div>
              <label class="block text-slate-300 mb-1">Séries</label>
              <input type="number" name="default_sets" min="1" value="${escapeHtml(ex?.default_sets ?? 3)}" class="w-full px-2.5 py-2 rounded-xl bg-[#1E1E38] border border-[#25254A] text-white" />
            </div>
            <div>
              <label id="strength-ex-min-label" class="block text-slate-300 mb-1">${isDuration ? 'Durée min (s)' : 'Répétitions min'}</label>
              <input type="number" name="default_min" min="1" value="${escapeHtml(isDuration ? (ex?.default_duration_sec_min ?? ex?.default_duration_min ?? 30) : (ex?.default_reps_min ?? 8))}" class="w-full px-2.5 py-2 rounded-xl bg-[#1E1E38] border border-[#25254A] text-white" />
            </div>
            <div>
              <label id="strength-ex-max-label" class="block text-slate-300 mb-1">${isDuration ? 'Durée max (s)' : 'Répétitions max'}</label>
              <input type="number" name="default_max" min="1" value="${escapeHtml(isDuration ? (ex?.default_duration_sec_max ?? ex?.default_duration_max ?? 45) : (ex?.default_reps_max ?? 12))}" class="w-full px-2.5 py-2 rounded-xl bg-[#1E1E38] border border-[#25254A] text-white" />
            </div>
            <div>
              <label class="block text-slate-300 mb-1">Repos (s)</label>
              <input type="number" name="default_rest_sec" min="0" value="${escapeHtml(ex?.default_rest_sec ?? 90)}" class="w-full px-2.5 py-2 rounded-xl bg-[#1E1E38] border border-[#25254A] text-white" />
            </div>
          </div>
          <div id="strength-ex-weight-wrapper">
            <label id="strength-ex-weight-label" class="block text-slate-300 mb-1">Charge par défaut (kg)</label>
            <input type="number" step="0.5" min="0" id="strength-ex-default-weight" name="default_weight_kg" value="${escapeHtml(ex?.default_weight_kg ?? '')}" placeholder="Ex : 20" class="w-full px-3 py-2 rounded-xl bg-[#1E1E38] border border-[#25254A] text-white disabled:opacity-40 disabled:cursor-not-allowed" />
            <p id="strength-ex-weight-hint" class="hidden text-[11px] text-slate-400 mt-1">Exercice au poids du corps : aucune charge additionnelle requise.</p>
          </div>
          <div>
            <label class="block text-slate-300 mb-1">Conseils d'exécution / posture</label>
            <textarea name="cues" rows="2" placeholder="Ex : Descente lente 3s, dos droit" class="w-full px-3 py-2 rounded-xl bg-[#1E1E38] border border-[#25254A] text-white">${escapeHtml(ex?.cues || '')}</textarea>
          </div>
          <div class="flex justify-end gap-2 pt-2">
            <button type="button" onclick="closeStrengthExerciseModal()" class="px-4 py-2 rounded-xl bg-[#1E1E38] text-slate-300">Annuler</button>
            <button type="submit" id="strength-ex-submit-btn" class="px-4 py-2 rounded-xl bg-gradient-to-r from-[#7C3AED] to-[#2563FF] text-white font-semibold disabled:opacity-50">Enregistrer</button>
          </div>
        </form>
      </div>
    </div>
  `;
  const loadSel = document.getElementById('strength-ex-load-mode');
  if (loadSel) loadSel.value = ex?.load_mode || 'total_kg';
  const muscleSel = document.getElementById('strength-ex-muscle-select');
  if (muscleSel) {
    STRENGTH_EXERCISE_MUSCLES.forEach((m) => {
      const opt = document.createElement('option');
      opt.value = m;
      opt.textContent = m;
      muscleSel.appendChild(opt);
    });
  }
  renderStrengthExerciseMuscleChips();
  syncStrengthExerciseModalLabels();
}

function syncStrengthExerciseModalLabels() {
  const metricSel = document.getElementById('strength-ex-metric-type');
  const loadSel = document.getElementById('strength-ex-load-mode');
  const minLbl = document.getElementById('strength-ex-min-label');
  const maxLbl = document.getElementById('strength-ex-max-label');
  const weightLbl = document.getElementById('strength-ex-weight-label');
  const weightInp = document.getElementById('strength-ex-default-weight');
  const weightHint = document.getElementById('strength-ex-weight-hint');

  const isDur = metricSel?.value === 'duration_sec' || metricSel?.value === 'duration';
  if (minLbl) minLbl.textContent = isDur ? 'Durée min (s)' : 'Répétitions min';
  if (maxLbl) maxLbl.textContent = isDur ? 'Durée max (s)' : 'Répétitions max';

  const loadMode = loadSel?.value || 'total_kg';
  const isBw = loadMode === 'bodyweight';
  if (weightLbl) {
    weightLbl.textContent = loadMode === 'per_hand_kg' ? 'Charge par main par défaut (kg)' : 'Charge par défaut (kg)';
  }
  if (weightInp) {
    weightInp.disabled = isBw;
    if (isBw) weightInp.value = '';
  }
  if (weightHint) {
    weightHint.classList.toggle('hidden', !isBw);
  }
}

function renderStrengthExerciseMuscleChips() {
  const container = document.getElementById('strength-ex-muscles-chips');
  if (!container) return;
  if (!strengthCatalogState.selectedMuscles.length) {
    container.innerHTML = '<span class="text-[11px] text-slate-500">Aucun muscle sélectionné (optionnel)</span>';
    return;
  }
  container.innerHTML = strengthCatalogState.selectedMuscles.map((m) =>
    `<span class="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-[11px] font-medium bg-violet-500/20 text-violet-200 border border-violet-500/30">${escapeHtml(m)}<button type="button" onclick="removeStrengthExerciseMuscle('${escapeHtml(m)}')" class="ml-0.5 text-violet-300 hover:text-white leading-none" aria-label="Retirer ${escapeHtml(m)}">×</button></span>`
  ).join('');
}

function addStrengthExerciseMuscle(muscle) {
  const m = String(muscle || '').trim();
  if (!m) return;
  if (!strengthCatalogState.selectedMuscles.includes(m)) {
    strengthCatalogState.selectedMuscles.push(m);
    renderStrengthExerciseMuscleChips();
  }
}

function removeStrengthExerciseMuscle(muscle) {
  strengthCatalogState.selectedMuscles = strengthCatalogState.selectedMuscles.filter((m) => m !== muscle);
  renderStrengthExerciseMuscleChips();
  syncStrengthExerciseModalLabels();
}

function syncStrengthExerciseModalLabels() {
  const metricSel = document.getElementById('strength-ex-metric-type');
  const loadSel = document.getElementById('strength-ex-load-mode');
  const minLbl = document.getElementById('strength-ex-min-label');
  const maxLbl = document.getElementById('strength-ex-max-label');
  const weightLbl = document.getElementById('strength-ex-weight-label');
  const weightInp = document.getElementById('strength-ex-default-weight');
  const weightHint = document.getElementById('strength-ex-weight-hint');

  const isDur = metricSel?.value === 'duration_sec' || metricSel?.value === 'duration';
  if (minLbl) minLbl.textContent = isDur ? 'Durée min (s)' : 'Répétitions min';
  if (maxLbl) maxLbl.textContent = isDur ? 'Durée max (s)' : 'Répétitions max';

  const loadMode = loadSel?.value || 'total_kg';
  const isBw = loadMode === 'bodyweight';
  if (weightLbl) {
    weightLbl.textContent = loadMode === 'per_hand_kg' ? 'Charge par main par défaut (kg)' : 'Charge par défaut (kg)';
  }
  if (weightInp) {
    weightInp.disabled = isBw;
    if (isBw) weightInp.value = '';
  }
  if (weightHint) {
    weightHint.classList.toggle('hidden', !isBw);
  }
}

function closeStrengthExerciseModal() {
  const root = document.getElementById('strength-exercise-modal-root');
  if (root) root.innerHTML = '';
  strengthCatalogState.editingId = null;
}

async function saveStrengthExerciseForm(event) {
  event.preventDefault();
  const fd = new FormData(event.target);
  const metricType = fd.get('metric_type') || 'reps';
  const isDuration = metricType === 'duration_sec';
  const minVal = Number(fd.get('default_min')) || (isDuration ? 30 : 8);
  const maxVal = Number(fd.get('default_max')) || minVal;
  const weightRaw = fd.get('default_weight_kg');
  const muscles = [...strengthCatalogState.selectedMuscles];

  const payload = {
    name: String(fd.get('name') || '').trim(),
    muscles: muscles.length ? muscles : ['Général'],
    equipment: String(fd.get('equipment') || '').trim() || 'bodyweight',
    metric_type: metricType,
    load_mode: fd.get('load_mode') || 'total_kg',
    default_sets: Number(fd.get('default_sets')) || 3,
    default_reps_min: !isDuration ? minVal : null,
    default_reps_max: !isDuration ? maxVal : null,
    default_duration_sec_min: isDuration ? minVal : null,
    default_duration_sec_max: isDuration ? maxVal : null,
    default_weight_kg: weightRaw !== '' ? Number(weightRaw) : null,
    default_rest_sec: Number(fd.get('default_rest_sec')) || 90,
    notes: String(fd.get('cues') || '').trim() || null,
  };

  const id = strengthCatalogState.editingId;
  const url = id ? `/api/strength/exercises/${encodeURIComponent(id)}` : '/api/strength/exercises';
  const method = id ? 'PUT' : 'POST';

  const submitBtn = document.getElementById('strength-ex-submit-btn');
  const errBox = document.getElementById('strength-ex-form-error');
  if (errBox) {
    errBox.textContent = '';
    errBox.classList.add('hidden');
  }
  if (submitBtn) {
    submitBtn.disabled = true;
    submitBtn.textContent = 'Enregistrement...';
  }

  try {
    await apiCatalogJson(url, { method, body: JSON.stringify(payload) });
    closeStrengthExerciseModal();
    await loadStrengthCatalog();
    if (typeof window.showToast === 'function') window.showToast('Exercice enregistré', 'success');
  } catch (err) {
    const msg = err?.message || 'Erreur lors de l\'enregistrement';
    if (errBox) {
      errBox.textContent = msg;
      errBox.classList.remove('hidden');
    }
    if (typeof window.showToast === 'function') window.showToast(msg, 'error');
  } finally {
    if (submitBtn) {
      submitBtn.disabled = false;
      submitBtn.textContent = 'Enregistrer';
    }
  }
}

async function deleteStrengthExercise(exerciseId) {
  await apiCatalogJson(`/api/strength/exercises/${encodeURIComponent(exerciseId)}`, { method: 'DELETE' });
  await loadStrengthCatalog();
  if (typeof window.showToast === 'function') window.showToast('Exercice supprimé', 'info');
}

function quickAddExerciseToRoutine(exerciseId) {
  if (typeof window.addExerciseToActiveOrFirstRoutine === 'function') {
    window.addExerciseToActiveOrFirstRoutine(exerciseId);
  }
}

window.STRENGTH_MUSCLE_GROUPS = STRENGTH_MUSCLE_GROUPS;
window.STRENGTH_EXERCISE_MUSCLES = STRENGTH_EXERCISE_MUSCLES;
window.strengthCatalogState = strengthCatalogState;
window.addStrengthExerciseMuscle = addStrengthExerciseMuscle;
window.removeStrengthExerciseMuscle = removeStrengthExerciseMuscle;
window.filterStrengthExercises = filterStrengthExercises;
window.loadStrengthCatalog = loadStrengthCatalog;
window.renderStrengthCatalog = renderStrengthCatalog;
window.setStrengthCatalogSearch = setStrengthCatalogSearch;
window.setStrengthCatalogMuscle = setStrengthCatalogMuscle;
window.openStrengthExerciseModal = openStrengthExerciseModal;
window.syncStrengthExerciseModalLabels = syncStrengthExerciseModalLabels;
window.closeStrengthExerciseModal = closeStrengthExerciseModal;
window.saveStrengthExerciseForm = saveStrengthExerciseForm;
window.deleteStrengthExercise = deleteStrengthExercise;
window.quickAddExerciseToRoutine = quickAddExerciseToRoutine;
