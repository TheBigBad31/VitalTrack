// static/sw.js - Service Worker VitalTrack PWA
// Cache offline et stratégie réseau pour les données biométriques et nutritionnelles

const CACHE_NAME = 'vitaltrack-cache-v10';
const API_CACHE_NAME = 'vitaltrack-api-v4';
const STATIC_ASSETS = [
  '/',
  '/static/index.html',
  '/static/manifest.json',
  '/static/offline.html',
  '/static/modules/tailwind.min.css?v=1.2.2',
  '/static/modules/theme.css?v=1.2.2',
  '/static/vendor/lucide.min.js',
  '/static/vendor/chart.umd.min.js',
  '/static/modules/api.js?v=1.2.0',
  '/static/modules/lazy.js?v=1.2.0',
  '/static/modules/strength/catalog.js?v=1.2.3',
  '/static/modules/strength/routines.js?v=1.2.3',
  '/static/modules/strength/session_runner.js?v=1.2.2',
  '/static/modules/strength/progress.js?v=1.2.2',
  '/static/modules/boot.js?v=1.2.0',
  '/static/modules/dashboard.js?v=1.2.0',
  '/static/modules/auth.js?v=1.2.0',
  '/static/modules/device_wizard.js?v=1.2.1',
  '/static/modules/saved_meals.js?v=1.2.0',
  '/static/modules/macro_goals.js?v=1.2.0',
  '/static/modules/views/summary.js?v=1.2.0',
  '/static/modules/views/weight.js?v=1.2.0',
  '/static/modules/views/activity.js?v=1.2.0',
  '/static/modules/views/devices.js?v=1.2.0',
  '/static/modules/views/goals.js?v=1.2.0',
  '/static/modules/nutrition.js?v=1.2.0',
  '/static/modules/nutrition/catalog.js?v=1.2.0',
  '/static/modules/nutrition/catalog_modal.js?v=1.2.0',
  '/static/modules/nutrition/journal.js?v=1.2.0',
  '/static/modules/nutrition/recommendations.js?v=1.2.0',
  '/static/modules/nutrition/friends_catalog.js?v=1.2.0',
  '/static/modules/nutrition/photo.js?v=1.2.0',
  '/static/modules/friends.js?v=1.2.0'
];

function isSensitiveApiPath(pathname) {
  return (
    /^\/api\/(?:v[0-9]+\/)?(?:auth|backup)(?:\/|$)/.test(pathname) ||
    /^\/api\/(?:v[0-9]+\/)?devices\/[^/]+\/token(?:\/|$)/.test(pathname)
  );
}

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => {
      return cache.addAll(STATIC_ASSETS);
    }).then(() => self.skipWaiting())
  );
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((keys) => {
      return Promise.all(
        keys.map((key) => {
          if (key !== CACHE_NAME && key !== API_CACHE_NAME) {
            return caches.delete(key);
          }
        })
      );
    }).then(() => self.clients.claim())
  );
});

self.addEventListener('message', (event) => {
  if (event.data && event.data.type === 'CLEAR_API_CACHE') {
    event.waitUntil(caches.delete(API_CACHE_NAME));
  }
});

self.addEventListener('fetch', (event) => {
  const request = event.request;
  const url = new URL(request.url);

  // Ne jamais intercepter les requêtes cross-origin (ex: Google Identity Services)
  if (url.origin !== self.location.origin) {
    return;
  }

  // Ne jamais intercepter les téléchargements binaires (ex: APK Android via redirect GitHub Releases)
  if (/^\/api\/(?:v[0-9]+\/)?downloads(?:\/|$)/.test(url.pathname) || url.pathname.endsWith('.apk')) {
    return;
  }

  // Pour les requêtes API : ne jamais cacher les endpoints sensibles
  if (url.pathname.startsWith('/api/')) {
    if (isSensitiveApiPath(url.pathname)) {
      event.respondWith(
        fetch(request).catch(() => new Response(
          JSON.stringify({ offline: true, error: 'Connexion réseau indisponible.' }),
          { status: 503, headers: { 'Content-Type': 'application/json' } }
        ))
      );
      return;
    }

    event.respondWith(
      fetch(request)
        .then((response) => {
          if (request.method === 'GET' && response && response.status === 200) {
            const responseClone = response.clone();
            caches.open(API_CACHE_NAME).then((cache) => {
              cache.put(request, responseClone);
            });
          }
          return response;
        })
        .catch(() => {
          return caches.open(API_CACHE_NAME).then((cache) => cache.match(request)).then((cachedResponse) => {
            if (cachedResponse) {
              return cachedResponse;
            }
            return new Response(
              JSON.stringify({ offline: true, error: 'Connexion réseau indisponible. Mode hors-ligne actif.' }),
              {
                status: 503,
                headers: { 'Content-Type': 'application/json' }
              }
            );
          });
        })
    );
    return;
  }

  // Pour la navigation HTML : Stratégie Network-First avec fallback index.html puis offline.html
  if (request.mode === 'navigate') {
    event.respondWith(
      fetch(request)
        .catch(() => {
          return caches.match('/static/index.html').then((cachedIndex) => {
            if (cachedIndex) return cachedIndex;
            return caches.match('/static/offline.html');
          });
        })
    );
    return;
  }

  // Pour les fichiers statiques : Stale-While-Revalidate en respectant la query (?v=...)
  event.respondWith(
    caches.open(CACHE_NAME).then((cache) => {
      return cache.match(request).then((exactMatch) => {
        return exactMatch || cache.match(request, { ignoreSearch: true });
      }).then((cachedResponse) => {
        const networkFetch = fetch(request)
          .then((networkResponse) => {
            if (
              networkResponse &&
              networkResponse.status === 200 &&
              (url.pathname.startsWith('/static/') || url.origin === self.location.origin)
            ) {
              cache.put(request, networkResponse.clone());
            }
            return networkResponse;
          })
          .catch(() => cachedResponse || new Response('Offline', { status: 503, statusText: 'Service Unavailable' }));
        return cachedResponse || networkFetch;
      });
    })
  );
});
