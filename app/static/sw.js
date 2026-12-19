// Service worker: stores the app files so the app starts fast and
// still shows at least the interface without a network. API requests always go to the network.
// After changing any of the files, bump VERSION so phones fetch everything again.
const VERSION = "kw-182";
const FILES = ["/", "/index.html", "/style.css", "/themes.css", "/theme.js", "/i18n.js", "/i18n-en.js", "/i18n-de.js", "/core.js", "/quests.js", "/quest-form.js", "/hero.js", "/stats.js", "/settings.js", "/about.js", "/app.js", "/battle-fx.js", "/battle.js", "/sprites.js", "/markdown.js",
  "/manifest.webmanifest", "/icons/icon-192.png", "/icons/icon-512.png"];

self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(VERSION).then((c) => c.addAll(FILES)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (e) => {
  e.waitUntil(caches.keys()
    .then((names) => Promise.all(names.filter((n) => n !== VERSION).map((n) => caches.delete(n))))
    .then(() => self.clients.claim()));
});

self.addEventListener("fetch", (e) => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET" || url.pathname.startsWith("/api/")) return;
  // Ask the network first (always up to date), use the stored copy when offline.
  e.respondWith(
    fetch(e.request)
      .then((response) => {
        const copy = response.clone();
        caches.open(VERSION).then((c) => c.put(e.request, copy));
        return response;
      })
      .catch(() => caches.match(e.request).then((r) => r || caches.match("/index.html")))
  );
});
