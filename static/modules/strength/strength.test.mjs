import { describe, it, expect } from 'vitest';
import fs from 'node:fs';
import path from 'node:path';
import vm from 'node:vm';
import { fileURLToPath } from 'node:url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

function loadScriptIntoWindow(relPath) {
  const fullPath = path.resolve(__dirname, relPath);
  const code = fs.readFileSync(fullPath, 'utf8');
  const ctx = {
    window: {},
    document: { getElementById: () => null },
    console,
  };
  ctx.window = ctx;
  vm.runInNewContext(code, ctx, { filename: relPath });
  return ctx;
}

describe('Strength Catalog & Routines', () => {
  it('filters exercises by search and muscle group', () => {
    const ctx = loadScriptIntoWindow('./catalog.js');
    const exercises = [
      { id: '1', name: 'Développé couché', primary_muscles: ['Pectoraux'], secondary_muscles: ['Triceps'], equipment: 'Barre' },
      { id: '2', name: 'Squat', primary_muscles: ['Quadriceps'], secondary_muscles: ['Fessiers'], equipment: 'Barre' },
    ];
    expect(ctx.filterStrengthExercises(exercises, 'squat', 'Tous')).toHaveLength(1);
    expect(ctx.filterStrengthExercises(exercises, '', 'Pectoraux')).toHaveLength(1);
    expect(ctx.filterStrengthExercises(exercises, '', 'Dos')).toHaveLength(0);
  });

  it('reorders routine draft items and updates order_index', () => {
    const ctx = loadScriptIntoWindow('./routines.js');
    const items = [{ exercise_id: 'a' }, { exercise_id: 'b' }, { exercise_id: 'c' }];
    const reordered = ctx.reorderDraftItems(items, 0, 2);
    expect(reordered.map((x) => x.exercise_id)).toEqual(['b', 'c', 'a']);
    expect(reordered.map((x) => x.order_index)).toEqual([0, 1, 2]);
  });

  it('renders live strength session with reps and isometric exercises without isIso ReferenceError', () => {
    const fullPath = path.resolve(__dirname, './session_runner.js');
    const code = fs.readFileSync(fullPath, 'utf8');
    const elements = {
      'strength-panel-live': { innerHTML: '', dataset: {}, addEventListener: () => {} },
      'strength-live-clock': { textContent: '' },
      'strength-live-exercises': { innerHTML: '' },
    };
    const ctx = {
      window: {},
      document: {
        getElementById: (id) => elements[id] || null,
        createElement: () => ({ id: '', className: '', innerHTML: '', classList: { add: () => {}, remove: () => {} } }),
        body: { appendChild: () => {} },
      },
      escapeHtml: (v) => String(v ?? ''),
      console,
      Date,
      setInterval,
      clearInterval,
    };
    ctx.window = ctx;
    vm.createContext(ctx);
    vm.runInContext(code, ctx, { filename: './session_runner.js' });

    ctx.__testSession = {
      id: 'sess-1',
      title: 'Full Body',
      started_at: new Date().toISOString(),
      sets: [
        {
          id: 's1',
          exercise_id: 'ex-1',
          exercise_name: 'Développé couché',
          metric_type: 'reps',
          set_number: 1,
          planned_reps_min: 10,
          planned_reps_max: 12,
          planned_weight_kg: 60,
          rest_sec: 90,
          completed: true,
          actual_weight_kg: 60,
          actual_reps: 10,
        },
        {
          id: 's2',
          exercise_id: 'ex-2',
          exercise_name: 'Gainage planche',
          metric_type: 'duration_sec',
          load_mode: 'bodyweight',
          set_number: 1,
          planned_duration_sec: 40,
          planned_duration_max_sec: 60,
          rest_sec: 60,
          completed: false,
        },
      ],
    };
    vm.runInContext('liveSessionState.session = __testSession;', ctx);

    expect(() => ctx.renderLiveStrengthSession()).not.toThrow();
    expect(elements['strength-panel-live'].innerHTML).toContain('1 / 2 séries validées (50%)');
    expect(elements['strength-panel-live'].innerHTML).toContain('Tonnage : 600 kg');
    expect(elements['strength-live-exercises'].innerHTML).toContain('Développé couché');
    expect(elements['strength-live-exercises'].innerHTML).toContain('Gainage planche');
    expect(elements['strength-live-exercises'].innerHTML).toContain('Durée (s)');
    expect(elements['strength-live-exercises'].innerHTML).toContain('Répétitions');
  });
});
