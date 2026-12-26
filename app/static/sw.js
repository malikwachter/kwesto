// Service worker: stores the app files so the app starts fast and
// still shows at least the interface without a network. After changing any of the files, bump VERSION
// so phones fetch everything again.
// The game's own pages (STORED_API) are kept too, in a cache of their own: with no network the page
// still comes up with the last known state, so ticks can be queued after a cold start. Such an
// answer carries the header X-Kwesto-Stored (when it was stored, ms since 1970), so the page knows it
// is not live. Everything else under /api/ (settings, sessions, admin, Home Assistant, all POSTs)
// always goes to the network. The page empties API_CACHE on log out and log in; this file on a 401.
const VERSION = "kw-333";
const API_CACHE = "kw-api";
const STORED_API = /^\/api\/(logged-in|state|stats|week|notes|widget|help|archive(\/i?\d+)?)$/;
const FILES = ["/", "/index.html", "/style.css", "/quest-page.css", "/pages.css", "/themes.css", "/theme.js", "/i18n.js", "/i18n-en.js", "/i18n-de.js", "/core.js", "/siege.js", "/quests.js", "/stage.js", "/hatch.js", "/lucky.js", "/outage.js", "/quest-fx.js", "/party.js", "/quest-form.js", "/ideas.js", "/split.js", "/sections.js", "/series.js", "/copy-text.js", "/several.js", "/note-links.js", "/labels.js", "/hero.js", "/trash.js", "/encounters.js", "/mood.js", "/calendar.js", "/journey.js", "/stats.js", "/find.js", "/help.js", "/settings.js", "/settings-page.js", "/about.js", "/list-order.js", "/smart-view.js", "/account.js", "/tour.js", "/app.js", "/battle-fx.js", "/battle.js", "/sprites.js", "/creatures.js", "/markdown.js",
  "/custom-css.html", "/custom-css.de.html", "/custom-css.md",
  "/manifest.webmanifest", "/icons/icon-192.png", "/icons/icon-512.png"];

self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(VERSION).then((c) => c.addAll(FILES)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (e) => {
  e.waitUntil(caches.keys()
    // The stored game state goes too: new code may expect fields an old answer doesn't have. The page
    // asks for it again once this worker controls it (controllerchange in app.js).
    .then((names) => Promise.all(names.filter((n) => n !== VERSION).map((n) => caches.delete(n))))
    .then(() => self.clients.claim()));
});

// Network first. A good answer is stored with the time; a 401 (logged out, session expired) throws
// all stored answers away, so the next person on this device can't read them offline.
// /api/logged-in, asked first at every start, counts the same: "logged_in": false is not stored
// (offline it would show the login) but empties the cache like a 401.
async function apiFetch(request) {
  let response;
  try {
    response = await fetch(request);
  } catch (error) {
    const stored = await caches.match(request, { cacheName: API_CACHE });
    if (stored) return stored;
    throw error;
  }
  const loggedOut = response.ok && new URL(request.url).pathname === "/api/logged-in"
    && !(await response.clone().json().catch(() => ({}))).logged_in;
  if (response.status === 401 || loggedOut) await caches.delete(API_CACHE);
  else if (response.ok) {
    const headers = new Headers(response.headers);
    headers.set("X-Kwesto-Stored", String(Date.now()));
    const copy = new Response(await response.clone().blob(), { status: response.status, statusText: response.statusText, headers });
    await (await caches.open(API_CACHE)).put(request, copy);
  } else if (response.status === 400) await (await caches.open(API_CACHE)).delete(request);   // e.g. an entry erased for good
  return response;
}

self.addEventListener("fetch", (e) => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET" || url.origin !== self.location.origin) return;
  if (url.pathname.startsWith("/api/")) {
    if (STORED_API.test(url.pathname)) e.respondWith(apiFetch(e.request));
    return;
  }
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
