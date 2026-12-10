/**
 * VitalTrack — Mode Séance Live & Chronos (BALI-365)
 */

const liveSessionState = {
  session: null,
  timerInterval: null,
  paused: false,
  pauseStartedAt: null,
  totalPausedMs: 0,
  restEndTimestamp: null,
  restDurationSec: 0,
  restInterval: null,
  restMuted: false,
  isoTimers: {},
};

async function apiJson(url, options = {}) {
  const headers = { ...(options.headers || {}) };
  if (options.body && !headers['Content-Type']) {
    headers['Content-Type'] = 'application/json';
  }
  const res = await window.apiFetch(url, { ...options, headers });
  if (res && typeof res.json === 'function') {
    if (!res.ok) {
      const errText = await res.text().catch(() => '');
      throw new Error(errText || `HTTP ${res.status}`);
    }
    return res.json();
  }
  return res;
}

function clearAllIsoTimers() {
  Object.keys(liveSessionState.isoTimers).forEach((k) => {
    clearInterval(liveSessionState.isoTimers[k].interval);
    delete liveSessionState.isoTimers[k];
  });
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

function formatDurationMMSS(totalSec) {
  const s = Math.max(0, Math.floor(totalSec));
  const mins = Math.floor(s / 60);
  const secs = s % 60;
  return `${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}`;
}

function playRestBeep() {
  if (liveSessionState.restMuted) return;
  try {
    const AudioCtx = window.AudioContext || window.webkitAudioContext;
    if (!AudioCtx) return;
    const ctx = new AudioCtx();
    [880, 1100].forEach((freq, idx) => {
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = 'sine';
      osc.frequency.setValueAtTime(freq, ctx.currentTime + idx * 0.18);
      gain.gain.setValueAtTime(0.25, ctx.currentTime + idx * 0.18);
      gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + idx * 0.18 + 0.16);
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start(ctx.currentTime + idx * 0.18);
      osc.stop(ctx.currentTime + idx * 0.18 + 0.17);
    });
    setTimeout(() => ctx.close().catch(() => {}), 500);
  } catch {
    // AudioContext bloqué
  }
}

function triggerRestAlert() {
  playRestBeep();
  if (typeof navigator !== 'undefined' && typeof navigator.vibrate === 'function') {
    try {
      navigator.vibrate([200, 100, 200]);
    } catch {
      // Ignore
    }
  }
  const bar = document.getElementById('strength-rest-bar');
  if (bar) {
    bar.classList.add('ring-2', 'ring-emerald-400', 'bg-emerald-950/90');
    setTimeout(() => {
      bar.classList.remove('ring-2', 'ring-emerald-400', 'bg-emerald-950/90');
    }, 1500);
  }
}

function updateLiveBadge(active) {
  const badge = document.getElementById('strength-live-badge');
  if (badge) badge.classList.toggle('hidden', !active);
}

async function checkActiveStrengthSession() {
  try {
    const list = await apiJson('/api/strength/sessions?status=in_progress&limit=1');
    const items = Array.isArray(list) ? list : (list?.items || list?.sessions || []);
    if (items.length > 0) {
      const full = await apiJson(`/api/strength/sessions/${items[0].id}`);
      liveSessionState.session = full;
      updateLiveBadge(true);
      startGlobalSessionClock();
      renderLiveStrengthSession();
      return full;
    }
  } catch (err) {
    console.warn('[LiveSession] Vérification séance active:', err);
  }
  updateLiveBadge(false);
  return null;
}

