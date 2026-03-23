const CACHE_NAME = 'global-shelter-v2';
const STATIC_ASSETS = [
    '/',
    '/static/style.css',
    '/static/manifest.json',
    '/static/icon-192.png',
    '/static/icon-512.png',
    'https://fonts.googleapis.com/css2?family=Montserrat:wght@400;500;600;700&display=swap'
];

// Install Event - Caching basic assets
self.addEventListener('install', (event) => {
    event.waitUntil(
        caches.open(CACHE_NAME).then((cache) => {
            console.log('Opened cache and adding assets');
            return cache.addAll(STATIC_ASSETS);
        })
    );
});

// Activate Event - Cleaning old caches
self.addEventListener('activate', (event) => {
    event.waitUntil(
        caches.keys().then((cacheNames) => {
            return Promise.all(
                cacheNames.map((cacheName) => {
                    if (cacheName !== CACHE_NAME) {
                        return caches.delete(cacheName);
                    }
                })
            );
        })
    );
});

// Fetch Event - Stale-While-Revalidate Strategy
self.addEventListener('fetch', (event) => {
    event.respondWith(
        caches.match(event.request).then((cachedResponse) => {
            const fetchPromise = fetch(event.request).then((networkResponse) => {
                // If the request is for an asset we want to cache, put it in cache
                if (networkResponse && networkResponse.status === 200 && event.request.method === 'GET') {
                    const cacheCopy = networkResponse.clone();
                    caches.open(CACHE_NAME).then((cache) => {
                        cache.put(event.request, cacheCopy);
                    });
                }
                return networkResponse;
            });

            // Return cached response if available, else wait for network
            return cachedResponse || fetchPromise;
        }).catch(() => {
            // Offline Fallback for Page
            if (event.request.mode === 'navigate') {
                return caches.match('/');
            }
        })
    );
});
