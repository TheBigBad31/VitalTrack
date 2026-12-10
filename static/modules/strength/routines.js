// static/modules/strength/routines.js - Constructeur de Routines & Navigation interne Musculation

const strengthRoutinesState = {
  routines: [],
  activeSubtab: 'routines',
  editingRoutineId: null, // null = liste, 'new' = création, <id> = édition
  draftName: '',
  draftDescription: '',
  draftItems: [],
  pickerSearch: '',
  pickerMuscle: 'Tous',
  pickerSelectedId: '',
  dragIndex: null,
  saving: false,
  errorMsg: '',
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
  if (subtab === 'routines' && !strengthRoutinesState.editingRoutineId) {
    loadStrengthRoutines();
  }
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
  try {
    await apiRoutinesJson('/api/strength/routines/seed-default', { method: 'POST' });
    await loadStrengthRoutines();
    if (typeof window.showToast === 'function') window.showToast('Séance Full Body chargée', 'success');
  } catch (err) {
    console.error('[StrengthRoutines] Erreur seed Full Body:', err);
    if (typeof window.showToast === 'function') window.showToast(`Erreur : ${err.message}`, 'error');
  }
}

async function deleteStrengthRoutine(routineId) {
  if (typeof window.confirm === 'function' && !window.confirm('Supprimer cette routine ?')) return;
  try {
    await apiRoutinesJson(`/api/strength/routines/${encodeURIComponent(routineId)}`, { method: 'DELETE' });
    await loadStrengthRoutines();
    if (typeof window.showToast === 'function') window.showToast('Routine supprimée', 'info');
  } catch (err) {
    console.error('[StrengthRoutines] Erreur suppression routine:', err);
    if (typeof window.showToast === 'function') window.showToast(`Erreur : ${err.message}`, 'error');
  }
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
    window.showToast('Mode Séance Live prêt', 'info');
  }
}

function quickStartStrengthSession() {
  const first = strengthRoutinesState.routines[0];
  if (first) startStrengthSession(first.id);
  else if (typeof window.showToast === 'function') window.showToast('Chargez ou créez une routine d\'abord', 'info');
}

function buildDraftItemFromExercise(ex) {
  const isDuration = ex.metric_type === 'duration_sec' || ex.metric_type === 'duration';
  return {
    exercise_id: Number(ex.id),
    exercise_name: ex.name,
    metric_type: ex.metric_type || 'reps',
    load_mode: ex.load_mode || 'total_kg',
    target_sets: Number(ex.default_sets) || 3,
    target_reps_min: !isDuration ? (Number(ex.default_reps_min) || 8) : null,
    target_reps_max: !isDuration ? (Number(ex.default_reps_max) || 12) : null,
    target_duration_sec_min: isDuration ? (Number(ex.default_duration_sec_min) || 30) : null,
    target_duration_sec_max: isDuration ? (Number(ex.default_duration_sec_max) || 45) : null,
    target_weight_kg: ex.default_weight_kg != null ? Number(ex.default_weight_kg) : null,
    rest_sec: ex.default_rest_sec != null ? Number(ex.default_rest_sec) : 90,
    superset_group: null,
    notes: ex.cues || '',
  };
}

async function ensureCatalogLoadedForPicker() {
  if ((!window.strengthCatalogState?.exercises || !window.strengthCatalogState.exercises.length) && typeof window.loadStrengthCatalog === 'function') {
    await window.loadStrengthCatalog();
  }
}

async function openNewRoutineBuilder(initialExercise = null) {
  await ensureCatalogLoadedForPicker();
  strengthRoutinesState.editingRoutineId = 'new';
  strengthRoutinesState.draftName = '';
  strengthRoutinesState.draftDescription = '';
  strengthRoutinesState.draftItems = initialExercise ? [buildDraftItemFromExercise(initialExercise)] : [];
  strengthRoutinesState.pickerSearch = '';
  strengthRoutinesState.pickerSelectedId = '';
  strengthRoutinesState.errorMsg = '';
  renderStrengthRoutines();
}

