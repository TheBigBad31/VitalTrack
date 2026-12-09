// static/modules/strength/routines.js - Constructeur de Routines & navigation Musculation

const strengthRoutinesState = {
  routines: [],
  editingRoutineId: null,
  draftItems: [],
  activeSubtab: 'routines',
  dragIndex: null,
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

function switchStrengthSubtab(subtab) {
  strengthRoutinesState.activeSubtab = subtab;
  ['routines', 'live', 'catalog', 'progression'].forEach((id) => {
    const panel = document.getElementById(`strength-panel-${id}`);
    const btn = document.getElementById(`strength-subtab-${id}`);
    if (panel) panel.classList.toggle('hidden', id !== subtab);
    if (btn) {
      if (id === subtab) {
        btn.classList.add('bg-gradient-to-r', 'from-[#7C3AED]', 'to-[#2563FF]', 'text-white', 'shadow-sm');
        btn.classList.remove('text-slate-300', 'hover:bg-[#1E1E38]');
      } else {
        btn.classList.remove('bg-gradient-to-r', 'from-[#7C3AED]', 'to-[#2563FF]', 'text-white', 'shadow-sm');
        btn.classList.add('text-slate-300', 'hover:bg-[#1E1E38]');
      }
    }
  });
  if (subtab === 'catalog') {
    if (typeof window.loadStrengthCatalog === 'function') {
      window.loadStrengthCatalog();
    } else if (typeof window.renderStrengthCatalog === 'function') {
      window.renderStrengthCatalog();
    }
  }
  if (subtab === 'progression' && typeof window.initStrengthProgression === 'function') {
    window.initStrengthProgression();
  }
}

async function initStrengthTab() {
  if (typeof window.loadStrengthCatalog === 'function') {
    await window.loadStrengthCatalog();
  }
  await loadStrengthRoutines();
  if (typeof window.checkActiveStrengthSession === 'function') {
    await window.checkActiveStrengthSession();
  }
  switchStrengthSubtab(strengthRoutinesState.activeSubtab || 'routines');
}

async function apiRoutinesJson(url, options = {}) {
  const headers = { ...(options.headers || {}) };
  if (options.body && !headers['Content-Type']) headers['Content-Type'] = 'application/json';
  const res = await window.apiFetch(url, { ...options, headers });
  if (res && typeof res.json === 'function') {
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    return res.json();
  }
  return res;
}

async function loadStrengthRoutines() {
  try {
    const data = await apiRoutinesJson('/api/strength/routines');
    strengthRoutinesState.routines = Array.isArray(data) ? data : (data?.items || data?.routines || []);
  } catch (err) {
    console.error('[StrengthRoutines] Erreur chargement routines:', err);
    strengthRoutinesState.routines = [];
  }
  renderStrengthRoutines();
  return strengthRoutinesState.routines;
}

async function seedDefaultFullBodyRoutine() {
  await apiRoutinesJson('/api/strength/routines/seed-default', { method: 'POST' });
  await loadStrengthRoutines();
  if (typeof window.showToast === 'function') window.showToast('Séance Full Body chargée', 'success');
}

function estimateRoutineDurationMin(routine) {
  const items = routine?.items || [];
  if (!items.length) return 0;
  let totalSec = 0;
  items.forEach((it) => {
    const sets = Number(it.target_sets) || 3;
    const rest = Number(it.rest_sec) || 60;
    totalSec += sets * (40 + rest);
  });
  return Math.max(5, Math.round(totalSec / 60));
}

function startStrengthSession(routineId) {
  switchStrengthSubtab('live');
  const badge = document.getElementById('strength-live-badge');
  if (badge) badge.classList.remove('hidden');
  if (typeof window.startLiveStrengthSession === 'function') {
    window.startLiveStrengthSession(routineId);
  } else if (typeof window.showToast === 'function') {
    window.showToast('Mode Séance Live prêt (Lot 4)', 'info');
  }
}

function quickStartStrengthSession() {
  const first = strengthRoutinesState.routines[0];
  if (first) startStrengthSession(first.id);
  else if (typeof window.showToast === 'function') window.showToast('Chargez ou créez une routine d\'abord', 'info');
}

function openRoutineEditor(routineId) {
  const routine = strengthRoutinesState.routines.find((r) => String(r.id) === String(routineId));
  if (!routine) return;
  strengthRoutinesState.editingRoutineId = routine.id;
  strengthRoutinesState.draftItems = (routine.items || []).map((it, idx) => ({ ...it, order_index: idx }));
  renderStrengthRoutines();
}

function closeRoutineEditor() {
  strengthRoutinesState.editingRoutineId = null;
  strengthRoutinesState.draftItems = [];
  renderStrengthRoutines();
}

function reorderDraftItems(items, fromIndex, toIndex) {
  const next = [...items];
  if (fromIndex < 0 || toIndex < 0 || fromIndex >= next.length || toIndex >= next.length) return next;
  const [moved] = next.splice(fromIndex, 1);
  next.splice(toIndex, 0, moved);
  return next.map((it, i) => ({ ...it, order_index: i }));
}

function moveRoutineDraftItem(index, delta) {
  strengthRoutinesState.draftItems = reorderDraftItems(strengthRoutinesState.draftItems, index, index + delta);
  renderStrengthRoutines();
}

function handleRoutineDragStart(index) {
  strengthRoutinesState.dragIndex = index;
}

function handleRoutineDrop(targetIndex) {
  if (strengthRoutinesState.dragIndex === null || strengthRoutinesState.dragIndex === targetIndex) return;
  strengthRoutinesState.draftItems = reorderDraftItems(strengthRoutinesState.draftItems, strengthRoutinesState.dragIndex, targetIndex);
  strengthRoutinesState.dragIndex = null;
  renderStrengthRoutines();
}

function updateRoutineDraftField(index, field, value) {
  const item = strengthRoutinesState.draftItems[index];
  if (!item) return;
  item[field] = value === '' ? null : (field === 'notes' ? value : Number(value));
}

function toggleSupersetWithNext(index) {
  const items = strengthRoutinesState.draftItems;
  const curr = items[index];
  const next = items[index + 1];
  if (!curr || !next) return;
  if (curr.superset_group && curr.superset_group === next.superset_group) {
    next.superset_group = null;
  } else {
    const groupId = curr.superset_group || `ss-${Date.now()}`;
    curr.superset_group = groupId;
    next.superset_group = groupId;
    curr.rest_sec = 0;
  }
  renderStrengthRoutines();
}

function removeRoutineDraftItem(index) {
  strengthRoutinesState.draftItems.splice(index, 1);
  renderStrengthRoutines();
}

function addExerciseToActiveOrFirstRoutine(exerciseId) {
  const ex = (window.strengthCatalogState?.exercises || []).find((e) => String(e.id) === String(exerciseId));
  if (!ex) return;
  if (!strengthRoutinesState.editingRoutineId && strengthRoutinesState.routines[0]) {
    openRoutineEditor(strengthRoutinesState.routines[0].id);
  }
  strengthRoutinesState.draftItems.push({
    exercise_id: ex.id,
    exercise_name: ex.name,
    metric_type: ex.metric_type || 'reps',
    target_sets: ex.default_sets || 3,
    target_reps_min: ex.default_reps_min || 8,
    target_reps_max: ex.default_reps_max || 12,
    target_duration_min: ex.default_duration_min || 30,
    target_weight_kg: ex.default_weight_kg ?? null,
    rest_sec: ex.default_rest_sec ?? 90,
    superset_group: null,
    notes: '',
  });
  switchStrengthSubtab('routines');
  renderStrengthRoutines();
}

async function saveRoutineDraftItems() {
  const id = strengthRoutinesState.editingRoutineId;
  if (!id) return;
  const payload = {
    items: strengthRoutinesState.draftItems.map((it, idx) => ({ ...it, order_index: idx })),
  };
  await apiRoutinesJson(`/api/strength/routines/${encodeURIComponent(id)}/items`, {
    method: 'PUT',
    body: JSON.stringify(payload),
  });
  closeRoutineEditor();
  await loadStrengthRoutines();
  if (typeof window.showToast === 'function') window.showToast('Routine enregistrée', 'success');
}

function renderStrengthRoutines() {
  const container = document.getElementById('strength-panel-routines');
  if (!container) return;

  if (strengthRoutinesState.editingRoutineId) {
    const routine = strengthRoutinesState.routines.find((r) => String(r.id) === String(strengthRoutinesState.editingRoutineId));
    const rowsHtml = strengthRoutinesState.draftItems.map((it, idx) => {
      const next = strengthRoutinesState.draftItems[idx + 1];
      const inSuperset = Boolean(it.superset_group);
      const linkedNext = inSuperset && next && next.superset_group === it.superset_group;
      return `
        <div draggable="true" ondragstart="handleRoutineDragStart(${idx})" ondragover="event.preventDefault()" ondrop="handleRoutineDrop(${idx})"
             class="bg-[#1E1E38] border ${inSuperset ? 'border-l-4 border-l-[#22D3EE] border-[#25254A]' : 'border-[#25254A]'} rounded-xl p-3 space-y-2">
          <div class="flex items-center justify-between gap-2">
            <div class="flex items-center gap-2">
              <span class="cursor-grab text-slate-500">⠿</span>
              <span class="text-sm font-semibold text-white">${escapeHtml(it.exercise_name || it.name || 'Exercice')}</span>
              ${inSuperset ? '<span class="px-2 py-0.5 rounded-full text-[10px] bg-cyan-500/20 text-cyan-300">Superset</span>' : ''}
            </div>
            <div class="flex items-center gap-1">
              <button type="button" onclick="moveRoutineDraftItem(${idx}, -1)" class="px-2 py-1 rounded bg-[#14142B] text-slate-300 text-xs">↑</button>
              <button type="button" onclick="moveRoutineDraftItem(${idx}, 1)" class="px-2 py-1 rounded bg-[#14142B] text-slate-300 text-xs">↓</button>
              ${next ? `<button type="button" onclick="toggleSupersetWithNext(${idx})" class="px-2 py-1 rounded bg-cyan-500/15 text-cyan-300 text-xs">${linkedNext ? 'Délier' : 'Lier en Superset'}</button>` : ''}
              <button type="button" onclick="removeRoutineDraftItem(${idx})" class="px-2 py-1 rounded bg-rose-500/15 text-rose-300 text-xs">✕</button>
            </div>
          </div>
          <div class="grid grid-cols-2 sm:grid-cols-5 gap-2 text-xs">
            <input type="number" value="${escapeHtml(it.target_sets ?? 3)}" onchange="updateRoutineDraftField(${idx}, 'target_sets', this.value)" placeholder="Séries" class="px-2 py-1.5 rounded-lg bg-[#14142B] border border-[#25254A] text-white" />
            <input type="number" value="${escapeHtml(it.target_reps_min ?? 8)}" onchange="updateRoutineDraftField(${idx}, 'target_reps_min', this.value)" placeholder="Reps min" class="px-2 py-1.5 rounded-lg bg-[#14142B] border border-[#25254A] text-white" />
            <input type="number" value="${escapeHtml(it.target_reps_max ?? 12)}" onchange="updateRoutineDraftField(${idx}, 'target_reps_max', this.value)" placeholder="Reps max" class="px-2 py-1.5 rounded-lg bg-[#14142B] border border-[#25254A] text-white" />
            <input type="number" step="0.5" value="${escapeHtml(it.target_weight_kg ?? '')}" onchange="updateRoutineDraftField(${idx}, 'target_weight_kg', this.value)" placeholder="Poids (kg)" class="px-2 py-1.5 rounded-lg bg-[#14142B] border border-[#25254A] text-white" />
            <input type="number" value="${escapeHtml(it.rest_sec ?? 90)}" onchange="updateRoutineDraftField(${idx}, 'rest_sec', this.value)" placeholder="Repos (s)" class="px-2 py-1.5 rounded-lg bg-[#14142B] border border-[#25254A] text-white" />
          </div>
        </div>
      `;
    }).join('');

    container.innerHTML = `
      <div class="bg-[#14142B] border border-[#25254A] rounded-2xl p-5 space-y-4">
        <div class="flex flex-wrap items-center justify-between gap-2">
          <h3 class="text-base font-bold text-white">Édition : ${escapeHtml(routine?.name || 'Routine')}</h3>
          <div class="flex items-center gap-2">
            <button type="button" onclick="switchStrengthSubtab('catalog')" class="px-3 py-1.5 rounded-xl text-xs bg-[#1E1E38] text-violet-300 border border-violet-500/30">+ Ajouter depuis le catalogue</button>
            <button type="button" onclick="closeRoutineEditor()" class="px-3 py-1.5 rounded-xl text-xs bg-[#1E1E38] text-slate-300">Annuler</button>
            <button type="button" onclick="saveRoutineDraftItems()" class="px-4 py-1.5 rounded-xl text-xs font-semibold bg-gradient-to-r from-[#7C3AED] to-[#2563FF] text-white">Enregistrer</button>
          </div>
        </div>
        <div id="strength-routine-rows" class="space-y-2"></div>
      </div>
    `;
    const rowsEl = document.getElementById('strength-routine-rows');
    if (rowsEl) rowsEl.innerHTML = rowsHtml || '<p class="text-xs text-slate-400">Aucun exercice. Ajoutez-en depuis le catalogue.</p>';
    return;
  }

  const listHtml = strengthRoutinesState.routines.length
    ? strengthRoutinesState.routines.map((r) => {
        const items = r.items || [];
        const duration = estimateRoutineDurationMin(r);
        return `
          <article class="bg-[#14142B] border border-[#25254A] rounded-2xl p-5 flex flex-col justify-between gap-4">
            <div class="space-y-2">
              <div class="flex items-center justify-between gap-2">
                <h3 class="text-base font-bold text-white">${escapeHtml(r.name)}</h3>
                <span class="px-2.5 py-0.5 rounded-full text-[11px] bg-violet-500/20 text-violet-200">~${escapeHtml(duration)} min</span>
              </div>
              <p class="text-xs text-slate-400">${escapeHtml(items.length)} exercice(s)</p>
            </div>
            <div class="flex items-center gap-2">
              <button type="button" onclick="startStrengthSession('${escapeHtml(r.id)}')" class="flex-1 px-3.5 py-2 rounded-xl text-xs font-semibold bg-gradient-to-r from-[#7C3AED] to-[#2563FF] text-white">Démarrer la séance</button>
              <button type="button" onclick="openRoutineEditor('${escapeHtml(r.id)}')" class="px-3.5 py-2 rounded-xl text-xs font-medium bg-[#1E1E38] text-slate-200 border border-[#25254A] hover:border-violet-500/40">Modifier</button>
            </div>
          </article>
        `;
      }).join('')
    : `<div class="col-span-full bg-[#14142B] border border-[#25254A] rounded-2xl p-8 text-center space-y-3">
         <p class="text-sm text-slate-300">Aucune routine de musculation configurée.</p>
         <button type="button" onclick="seedDefaultFullBodyRoutine()" class="px-4 py-2.5 rounded-xl text-xs font-semibold bg-gradient-to-r from-[#7C3AED] to-[#2563FF] text-white">Charger la séance Full Body</button>
       </div>`;

  container.innerHTML = `
    <div class="flex items-center justify-between">
      <h2 class="text-base font-bold text-white">Mes Routines</h2>
      <button type="button" onclick="seedDefaultFullBodyRoutine()" class="px-3 py-1.5 rounded-xl text-xs bg-[#1E1E38] text-violet-200 border border-violet-500/30 hover:bg-[#26264A]">Charger la séance Full Body</button>
    </div>
    <div id="strength-routines-grid" class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4"></div>
  `;
  const gridEl = document.getElementById('strength-routines-grid');
  if (gridEl) gridEl.innerHTML = listHtml;
}

window.strengthRoutinesState = strengthRoutinesState;
window.switchStrengthSubtab = switchStrengthSubtab;
window.initStrengthTab = initStrengthTab;
window.loadStrengthRoutines = loadStrengthRoutines;
window.seedDefaultFullBodyRoutine = seedDefaultFullBodyRoutine;
window.startStrengthSession = startStrengthSession;
window.quickStartStrengthSession = quickStartStrengthSession;
window.openRoutineEditor = openRoutineEditor;
window.closeRoutineEditor = closeRoutineEditor;
window.reorderDraftItems = reorderDraftItems;
window.moveRoutineDraftItem = moveRoutineDraftItem;
window.handleRoutineDragStart = handleRoutineDragStart;
window.handleRoutineDrop = handleRoutineDrop;
window.updateRoutineDraftField = updateRoutineDraftField;
window.toggleSupersetWithNext = toggleSupersetWithNext;
window.removeRoutineDraftItem = removeRoutineDraftItem;
window.addExerciseToActiveOrFirstRoutine = addExerciseToActiveOrFirstRoutine;
window.saveRoutineDraftItems = saveRoutineDraftItems;
window.renderStrengthRoutines = renderStrengthRoutines;
