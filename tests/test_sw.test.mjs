import { describe, it } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import vm from 'node:vm';

const swPath = path.resolve(import.meta.dirname, '..', 'static', 'sw.js');
const swCode = fs.readFileSync(swPath, 'utf-8');

function loadSw(fetchImpl) {
  const listeners = {};
  const cacheStore = new Map();
  const cacheMock = {
    addAll: async (urls) => {
      for (const u of urls) cacheStore.set(u, new Response(`cached:${u}`, { status: 200 }));
    },
    match: async (req, opts) => {
      const urlStr = typeof req === 'string' ? req : req.url;
      const pathname = new URL(urlStr, 'https://example.com').pathname + new URL(urlStr, 'https://example.com').search;
      if (cacheStore.has(pathname)) return cacheStore.get(pathname);
      if (opts?.ignoreSearch) {
        const base = new URL(urlStr, 'https://example.com').pathname;
        for (const [k, v] of cacheStore.entries()) {
          if (k.split('?')[0] === base) return v;
        }
      }
      return undefined;
    },
    put: async (req, res) => {
      const urlStr = typeof req === 'string' ? req : req.url;
      const u = new URL(urlStr, 'https://example.com');
      cacheStore.set(u.pathname + u.search, res);
    },
  };

  const sandbox = {
    URL,
    Response,
    Promise,
    self: {
      location: { origin: 'https://example.com' },
      addEventListener: (type, fn) => {
        listeners[type] = fn;
      },
      skipWaiting: () => Promise.resolve(),
      clients: { claim: () => Promise.resolve() },
    },
    caches: {
      open: async () => cacheMock,
      match: (req, opts) => cacheMock.match(req, opts),
      keys: async () => [],
      delete: async () => true,
    },
    fetch: fetchImpl || (async () => new Response('ok', { status: 200 })),
  };

  vm.runInNewContext(swCode, sandbox);
  return { listeners, sandbox, cacheStore };
}

describe('static/sw.js', () => {
  it('precaches /static/modules/*.js with ?v=1.2.0', async () => {
    const { listeners, cacheStore } = loadSw();
    let p;
    listeners.install({ waitUntil: (pr) => { p = pr; } });
    await p;
    assert.ok(cacheStore.has('/static/modules/api.js?v=1.2.0'));
    assert.ok(cacheStore.has('/static/modules/friends.js?v=1.2.0'));
  });

  it('isSensitiveApiPath covers /api/, /api/v1/, /api/v2/ for auth, backup, devices/*/token', () => {
    const { sandbox } = loadSw();
    const fn = sandbox.isSensitiveApiPath;
    for (const p of [
      '/api/auth/login',
      '/api/v1/auth/google',
      '/api/v2/auth/me',
      '/api/backup/export',
      '/api/v1/backup/restore',
      '/api/devices/123/token',
      '/api/v1/devices/abc/token',
    ]) {
      assert.equal(fn(p), true, `Expected ${p} to be sensitive`);
    }
    assert.equal(fn('/api/v1/devices/abc/sync'), false);
    assert.equal(fn('/api/dashboard'), false);
  });

  it('static fetch handles offline networkFetch rejection without unhandled rejection', async () => {
    const { listeners } = loadSw(async () => {
      throw new Error('Network offline');
    });
    let responsePromise;
    listeners.fetch({
      request: { url: 'https://example.com/static/modules/unknown.js?v=1.2.0', mode: 'cors', method: 'GET' },
      respondWith: (pr) => { responsePromise = pr; },
    });
    const res = await responsePromise;
    assert.equal(res.status, 503);
  });
});