async function openRoutineEditor(routineId) {
  await ensureCatalogLoadedForPicker();
  const routine = strengthRoutinesState.routines.find((r) => String(r.id) === String(routineId));
  if (!routine) return;
  strengthRoutinesState.editingRoutineId = routine.id;
  strengthRoutinesState.draftName = routine.name || '';
  strengthRoutinesState.draftDescription = routine.description || '';
  strengthRoutinesState.draftItems = (routine.items || []).map((it, idx) => ({
    ...it,
    order_index: idx,
    superset_group: it.superset_group != null ? String(it.superset_group) : null,
  }));
  strengthRoutinesState.pickerSearch = '';
  strengthRoutinesState.pickerSelectedId = '';
  strengthRoutinesState.errorMsg = '';
  renderStrengthRoutines();
}

function closeRoutineEditor() {
  strengthRoutinesState.editingRoutineId = null;
  strengthRoutinesState.draftName = '';
  strengthRoutinesState.draftDescription = '';
  strengthRoutinesState.draftItems = [];
  strengthRoutinesState.errorMsg = '';
  renderStrengthRoutines();
}

function setRoutineDraftMeta(field, value) {
  if (field === 'name') strengthRoutinesState.draftName = value;
  if (field === 'description') strengthRoutinesState.draftDescription = value;
}

function setRoutinePickerSearch(val) {
  strengthRoutinesState.pickerSearch = val || '';
  renderRoutinePickerOptions();
}

function setRoutinePickerMuscle(val) {
  strengthRoutinesState.pickerMuscle = val || 'Tous';
  renderRoutinePickerOptions();
}

function formatRestMinSec(sec) {
  const s = Math.max(0, Number(sec) || 0);
  if (s >= 60) {
    const m = Math.floor(s / 60);
    const rem = s % 60;
    return `${m}'${String(rem).padStart(2, '0')}`;
  }
  return `${s}s`;
}

function formatRoutineItemPrescription(it) {
  const sets = it.target_sets ?? 3;
  const isDuration = it.metric_type === 'duration_sec' || it.metric_type === 'duration';
  const minV = isDuration ? (it.target_duration_sec_min ?? 30) : (it.target_reps_min ?? 8);
  const maxV = isDuration ? (it.target_duration_sec_max ?? 45) : (it.target_reps_max ?? 12);
  const range = minV === maxV ? `${minV}` : `${minV}-${maxV}`;
  const unit = isDuration ? 's' : ' reps';
  const isBw = it.load_mode === 'bodyweight';
  const loadStr = isBw
    ? 'PDC'
    : (it.target_weight_kg != null && it.target_weight_kg !== ''
        ? `${it.target_weight_kg} kg${it.load_mode === 'per_hand_kg' ? '/main' : ''}`
        : 'PDC');
  const restStr = formatRestMinSec(it.rest_sec ?? 90);
  return `${sets} × ${range}${unit} · ${loadStr} · ${restStr}`;
}

function addExerciseToRoutineDraftById(exerciseId) {
  const id = exerciseId || document.getElementById('strength-routine-picker-select')?.value;
  if (!id) return;
  const ex = (window.strengthCatalogState?.exercises || []).find((e) => String(e.id) === String(id));
  if (!ex) return;
  strengthRoutinesState.draftItems.push(buildDraftItemFromExercise(ex));
  strengthRoutinesState.errorMsg = '';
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
    curr.superset_group = String(groupId);
    next.superset_group = String(groupId);
    curr.rest_sec = 0;
  }
  renderStrengthRoutines();
}

function removeRoutineDraftItem(index) {
  strengthRoutinesState.draftItems.splice(index, 1);
  renderStrengthRoutines();
}

async function addExerciseToActiveOrFirstRoutine(exerciseId) {
  const ex = (window.strengthCatalogState?.exercises || []).find((e) => String(e.id) === String(exerciseId));
  if (!ex) return;

  if (!strengthRoutinesState.editingRoutineId) {
    if (strengthRoutinesState.routines.length > 0) {
      await openRoutineEditor(strengthRoutinesState.routines[0].id);
      strengthRoutinesState.draftItems.push(buildDraftItemFromExercise(ex));
    } else {
      await openNewRoutineBuilder(ex);
    }
  } else {
    strengthRoutinesState.draftItems.push(buildDraftItemFromExercise(ex));
  }

  strengthRoutinesState.activeSubtab = 'routines';
  ['routines', 'live', 'catalog', 'progression'].forEach((id) => {
    const panel = document.getElementById(`strength-panel-${id}`);
    const btn = document.getElementById(`strength-subtab-${id}`);
    if (panel) panel.classList.toggle('hidden', id !== 'routines');
    if (btn) {
      if (id === 'routines') {
        btn.classList.add('bg-gradient-to-r', 'from-[#7C3AED]', 'to-[#2563FF]', 'text-white', 'shadow-sm');
        btn.classList.remove('text-slate-300', 'hover:bg-[#1E1E38]');
      } else {
        btn.classList.remove('bg-gradient-to-r', 'from-[#7C3AED]', 'to-[#2563FF]', 'text-white', 'shadow-sm');
        btn.classList.add('text-slate-300', 'hover:bg-[#1E1E38]');
      }
    }
  });
  renderStrengthRoutines();
  if (typeof window.showToast === 'function') {
    window.showToast(`"${ex.name}" ajouté à la routine — pensez à enregistrer`, 'info');
  }
}