async function startLiveStrengthSession(routineId = null, title = null) {
  try {
    clearAllIsoTimers();
    const payload = {};
    if (routineId) payload.routine_id = Number(routineId);
    if (title) payload.title = title;
    const session = await apiJson('/api/strength/sessions/start', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
    liveSessionState.session = session;
    liveSessionState.paused = false;
    liveSessionState.totalPausedMs = 0;
    liveSessionState.pauseStartedAt = null;
    updateLiveBadge(true);
    startGlobalSessionClock();
    renderLiveStrengthSession();
    if (typeof window.showToast === 'function') {
      window.showToast(`Séance "${session.title || 'Musculation'}" démarrée`, 'success');
    }
    return session;
  } catch (err) {
    console.error('[LiveSession] Erreur démarrage:', err);
    if (typeof window.showToast === 'function') {
      window.showToast('Impossible de démarrer la séance', 'error');
    }
    return null;
  }
}

function getElapsedSessionSec() {
  const sess = liveSessionState.session;
  if (!sess || !sess.started_at) return 0;
  const raw = String(sess.started_at);
  const iso = raw.includes('T') || raw.endsWith('Z') ? raw : `${raw.replace(' ', 'T')}Z`;
  const startMs = Date.parse(iso);
  if (Number.isNaN(startMs)) return 0;
  const nowMs = liveSessionState.paused && liveSessionState.pauseStartedAt
    ? liveSessionState.pauseStartedAt
    : Date.now();
  return Math.max(0, Math.floor((nowMs - startMs - liveSessionState.totalPausedMs) / 1000));
}

function startGlobalSessionClock() {
  if (liveSessionState.timerInterval) clearInterval(liveSessionState.timerInterval);
  liveSessionState.timerInterval = setInterval(() => {
    const el = document.getElementById('strength-live-clock');
    if (el) el.textContent = formatDurationMMSS(getElapsedSessionSec());
  }, 1000);
}

function toggleLiveSessionPause() {
  if (!liveSessionState.session) return;
  if (liveSessionState.paused) {
    if (liveSessionState.pauseStartedAt) {
      liveSessionState.totalPausedMs += Date.now() - liveSessionState.pauseStartedAt;
    }
    liveSessionState.paused = false;
    liveSessionState.pauseStartedAt = null;
  } else {
    liveSessionState.paused = true;
    liveSessionState.pauseStartedAt = Date.now();
  }
  renderLiveStrengthSession();
}

function startRestTimer(seconds) {
  const sec = Number(seconds) || 60;
  if (sec <= 0) return;
  liveSessionState.restDurationSec = sec;
  liveSessionState.restEndTimestamp = Date.now() + sec * 1000;
  if (liveSessionState.restInterval) clearInterval(liveSessionState.restInterval);
  renderRestBar();
  liveSessionState.restInterval = setInterval(() => {
    const remaining = Math.ceil((liveSessionState.restEndTimestamp - Date.now()) / 1000);
    if (remaining <= 0) {
      clearInterval(liveSessionState.restInterval);
      liveSessionState.restInterval = null;
      liveSessionState.restEndTimestamp = null;
      renderRestBar();
      triggerRestAlert();
    } else {
      const timeEl = document.getElementById('strength-rest-remaining');
      if (timeEl) timeEl.textContent = formatDurationMMSS(remaining);
    }
  }, 250);
}

function adjustRestTimer(deltaSec) {
  if (!liveSessionState.restEndTimestamp) return;
  liveSessionState.restEndTimestamp += deltaSec * 1000;
  const remaining = Math.ceil((liveSessionState.restEndTimestamp - Date.now()) / 1000);
  if (remaining <= 0) {
    skipRestTimer();
  } else {
    const timeEl = document.getElementById('strength-rest-remaining');
    if (timeEl) timeEl.textContent = formatDurationMMSS(remaining);
  }
}

function skipRestTimer() {
  if (liveSessionState.restInterval) clearInterval(liveSessionState.restInterval);
  liveSessionState.restInterval = null;
  liveSessionState.restEndTimestamp = null;
  renderRestBar();
}

function toggleRestMute() {
  liveSessionState.restMuted = !liveSessionState.restMuted;
  renderRestBar();
}

function renderRestBar() {
  let bar = document.getElementById('strength-rest-bar');
  if (!liveSessionState.restEndTimestamp) {
    if (bar) bar.classList.add('hidden');
    return;
  }
  if (!bar) {
    bar = document.createElement('div');
    bar.id = 'strength-rest-bar';
    bar.className = 'fixed bottom-20 md:bottom-6 left-1/2 -translate-x-1/2 z-50 w-[92%] max-w-md rounded-2xl bg-[#14142B]/95 border border-violet-500/40 shadow-2xl px-4 py-3 flex items-center justify-between gap-3 backdrop-blur-md transition-all';
    document.body.appendChild(bar);
  }
  bar.classList.remove('hidden');
  const remaining = escapeHtml(formatDurationMMSS(Math.max(0, Math.ceil((liveSessionState.restEndTimestamp - Date.now()) / 1000))));
  const muteIcon = liveSessionState.restMuted ? '🔇' : '🔊';
  bar.innerHTML = `
    <div class="flex items-center gap-2.5">
      <span class="w-2.5 h-2.5 rounded-full bg-violet-400 animate-pulse"></span>
      <div>
        <div class="text-[11px] uppercase tracking-wider text-slate-400">Repos</div>
        <div id="strength-rest-remaining" class="text-xl font-bold text-white tabular-nums">00:00</div>
      </div>
    </div>
    <div class="flex items-center gap-1.5">
      <button type="button" onclick="adjustRestTimer(-15)" class="px-2.5 py-1.5 rounded-lg bg-[#1E1E38] hover:bg-[#2A2A4D] text-xs font-medium text-slate-200">-15s</button>
      <button type="button" onclick="adjustRestTimer(15)" class="px-2.5 py-1.5 rounded-lg bg-[#1E1E38] hover:bg-[#2A2A4D] text-xs font-medium text-slate-200">+15s</button>
      <button type="button" onclick="toggleRestMute()" class="px-2 py-1.5 rounded-lg bg-[#1E1E38] hover:bg-[#2A2A4D] text-xs text-slate-300" title="Muet">${escapeHtml(muteIcon)}</button>
      <button type="button" onclick="skipRestTimer()" class="px-3 py-1.5 rounded-lg bg-violet-600 hover:bg-violet-500 text-xs font-semibold text-white">Passer</button>
    </div>
  `;
  const remEl = document.getElementById('strength-rest-remaining');
  if (remEl) remEl.textContent = remaining;
}

function shouldTriggerRestAfterSet(setObj) {
  const sess = liveSessionState.session;
  if (!sess || !Array.isArray(sess.sets)) return 60;
  const group = setObj.superset_group;
  if (!group) return Number(setObj.rest_sec) || 90;
  const sameRound = sess.sets.filter((s) => s.superset_group === group && s.set_number === setObj.set_number);
  const idx = sameRound.findIndex((s) => s.id === setObj.id);
  if (idx >= 0 && idx < sameRound.length - 1) return 0;
  return Number(setObj.rest_sec) || 60;
}

async function patchSessionSet(setId, patch) {
  const sess = liveSessionState.session;
  if (!sess) return;
  try {
    const updated = await apiJson(`/api/strength/sessions/${sess.id}/sets/${setId}`, {
      method: 'PATCH',
      body: JSON.stringify(patch),
    });
    if (updated && updated.sets) {
      liveSessionState.session = { ...sess, ...updated };
    } else {
      const target = sess.sets.find((s) => s.id === setId);
      if (target) Object.assign(target, patch);
    }
    renderLiveStrengthSession();
  } catch (err) {
    console.error('[LiveSession] Erreur PATCH set:', err);
    if (typeof window.showToast === 'function') window.showToast('Erreur sauvegarde série', 'error');
  }
}

function stepSetField(setId, field, delta) {
  const sess = liveSessionState.session;
  if (!sess) return;
  const s = sess.sets.find((x) => x.id === Number(setId));
  if (!s) return;
  const current = Number(s[field] ?? 0);
  const next = Math.max(0, Math.round((current + delta) * 10) / 10);
  s[field] = next;
  patchSessionSet(s.id, { [field]: next });
}

function toggleSetCompleted(setId) {
  const sess = liveSessionState.session;
  if (!sess) return;
  const s = sess.sets.find((x) => x.id === Number(setId));
  if (!s) return;
  const nextCompleted = !s.completed;
  patchSessionSet(s.id, {
    completed: nextCompleted,
    actual_weight_kg: s.actual_weight_kg ?? s.planned_weight_kg ?? s.target_weight_kg ?? 0,
    actual_reps: s.actual_reps ?? s.planned_reps_min ?? s.planned_reps_max ?? s.target_reps ?? 0,
    actual_duration_sec: s.actual_duration_sec ?? s.planned_duration_sec ?? s.target_duration_sec ?? 0,
  });
  if (nextCompleted) {
    const restSec = shouldTriggerRestAfterSet(s);
    if (restSec > 0) startRestTimer(restSec);
  }
}

async function addSetToExercise(exerciseId) {
  const sess = liveSessionState.session;
  if (!sess) return;
  const exId = Number(exerciseId);
  const exSets = sess.sets.filter((s) => s.exercise_id === exId);
  const last = exSets[exSets.length - 1] || {};
  try {
    const res = await apiJson(`/api/strength/sessions/${sess.id}/sets`, {
      method: 'POST',
      body: JSON.stringify({
        exercise_id: exId,
        set_number: exSets.length + 1,
        superset_group: last.superset_group || null,
        target_reps: last.planned_reps_min ?? last.planned_reps_max ?? last.target_reps ?? 10,
        target_duration_sec: last.planned_duration_sec ?? last.target_duration_sec ?? null,
        target_weight_kg: last.planned_weight_kg ?? last.target_weight_kg ?? 0,
        actual_reps: last.actual_reps ?? last.planned_reps_min ?? last.target_reps ?? 10,
        actual_duration_sec: last.actual_duration_sec ?? last.planned_duration_sec ?? last.target_duration_sec ?? null,
        actual_weight_kg: last.actual_weight_kg ?? last.planned_weight_kg ?? last.target_weight_kg ?? 0,
        completed: false,
      }),
    });
    if (res && res.session) {
      liveSessionState.session = { ...sess, ...res.session };
    }
    renderLiveStrengthSession();
  } catch (err) {
    console.error('[LiveSession] Erreur ajout série:', err);
  }
}

function toggleIsometricTimer(setId, minSec = 30, maxSec = 45) {
  const id = Number(setId);
  const active = liveSessionState.isoTimers[id];
  if (active) {
    clearInterval(active.interval);
    const elapsed = Math.max(1, Math.round((Date.now() - active.startTs) / 1000));
    delete liveSessionState.isoTimers[id];
    patchSessionSet(id, { actual_duration_sec: elapsed, completed: true });
    const s = liveSessionState.session?.sets?.find((x) => x.id === id);
    if (s) {
      const restSec = shouldTriggerRestAfterSet(s);
      if (restSec > 0) startRestTimer(restSec);
    }
    return;
  }

  const startTs = Date.now();
  const interval = setInterval(() => {
    const sec = Math.floor((Date.now() - startTs) / 1000);
    const el = document.getElementById(`iso-timer-${id}`);
    if (el) {
      el.textContent = `${sec}s`;
      if (sec >= maxSec) {
        el.className = 'text-sm font-bold text-amber-400 tabular-nums';
      } else if (sec >= minSec) {
        el.className = 'text-sm font-bold text-emerald-400 tabular-nums';
      } else {
        el.className = 'text-sm font-bold text-white tabular-nums';
      }
    }
  }, 200);
  liveSessionState.isoTimers[id] = { startTs, interval, minSec, maxSec };
  renderLiveStrengthSession();
}

function groupSessionExercises(sets) {
  const map = new Map();
  (sets || []).forEach((s) => {
    const key = String(s.exercise_id);
    if (!map.has(key)) {
      map.set(key, {
        exercise_id: s.exercise_id,
        name: s.exercise_name || `Exercice #${s.exercise_id}`,
        load_mode: s.load_mode || 'total_kg',
        metric_type: s.metric_type || 'reps',
        cues: s.cues || '',
        superset_group: s.superset_group || null,
        sets: [],
      });
    }
    map.get(key).sets.push(s);
  });
  return Array.from(map.values());
}

function openFinishSessionModal() {
  const sess = liveSessionState.session;
  if (!sess) return;
  const durationMin = Math.max(1, Math.round(getElapsedSessionSec() / 60));
  let tonnage = 0;
  (sess.sets || []).forEach((s) => {
    if (s.completed) {
      tonnage += (Number(s.actual_weight_kg) || 0) * (Number(s.actual_reps) || 0);
    }
  });
  const estKcal = Math.max(30, Math.round(durationMin * 5.5));

  let modal = document.getElementById('strength-finish-modal');
  if (!modal) {
    modal = document.createElement('div');
    modal.id = 'strength-finish-modal';
    modal.className = 'fixed inset-0 z-50 flex items-center justify-center bg-black/70 backdrop-blur-sm p-4';
    document.body.appendChild(modal);
  }
  modal.classList.remove('hidden');
  modal.innerHTML = `
    <div class="w-full max-w-md rounded-2xl bg-[#14142B] border border-white/10 p-5 space-y-4 shadow-2xl">
      <div class="flex items-center justify-between">
        <h3 class="text-lg font-bold text-white">Clôturer la séance</h3>
        <button type="button" onclick="document.getElementById('strength-finish-modal').classList.add('hidden')" class="text-slate-400 hover:text-white">✕</button>
      </div>
      <div class="grid grid-cols-2 gap-3 text-center">
        <div class="rounded-xl bg-[#1E1E38] p-3">
          <div class="text-xs text-slate-400">Durée</div>
          <div class="text-lg font-bold text-white">${escapeHtml(durationMin)} min</div>
        </div>
        <div class="rounded-xl bg-[#1E1E38] p-3">
          <div class="text-xs text-slate-400">Tonnage total</div>
          <div class="text-lg font-bold text-violet-300">${escapeHtml(Math.round(tonnage))} kg</div>
        </div>
      </div>
      <div>
        <label class="block text-xs text-slate-400 mb-1">Calories estimées (kcal)</label>
        <input id="finish-session-kcal" type="number" value="${escapeHtml(estKcal)}" min="0" class="w-full rounded-xl bg-[#0D0D1A] border border-white/10 px-3 py-2 text-sm text-white" />
      </div>
      <div>
        <label class="block text-xs text-slate-400 mb-1">Notes de séance</label>
        <textarea id="finish-session-notes" rows="2" placeholder="Sensations, PR, énergie..." class="w-full rounded-xl bg-[#0D0D1A] border border-white/10 px-3 py-2 text-sm text-white"></textarea>
      </div>
      <label class="flex items-center gap-2 text-sm text-slate-200 cursor-pointer">
        <input id="finish-log-activity" type="checkbox" checked class="rounded border-white/20 bg-[#0D0D1A] text-violet-500" />
        <span>Enregistrer dans Activité (durée + kcal)</span>
      </label>
      <label class="flex items-center gap-2 text-sm text-slate-200 cursor-pointer">
        <input id="finish-sync-weights" type="checkbox" class="rounded border-white/20 bg-[#0D0D1A] text-violet-500" />
        <span>Mettre à jour les poids cibles de la routine</span>
      </label>
      <div class="flex justify-end gap-2 pt-2">
        <button type="button" onclick="document.getElementById('strength-finish-modal').classList.add('hidden')" class="px-4 py-2 rounded-xl bg-[#1E1E38] text-sm text-slate-300">Annuler</button>
        <button type="button" data-action="confirm-finish" data-duration="${escapeHtml(durationMin)}" class="px-4 py-2 rounded-xl bg-gradient-to-r from-[#7C3AED] to-[#2563FF] text-sm font-semibold text-white">Valider la séance</button>
      </div>
    </div>
  `;
  modal.querySelector('[data-action="confirm-finish"]')?.addEventListener('click', (e) => {
    confirmFinishStrengthSession(Number(e.currentTarget.dataset.duration));
  });
}

async function confirmFinishStrengthSession(durationMin) {
  const sess = liveSessionState.session;
  if (!sess) return;
  const kcal = Number(document.getElementById('finish-session-kcal')?.value) || 0;
  const notes = document.getElementById('finish-session-notes')?.value || '';
  const logActivity = Boolean(document.getElementById('finish-log-activity')?.checked);
  const syncWeights = Boolean(document.getElementById('finish-sync-weights')?.checked);

  try {
    await apiJson(`/api/strength/sessions/${sess.id}/finish`, {
      method: 'POST',
      body: JSON.stringify({
        duration_minutes: durationMin,
        estimated_kcal: kcal,
        notes,
        log_activity: logActivity,
        sync_routine_weights: syncWeights,
      }),
    });
    clearAllIsoTimers();
    document.getElementById('strength-finish-modal')?.classList.add('hidden');
    if (liveSessionState.timerInterval) clearInterval(liveSessionState.timerInterval);
    skipRestTimer();
    liveSessionState.session = null;
    updateLiveBadge(false);
    renderLiveStrengthSession();
    if (typeof window.showToast === 'function') window.showToast('Séance enregistrée !', 'success');
    if (typeof window.loadDashboardData === 'function') window.loadDashboardData();
    if (typeof window.switchStrengthSubtab === 'function') window.switchStrengthSubtab('progression');
  } catch (err) {
    console.error('[LiveSession] Erreur clôture:', err);
    if (typeof window.showToast === 'function') window.showToast('Erreur lors de la clôture', 'error');
  }
}

function handleLivePanelClick(e) {
  const btn = e.target.closest('[data-action]');
  if (!btn) return;
  const action = btn.dataset.action;
  const setId = btn.dataset.setId;
  const exId = btn.dataset.exId;
  if (action === 'weight-dec') stepSetField(setId, 'actual_weight_kg', -0.5);
  else if (action === 'weight-inc') stepSetField(setId, 'actual_weight_kg', 0.5);
  else if (action === 'reps-dec') stepSetField(setId, 'actual_reps', -1);
  else if (action === 'reps-inc') stepSetField(setId, 'actual_reps', 1);
  else if (action === 'toggle-set') toggleSetCompleted(setId);
  else if (action === 'toggle-iso') toggleIsometricTimer(setId, 30, 45);
  else if (action === 'add-set') addSetToExercise(exId);
}

function renderLiveStrengthSession() {
  const container = document.getElementById('strength-panel-live');
  if (!container) return;
  if (!container.dataset.boundClick) {
    container.addEventListener('click', handleLivePanelClick);
    container.dataset.boundClick = '1';
  }
  const sess = liveSessionState.session;
  if (!sess) {
    container.innerHTML = `
      <div class="rounded-2xl bg-[#14142B]/80 border border-white/10 p-8 text-center space-y-3">
        <div class="text-slate-300 font-medium">Aucune séance en cours</div>
        <p class="text-xs text-slate-400">Lancez une routine depuis l'onglet Mes Routines ou démarrez une séance libre.</p>
        <button type="button" onclick="startLiveStrengthSession(null, 'Séance libre')" class="px-4 py-2 rounded-xl bg-gradient-to-r from-[#7C3AED] to-[#2563FF] text-xs font-semibold text-white">+ Séance libre</button>
      </div>
    `;
    return;
  }

  const groups = groupSessionExercises(sess.sets || []);
  const progressionMap = sess.progression || {};
  const lastPerfMap = sess.last_perf || {};
  const sugMap = sess.progression_suggestion || {};

  const formatLastPerfSummary = (setsArr, metricType) => {
    if (!Array.isArray(setsArr) || !setsArr.length) return '';
    if (metricType === 'duration_sec') {
      return setsArr.map((x) => `${x.actual_duration_sec ?? 0}s`).join(', ');
    }
    const w = setsArr[0]?.actual_weight_kg;
    const reps = setsArr.map((x) => x.actual_reps ?? 0).join(', ');
    return w != null && Number(w) > 0 ? `${w} kg × ${reps}` : `${reps} reps`;
  };

  const exercisesHtml = groups.map((ex) => {
    const key = String(ex.exercise_id);
    const prog = progressionMap[key] || {};
    const lastSummary = prog.last_summary || formatLastPerfSummary(lastPerfMap[key], ex.metric_type);
    const rawSug = sugMap[key];
    const sugText = prog.suggestion || (typeof rawSug === 'string' ? rawSug : (rawSug?.reason || rawSug?.message || rawSug?.label || rawSug?.suggestion || ''));
    const lastPerf = lastSummary ? `<span class="text-xs text-slate-400">Dernière : ${escapeHtml(lastSummary)}</span>` : '';
    const sugBadge = sugText ? `<span class="px-2 py-0.5 rounded-full text-[11px] font-medium bg-emerald-500/20 text-emerald-300 border border-emerald-500/30">${escapeHtml(sugText)}</span>` : '';
    const loadBadge = (ex.load_mode === 'per_hand_kg' || ex.load_mode === 'per_hand')
      ? '<span class="px-1.5 py-0.5 rounded bg-violet-500/20 text-violet-300 text-[10px]">kg/main</span>'
      : ((ex.metric_type === 'reps_per_side' || ex.load_mode === 'per_side')
        ? '<span class="px-1.5 py-0.5 rounded bg-violet-500/20 text-violet-300 text-[10px]">/bras</span>'
        : '');
    const supersetBadge = ex.superset_group ? `<span class="px-1.5 py-0.5 rounded bg-amber-500/20 text-amber-300 text-[10px]">Superset ${escapeHtml(ex.superset_group)}</span>` : '';

    const setsHtml = ex.sets.map((s) => {
      const isIso = ex.metric_type === 'duration_sec';
      const isoRunning = Boolean(liveSessionState.isoTimers[s.id]);
      const weightVal = s.actual_weight_kg ?? s.planned_weight_kg ?? s.target_weight_kg ?? 0;
      const repsVal = s.actual_reps ?? s.planned_reps_min ?? s.planned_reps_max ?? s.target_reps ?? 0;
      const durVal = s.actual_duration_sec ?? s.planned_duration_sec ?? s.target_duration_sec ?? 30;
      const sid = escapeHtml(s.id);

      return `
        <div class="flex flex-wrap items-center justify-between gap-2 rounded-xl px-3 py-2 ${s.completed ? 'bg-emerald-950/30 border border-emerald-500/30' : 'bg-[#0D0D1A]/80 border border-white/5'}">
          <div class="flex items-center gap-2">
            <span class="w-6 h-6 rounded-full bg-[#1E1E38] text-xs font-bold text-slate-300 flex items-center justify-center">${escapeHtml(s.set_number)}</span>
            <div class="flex items-center gap-1">
              <button type="button" data-action="weight-dec" data-set-id="${sid}" class="w-7 h-7 rounded-lg bg-[#1E1E38] text-xs text-slate-300">-</button>
              <span class="min-w-[54px] text-center text-sm font-semibold text-white tabular-nums">${escapeHtml(weightVal)} kg</span>
              <button type="button" data-action="weight-inc" data-set-id="${sid}" class="w-7 h-7 rounded-lg bg-[#1E1E38] text-xs text-slate-300">+</button>
            </div>
          </div>
          ${isIso ? `
            <div class="flex items-center gap-2">
              <span id="iso-timer-${sid}" class="text-sm font-bold text-white tabular-nums">${escapeHtml(durVal)}s</span>
              <button type="button" data-action="toggle-iso" data-set-id="${sid}" class="px-3 py-1 rounded-lg text-xs font-semibold ${isoRunning ? 'bg-rose-600 text-white' : 'bg-violet-600 text-white'}">${isoRunning ? 'Stop' : 'Go'}</button>
            </div>
          ` : `
            <div class="flex items-center gap-1">
              <button type="button" data-action="reps-dec" data-set-id="${sid}" class="w-7 h-7 rounded-lg bg-[#1E1E38] text-xs text-slate-300">-</button>
              <span class="min-w-[48px] text-center text-sm font-semibold text-white tabular-nums">${escapeHtml(repsVal)} reps</span>
              <button type="button" data-action="reps-inc" data-set-id="${sid}" class="w-7 h-7 rounded-lg bg-[#1E1E38] text-xs text-slate-300">+</button>
            </div>
          `}
          <button type="button" data-action="toggle-set" data-set-id="${sid}" class="px-3 py-1.5 rounded-lg text-xs font-semibold ${s.completed ? 'bg-emerald-500 text-white' : 'bg-[#1E1E38] text-slate-300 hover:bg-violet-600 hover:text-white'}">${s.completed ? '✓ Fait' : 'Valider'}</button>
        </div>
      `;
    }).join('');

    return `
      <div class="rounded-2xl bg-[#14142B]/90 border border-white/10 p-4 space-y-3">
        <div class="flex flex-wrap items-center justify-between gap-2">
          <div class="flex items-center gap-2 flex-wrap">
            <h4 class="text-base font-bold text-white">${escapeHtml(ex.name)}</h4>
            ${loadBadge}
            ${supersetBadge}
            ${sugBadge}
          </div>
          ${lastPerf}
        </div>
        ${ex.cues ? `<details class="text-xs text-slate-400"><summary class="cursor-pointer hover:text-slate-200">Conseils d'exécution / posture</summary><p class="mt-1 pl-2 border-l border-violet-500/40">${escapeHtml(ex.cues)}</p></details>` : ''}
        <div class="flex items-center justify-between gap-2 px-3 text-[11px] font-medium text-slate-400">
          <div class="flex items-center gap-6">
            <span>Série</span>
            <span>${ex.load_mode === 'per_hand_kg' ? 'Charge (kg/main)' : 'Charge (kg)'}</span>
          </div>
          <div class="flex items-center gap-8">
            <span>${isIso ? 'Durée (s)' : 'Reps'}</span>
            <span>Fait</span>
          </div>
        </div>
        <div class="space-y-2">${setsHtml}</div>
        <button type="button" data-action="add-set" data-ex-id="${escapeHtml(ex.exercise_id)}" class="text-xs text-violet-400 hover:text-violet-300 font-medium">+ Ajouter une série</button>
      </div>
    `;
  }).join('');

  const clockStr = escapeHtml(formatDurationMMSS(getElapsedSessionSec()));
  const pauseLabel = liveSessionState.paused ? 'Reprendre' : 'Pause';
  container.innerHTML = `
    <div class="flex flex-wrap items-center justify-between gap-3 rounded-2xl bg-[#14142B] border border-violet-500/30 p-4">
      <div>
        <div class="text-xs text-violet-300 uppercase tracking-wider font-semibold">Séance en cours</div>
        <h3 class="text-lg font-bold text-white">${escapeHtml(sess.title || 'Séance')}</h3>
      </div>
      <div class="flex items-center gap-3">
        <div id="strength-live-clock" class="text-2xl font-bold text-white tabular-nums">00:00</div>
        <button type="button" onclick="toggleLiveSessionPause()" class="px-3 py-1.5 rounded-xl bg-[#1E1E38] text-xs font-medium text-slate-200">${escapeHtml(pauseLabel)}</button>
        <button type="button" onclick="openFinishSessionModal()" class="px-4 py-2 rounded-xl bg-gradient-to-r from-emerald-500 to-teal-600 text-xs font-semibold text-white">Terminer</button>
      </div>
    </div>
    <div id="strength-live-exercises" class="space-y-4"></div>
  `;
  const clockEl = document.getElementById('strength-live-clock');
  if (clockEl) clockEl.textContent = clockStr;
  const exContainer = document.getElementById('strength-live-exercises');
  if (exContainer) exContainer.innerHTML = exercisesHtml;
}

if (typeof window !== 'undefined') {
  window.checkActiveStrengthSession = checkActiveStrengthSession;
  window.startLiveStrengthSession = startLiveStrengthSession;
  window.toggleLiveSessionPause = toggleLiveSessionPause;
  window.stepSetField = stepSetField;
  window.toggleSetCompleted = toggleSetCompleted;
  window.addSetToExercise = addSetToExercise;
  window.toggleIsometricTimer = toggleIsometricTimer;
  window.adjustRestTimer = adjustRestTimer;
  window.skipRestTimer = skipRestTimer;
  window.toggleRestMute = toggleRestMute;
  window.openFinishSessionModal = openFinishSessionModal;
  window.confirmFinishStrengthSession = confirmFinishStrengthSession;
  window.renderLiveStrengthSession = renderLiveStrengthSession;
}
