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
});