async function saveRoutineDraftItems() {
  const name = (strengthRoutinesState.draftName || '').trim();
  if (!name) {
    strengthRoutinesState.errorMsg = 'Veuillez donner un nom à votre routine.';
    renderStrengthRoutines();
    return;
  }
  if (!strengthRoutinesState.draftItems.length) {
    strengthRoutinesState.errorMsg = 'Ajoutez au moins un exercice à la routine avant d\'enregistrer.';
    renderStrengthRoutines();
    return;
  }

  strengthRoutinesState.saving = true;
  strengthRoutinesState.errorMsg = '';
  renderStrengthRoutines();

  try {
    let routineId = strengthRoutinesState.editingRoutineId;
    const desc = (strengthRoutinesState.draftDescription || '').trim() || null;

    if (routineId === 'new') {
      const created = await apiRoutinesJson('/api/strength/routines', {
        method: 'POST',
        body: JSON.stringify({ name, description: desc }),
      });
      routineId = created?.id;
      if (!routineId) throw new Error('Création de la routine impossible');
    } else {
      await apiRoutinesJson(`/api/strength/routines/${encodeURIComponent(routineId)}`, {
        method: 'PUT',
        body: JSON.stringify({ name, description: desc }),
      });
    }

    const itemsPayload = strengthRoutinesState.draftItems.map((it) => {
      const isDuration = it.metric_type === 'duration_sec' || it.metric_type === 'duration';
      return {
        exercise_id: Number(it.exercise_id),
        superset_group: it.superset_group != null && String(it.superset_group).trim() !== '' ? String(it.superset_group) : null,
        target_sets: Math.max(1, Number(it.target_sets) || 3),
        target_reps_min: !isDuration ? (it.target_reps_min != null ? Number(it.target_reps_min) : 8) : null,
        target_reps_max: !isDuration ? (it.target_reps_max != null ? Number(it.target_reps_max) : 12) : null,
        target_duration_sec_min: isDuration ? (it.target_duration_sec_min != null ? Number(it.target_duration_sec_min) : 30) : null,
        target_duration_sec_max: isDuration ? (it.target_duration_sec_max != null ? Number(it.target_duration_sec_max) : 45) : null,
        target_weight_kg: it.target_weight_kg != null && it.target_weight_kg !== '' ? Number(it.target_weight_kg) : null,
        rest_sec: it.rest_sec != null && it.rest_sec !== '' ? Number(it.rest_sec) : 90,
        notes: it.notes ? String(it.notes).slice(0, 300) : null,
      };
    });

    await apiRoutinesJson(`/api/strength/routines/${encodeURIComponent(routineId)}/items`, {
      method: 'PUT',
      body: JSON.stringify({ items: itemsPayload }),
    });

    strengthRoutinesState.saving = false;
    closeRoutineEditor();
    await loadStrengthRoutines();
    if (typeof window.showToast === 'function') window.showToast('Routine enregistrée', 'success');
  } catch (err) {
    console.error('[StrengthRoutines] Erreur enregistrement routine:', err);
    strengthRoutinesState.saving = false;
    strengthRoutinesState.errorMsg = err?.message || 'Erreur lors de l\'enregistrement de la routine.';
    renderStrengthRoutines();
    if (typeof window.showToast === 'function') window.showToast(`Erreur : ${strengthRoutinesState.errorMsg}`, 'error');
  }
}

function renderRoutinePickerOptions() {
  const selectEl = document.getElementById('strength-routine-picker-select');
  if (!selectEl) return;
  const q = (strengthRoutinesState.pickerSearch || '').trim().toLowerCase();
  const muscle = strengthRoutinesState.pickerMuscle || 'Tous';
  const catalog = window.strengthCatalogState?.exercises || [];
  const filtered = catalog.filter((ex) => {
    const matchQ = !q || `${ex.name || ''} ${ex.equipment || ''} ${ex.muscle_groups_primary || ''}`.toLowerCase().includes(q);
    const matchM = muscle === 'Tous' || (ex.muscle_groups_primary || '').toLowerCase().includes(muscle.toLowerCase());
    return matchQ && matchM;
  });

  const optsHtml = filtered.length
    ? filtered.map((ex) => {
        const eq = ex.equipment ? ` (${ex.equipment})` : '';
        return `<option value="${escapeHtml(ex.id)}">${escapeHtml(ex.name)}${escapeHtml(eq)}</option>`;
      }).join('')
    : '<option value="">Aucun exercice trouvé</option>';

  selectEl.innerHTML = optsHtml;
}

function renderStrengthRoutines() {
  const container = document.getElementById('strength-panel-routines');
  if (!container) return;

  if (strengthRoutinesState.editingRoutineId) {
    const isNew = strengthRoutinesState.editingRoutineId === 'new';
    const catalog = window.strengthCatalogState?.exercises || [];
    const catalogById = new Map(catalog.map((ex) => [Number(ex.id), ex]));
    const muscleOptions = ['Tous', 'Pectoraux', 'Dos', 'Épaules', 'Biceps', 'Triceps', 'Quadriceps', 'Ischio-jambiers', 'Fessiers', 'Mollets', 'Abdominaux', 'Avant-bras'];
    const muscleOptionsHtml = muscleOptions.map((m) => `<option value="${escapeHtml(m)}" ${strengthRoutinesState.pickerMuscle === m ? 'selected' : ''}>${escapeHtml(m === 'Tous' ? 'Tous les muscles' : m)}</option>`).join('');

    const rowsHtml = strengthRoutinesState.draftItems.map((it, idx) => {
      const next = strengthRoutinesState.draftItems[idx + 1];
      const inSuperset = Boolean(it.superset_group);
      const linkedNext = inSuperset && next && next.superset_group === it.superset_group;
      const isDuration = it.metric_type === 'duration_sec' || it.metric_type === 'duration';
      const isPerSide = it.metric_type === 'reps_per_side';
      const isBw = it.load_mode === 'bodyweight';
      const isPerHand = it.load_mode === 'per_hand_kg';
      const minField = isDuration ? 'target_duration_sec_min' : 'target_reps_min';
      const maxField = isDuration ? 'target_duration_sec_max' : 'target_reps_max';
      const minVal = isDuration ? (it.target_duration_sec_min ?? 30) : (it.target_reps_min ?? 8);
      const maxVal = isDuration ? (it.target_duration_sec_max ?? 45) : (it.target_reps_max ?? 12);
      const minLabel = isDuration ? 'Durée min (s)' : 'Répétitions min';
      const maxLabel = isDuration ? 'Durée max (s)' : 'Répétitions max';
      const loadLabel = isPerHand ? 'Charge / main (kg)' : 'Charge cible (kg)';
      const restFormatted = formatRestMinSec(it.rest_sec ?? 90);

      const exMeta = catalogById.get(Number(it.exercise_id)) || {};
      const musclesStr = exMeta.muscle_groups_primary || it.muscle_groups_primary || '';
      const musclesList = musclesStr ? musclesStr.split(',').map((m) => m.trim()).filter(Boolean) : [];
      const badgesHtml = [
        ...musclesList.slice(0, 2).map((m) => `<span class="px-2 py-0.5 rounded-full text-[11px] bg-violet-500/15 text-violet-200 border border-violet-500/25">${escapeHtml(m)}</span>`),
        isPerHand ? '<span class="px-2 py-0.5 rounded-full text-[11px] bg-amber-500/15 text-amber-200 border border-amber-500/25">kg/main</span>' : '',
        isPerSide ? '<span class="px-2 py-0.5 rounded-full text-[11px] bg-sky-500/15 text-sky-200 border border-sky-500/25">unilatéral /bras</span>' : '',
        isDuration ? '<span class="px-2 py-0.5 rounded-full text-[11px] bg-emerald-500/15 text-emerald-200 border border-emerald-500/25">gainage</span>' : '',
      ].filter(Boolean).join('');

      return `
        <div draggable="true" ondragstart="handleRoutineDragStart(${idx})" ondragover="event.preventDefault()" ondrop="handleRoutineDrop(${idx})"
             class="bg-[#1E1E38] border ${inSuperset ? 'border-l-4 border-l-[#22D3EE] border-[#25254A]' : 'border-[#25254A]'} rounded-xl p-4 space-y-3">
          <div class="flex flex-wrap items-center justify-between gap-2">
            <div class="flex flex-wrap items-center gap-2">
              <span class="cursor-grab text-slate-500 select-none" title="Glisser pour réordonner">⠿</span>
              <span class="w-6 h-6 rounded-full bg-violet-500/20 text-violet-300 text-xs font-bold flex items-center justify-center">${idx + 1}</span>
              <span class="text-sm font-semibold text-white">${escapeHtml(it.exercise_name || it.name || 'Exercice')}</span>
              ${badgesHtml}
              ${inSuperset ? '<span class="px-2 py-0.5 rounded-full text-[11px] bg-cyan-500/20 text-cyan-300 border border-cyan-500/30">Enchaîné sans repos (Superset)</span>' : ''}
            </div>
            <div class="flex items-center gap-1">
              <button type="button" onclick="moveRoutineDraftItem(${idx}, -1)" class="px-2 py-1 rounded-lg bg-[#14142B] text-slate-300 hover:text-white text-xs" title="Monter">↑</button>
              <button type="button" onclick="moveRoutineDraftItem(${idx}, 1)" class="px-2 py-1 rounded-lg bg-[#14142B] text-slate-300 hover:text-white text-xs" title="Descendre">↓</button>
              ${next ? `<button type="button" onclick="toggleSupersetWithNext(${idx})" class="px-2.5 py-1 rounded-lg bg-cyan-500/15 text-cyan-300 hover:bg-cyan-500/25 text-xs">${linkedNext ? 'Délier Superset' : 'Lier en Superset'}</button>` : ''}
              <button type="button" onclick="removeRoutineDraftItem(${idx})" class="px-2 py-1 rounded-lg bg-rose-500/15 text-rose-300 hover:bg-rose-500/25 text-xs" title="Retirer l'exercice">✕</button>
            </div>
          </div>
          <div class="grid grid-cols-2 sm:grid-cols-5 gap-3 text-xs">
            <div>
              <label class="block text-xs font-medium text-slate-300 mb-1">Séries</label>
              <input type="number" min="1" value="${escapeHtml(it.target_sets ?? 3)}" onchange="updateRoutineDraftField(${idx}, 'target_sets', this.value)" class="w-full px-2.5 py-1.5 rounded-lg bg-[#14142B] border border-[#25254A] focus:border-[#7C3AED] text-white outline-none" />
            </div>
            <div>
              <label class="block text-xs font-medium text-slate-300 mb-1">${minLabel}</label>
              <input type="number" min="1" value="${escapeHtml(minVal)}" onchange="updateRoutineDraftField(${idx}, '${minField}', this.value)" class="w-full px-2.5 py-1.5 rounded-lg bg-[#14142B] border border-[#25254A] focus:border-[#7C3AED] text-white outline-none" />
            </div>
            <div>
              <label class="block text-xs font-medium text-slate-300 mb-1">${maxLabel}</label>
              <input type="number" min="1" value="${escapeHtml(maxVal)}" onchange="updateRoutineDraftField(${idx}, '${maxField}', this.value)" class="w-full px-2.5 py-1.5 rounded-lg bg-[#14142B] border border-[#25254A] focus:border-[#7C3AED] text-white outline-none" />
            </div>
            <div>
              <label class="block text-xs font-medium text-slate-300 mb-1">${isBw ? 'Charge' : loadLabel}</label>
              ${isBw
                ? '<div class="w-full px-2.5 py-1.5 rounded-lg bg-[#14142B]/60 border border-[#25254A] text-slate-400 text-xs select-none">Poids du corps</div>'
                : `<input type="number" step="0.5" min="0" value="${escapeHtml(it.target_weight_kg ?? '')}" placeholder="Ex : 20" onchange="updateRoutineDraftField(${idx}, 'target_weight_kg', this.value)" class="w-full px-2.5 py-1.5 rounded-lg bg-[#14142B] border border-[#25254A] focus:border-[#7C3AED] text-white outline-none" />`}
            </div>
            <div>
              <label class="block text-xs font-medium text-slate-300 mb-1">Repos entre séries (s) <span class="text-cyan-300 font-normal">(${escapeHtml(restFormatted)})</span></label>
              <input type="number" min="0" value="${escapeHtml(it.rest_sec ?? 90)}" onchange="updateRoutineDraftField(${idx}, 'rest_sec', this.value); renderStrengthRoutines();" class="w-full px-2.5 py-1.5 rounded-lg bg-[#14142B] border border-[#25254A] focus:border-[#7C3AED] text-white outline-none" />
            </div>
          </div>
          <div>
            <label class="block text-xs font-medium text-slate-300 mb-1">Note / consigne (optionnel)</label>
            <input type="text" value="${escapeHtml(it.notes || '')}" placeholder="Ex : Descente contrôlée 3s, garder les coudes proches du corps" onchange="updateRoutineDraftField(${idx}, 'notes', this.value)" class="w-full px-2.5 py-1.5 rounded-lg bg-[#14142B] border border-[#25254A] focus:border-[#7C3AED] text-xs text-white outline-none" />
          </div>
        </div>
      `;
    }).join('');

    container.innerHTML = `
      <div class="bg-[#14142B] border border-[#25254A] rounded-2xl p-5 space-y-6">
        <div class="flex flex-wrap items-center justify-between gap-3">
          <h3 class="text-base font-bold text-white">${isNew ? 'Nouvelle routine de musculation' : 'Modifier la routine'}</h3>
          <div class="flex items-center gap-2">
            <button type="button" onclick="closeRoutineEditor()" class="px-3.5 py-2 rounded-xl text-xs bg-[#1E1E38] text-slate-300 hover:text-white">Annuler</button>
            <button type="button" onclick="saveRoutineDraftItems()" ${strengthRoutinesState.saving ? 'disabled' : ''} class="px-4 py-2 rounded-xl text-xs font-semibold bg-gradient-to-r from-[#7C3AED] to-[#2563FF] text-white disabled:opacity-50">${strengthRoutinesState.saving ? 'Enregistrement...' : 'Enregistrer la routine'}</button>
          </div>
        </div>

        <div id="strength-routine-error" class="hidden px-3 py-2 rounded-xl bg-rose-500/15 border border-rose-500/40 text-rose-200 text-xs"></div>

        <!-- Bloc 1 : Informations générales -->
        <section class="bg-[#1A1A34] border border-[#25254A] rounded-xl p-4 space-y-3">
          <div class="text-xs font-semibold uppercase tracking-wider text-violet-300">1. Informations générales</div>
          <div class="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
            <div>
              <label class="block text-xs font-medium text-slate-300 mb-1">Nom de la routine *</label>
              <input type="text" value="${escapeHtml(strengthRoutinesState.draftName)}" oninput="setRoutineDraftMeta('name', this.value)" placeholder="Ex : Full Body Maison, Haut du corps" class="w-full px-3 py-2 rounded-xl bg-[#14142B] border border-[#25254A] focus:border-[#7C3AED] text-white outline-none" />
              <p class="text-[11px] text-slate-400 mt-1">Donnez un nom court et reconnaissable.</p>
            </div>
            <div>
              <label class="block text-xs font-medium text-slate-300 mb-1">Description (optionnel)</label>
              <input type="text" value="${escapeHtml(strengthRoutinesState.draftDescription)}" oninput="setRoutineDraftMeta('description', this.value)" placeholder="Ex : 3× par semaine, haltères + poids du corps" class="w-full px-3 py-2 rounded-xl bg-[#14142B] border border-[#25254A] focus:border-[#7C3AED] text-white outline-none" />
              <p class="text-[11px] text-slate-400 mt-1">Objectif, fréquence ou matériel requis.</p>
            </div>
          </div>
        </section>

        <!-- Bloc 2 : Ajouter un exercice -->
        <section class="bg-[#1A1A34] border border-[#25254A] rounded-xl p-4 space-y-3">
          <div class="text-xs font-semibold uppercase tracking-wider text-violet-300">2. Ajouter un exercice</div>
          <div class="flex flex-col sm:flex-row gap-2">
            <input type="search" value="${escapeHtml(strengthRoutinesState.pickerSearch)}" oninput="setRoutinePickerSearch(this.value)" placeholder="Rechercher par nom..." class="sm:w-48 px-3 py-2 rounded-xl bg-[#14142B] border border-[#25254A] text-xs text-white outline-none" />
            <select id="strength-routine-picker-muscle" onchange="setRoutinePickerMuscle(this.value)" class="sm:w-44 px-3 py-2 rounded-xl bg-[#14142B] border border-[#25254A] text-xs text-white outline-none"></select>
            <select id="strength-routine-picker-select" class="flex-1 px-3 py-2 rounded-xl bg-[#14142B] border border-[#25254A] text-xs text-white outline-none"></select>
            <button type="button" onclick="addExerciseToRoutineDraftById()" class="px-4 py-2 rounded-xl text-xs font-semibold bg-violet-600/30 hover:bg-violet-600/45 text-violet-100 border border-violet-500/40 shrink-0">+ Ajouter à la suite</button>
          </div>
        </section>

        <!-- Bloc 3 : Enchaînement des exercices -->
        <section class="space-y-2.5">
          <div class="flex flex-wrap items-center justify-between gap-2">
            <div class="text-xs font-semibold uppercase tracking-wider text-violet-300">3. Enchaînement des exercices (${strengthRoutinesState.draftItems.length})</div>
            <span class="text-xs text-slate-400">Glissez ⠿ ou utilisez ↑ / ↓ pour réordonner</span>
          </div>
          <div id="strength-routine-rows" class="space-y-2.5"></div>
        </section>
      </div>
    `;
    const errEl = document.getElementById('strength-routine-error');
    if (errEl && strengthRoutinesState.errorMsg) {
      errEl.textContent = strengthRoutinesState.errorMsg;
      errEl.classList.remove('hidden');
    }
    const muscleSelectEl = document.getElementById('strength-routine-picker-muscle');
    if (muscleSelectEl) muscleSelectEl.innerHTML = muscleOptionsHtml;
    renderRoutinePickerOptions();
    const rowsEl = document.getElementById('strength-routine-rows');
    if (rowsEl) rowsEl.innerHTML = rowsHtml || '<p class="text-xs text-slate-400 bg-[#1E1E38]/50 border border-dashed border-[#25254A] rounded-xl p-6 text-center">Aucun exercice dans cette routine. Sélectionnez un exercice ci-dessus et cliquez sur « + Ajouter ».</p>';
    return;
  }

  const listHtml = strengthRoutinesState.routines.length
    ? strengthRoutinesState.routines.map((r) => {
        const items = r.items || [];
        const duration = estimateRoutineDurationMin(r);
        const muscleSet = new Set();
        items.forEach((it) => {
          const raw = it.muscle_groups_primary || '';
          raw.split(',').map((m) => m.trim()).filter(Boolean).forEach((m) => muscleSet.add(m));
        });
        const muscleBadges = Array.from(muscleSet).slice(0, 3).map((m) => `<span class="px-2 py-0.5 rounded-full text-[11px] bg-[#1E1E38] text-slate-300 border border-[#25254A]">${escapeHtml(m)}</span>`).join('');

        const previewHtml = items.length
          ? `<ol class="text-xs text-slate-300 space-y-1.5">${items.slice(0, 5).map((it, i) => `
              <li class="flex items-center justify-between gap-2 ${it.superset_group ? 'pl-2 border-l-2 border-[#22D3EE]' : ''}">
                <span class="truncate"><span class="text-slate-500 mr-1">${i + 1}.</span>${escapeHtml(it.exercise_name || 'Exercice')}${it.superset_group ? ' <span class="text-[10px] text-cyan-300">(Superset)</span>' : ''}</span>
                <span class="shrink-0 text-[11px] text-slate-400 font-mono">${escapeHtml(formatRoutineItemPrescription(it))}</span>
              </li>`).join('')}${items.length > 5 ? `<li class="text-slate-500 text-[11px]">+ ${items.length - 5} autre(s)...</li>` : ''}</ol>`
          : '<p class="text-xs text-slate-500 italic">Aucun exercice configuré</p>';

        return `
          <article class="bg-[#14142B] border border-[#25254A] hover:border-violet-500/40 rounded-2xl p-5 flex flex-col justify-between gap-4 transition-all">
            <div class="space-y-3">
              <div class="space-y-1.5">
                <h3 class="text-base font-bold text-white">${escapeHtml(r.name)}</h3>
                ${r.description ? `<p class="text-xs text-slate-400">${escapeHtml(r.description)}</p>` : ''}
                <div class="flex flex-wrap items-center gap-1.5 pt-0.5">
                  <span class="px-2.5 py-0.5 rounded-full text-[11px] bg-violet-500/20 text-violet-200">${escapeHtml(items.length)} exercice${items.length > 1 ? 's' : ''}</span>
                  <span class="px-2.5 py-0.5 rounded-full text-[11px] bg-cyan-500/15 text-cyan-200">~${escapeHtml(duration)} min</span>
                  ${muscleBadges}
                </div>
              </div>
              ${previewHtml}
            </div>
            <div class="flex items-center gap-2 pt-3 border-t border-[#25254A]">
              <button type="button" onclick="startStrengthSession('${escapeHtml(r.id)}')" class="flex-1 px-3.5 py-2 rounded-xl text-xs font-semibold bg-gradient-to-r from-[#7C3AED] to-[#2563FF] text-white hover:opacity-95">Démarrer la séance</button>
              <button type="button" onclick="openRoutineEditor('${escapeHtml(r.id)}')" class="px-3 py-2 rounded-xl text-xs font-medium bg-[#1E1E38] text-slate-200 border border-[#25254A] hover:border-violet-500/40">Modifier</button>
              <button type="button" onclick="deleteStrengthRoutine('${escapeHtml(r.id)}')" class="p-2 rounded-xl text-xs bg-rose-500/10 text-rose-300 hover:bg-rose-500/20" title="Supprimer la routine" aria-label="Supprimer la routine">
                <svg class="w-4 h-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="3 6 5 6 21 6"></polyline><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"></path><line x1="10" y1="11" x2="10" y2="17"></line><line x1="14" y1="11" x2="14" y2="17"></line></svg>
              </button>
            </div>
          </article>
        `;
      }).join('')
    : `<div class="col-span-full bg-[#14142B] border border-[#25254A] rounded-2xl p-8 text-center space-y-4">
         <p class="text-sm text-slate-300">Aucune routine de musculation configurée.</p>
         <div class="flex flex-wrap items-center justify-center gap-3">
           <button type="button" onclick="openNewRoutineBuilder()" class="px-4 py-2.5 rounded-xl text-xs font-semibold bg-gradient-to-r from-[#7C3AED] to-[#2563FF] text-white">+ Créer ma routine</button>
           <button type="button" onclick="seedDefaultFullBodyRoutine()" class="px-4 py-2.5 rounded-xl text-xs font-medium bg-[#1E1E38] text-violet-200 border border-violet-500/30 hover:bg-[#26264A]">Charger la séance Full Body</button>
         </div>
       </div>`;

  container.innerHTML = `
    <div class="flex flex-wrap items-center justify-between gap-2">
      <h2 class="text-base font-bold text-white">Mes Routines</h2>
      <div class="flex flex-wrap items-center gap-2">
        <button type="button" onclick="openNewRoutineBuilder()" class="px-3.5 py-2 rounded-xl text-xs font-semibold bg-gradient-to-r from-[#7C3AED] to-[#2563FF] text-white shadow-sm hover:opacity-95">+ Nouvelle routine</button>
        <button type="button" onclick="seedDefaultFullBodyRoutine()" class="px-3 py-2 rounded-xl text-xs bg-[#1E1E38] text-violet-200 border border-violet-500/30 hover:bg-[#26264A]">Charger la séance Full Body</button>
      </div>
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
window.deleteStrengthRoutine = deleteStrengthRoutine;
window.startStrengthSession = startStrengthSession;
window.quickStartStrengthSession = quickStartStrengthSession;
window.openNewRoutineBuilder = openNewRoutineBuilder;
window.openRoutineEditor = openRoutineEditor;
window.closeRoutineEditor = closeRoutineEditor;
window.setRoutineDraftMeta = setRoutineDraftMeta;
window.setRoutinePickerSearch = setRoutinePickerSearch;
window.setRoutinePickerMuscle = setRoutinePickerMuscle;
window.formatRestMinSec = formatRestMinSec;
window.formatRoutineItemPrescription = formatRoutineItemPrescription;
window.addExerciseToRoutineDraftById = addExerciseToRoutineDraftById;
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
