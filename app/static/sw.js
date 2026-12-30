// Service worker: stores the app files so the app starts fast and
// still shows at least the interface without a network. After changing any of the files, bump VERSION
// so phones fetch everything again.
// The game's own pages (STORED_API) are kept too, in a cache of their own: with no network the page
// still comes up with the last known state, so ticks can be queued after a cold start. Such an
// answer carries the header X-Kwesto-Stored (when it was stored, ms since 1970), so the page knows it
// is not live. Everything else under /api/ (settings, sessions, admin, Home Assistant, all POSTs)
// always goes to the network. The page empties API_CACHE on log out and log in; this file on a 401.
// While Kwesto restarts behind a reverse proxy, the proxy answers with an error page of its own. That is the same
// as no network: the stored page is shown, and the error page is never stored over it.
const VERSION = "kw-344";
const API_CACHE = "kw-api";
const STORED_API = /^\/api\/(logged-in|state|stats|week|notes|widget|help|archive(\/i?\d+)?)$/;
const FILES = ["/", "/index.html", "/style.css", "/quest-page.css", "/pages.css", "/themes.css", "/theme.js", "/i18n.js", "/i18n-en.js", "/i18n-de.js", "/core.js", "/siege.js", "/quests.js", "/stage.js", "/hatch.js", "/lucky.js", "/outage.js", "/quest-fx.js", "/party.js", "/quest-form.js", "/form-lines.js", "/ideas.js", "/split.js", "/sections.js", "/series.js", "/copy-text.js", "/several.js", "/note-links.js", "/labels.js", "/hero.js", "/trash.js", "/encounters.js", "/mood.js", "/calendar.js", "/journey.js", "/stats.js", "/find.js", "/help.js", "/settings.js", "/settings-page.js", "/server.js", "/about.js", "/list-order.js", "/smart-view.js", "/account.js", "/tour.js", "/swipe.js", "/app.js", "/battle-fx.js", "/battle.js", "/sprites.js", "/creatures.js", "/markdown.js",
  "/custom-css.html", "/custom-css.de.html", "/custom-css.md",
  "/manifest.webmanifest", "/icons/icon-192.png", "/icons/icon-512.png", "/icons/tab-16.png", "/icons/tab-32.png", "/icons/tab-48.png"];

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

// Did Kwesto itself answer, or only a proxy in its place? The same rule as in the page (core.js), see there.
const fromKwesto = (response) => response.headers.has("X-Kwesto")
  || !(response.status >= 502 && response.status <= 504) && (response.headers.get("Content-Type") || "").startsWith("application/json");
const noServer = (response) => !fromKwesto(response) && (response.ok || response.status === 404 || response.status >= 500);

// A server that is switched off often gives no answer at all, and the browser waits for minutes on an empty page. So a
// page that starts waits this long, then it gets the stored copy. The next ones only wait shortly for a while, or every
// step of the start would wait anew. Without a stored copy, and for a page that shows live data (X-Kwesto-Wait, core.js),
// it waits on: a slow answer is better than an old state.
const PATIENCE = 5000, SHORT_PATIENCE = 500, GIVEN_UP_FOR = 20000;
let gaveUpAt = -GIVEN_UP_FOR;
async function ask(request, store) {
  const asked = fetch(request);
  asked.then(() => { gaveUpAt = -GIVEN_UP_FOR; }, () => {});
  if (request.headers.has("X-Kwesto-Wait") || !(await caches.match(request, { cacheName: store }))) return asked;
  let timer;
  const late = new Promise((_, reject) => {
    timer = setTimeout(() => {
      gaveUpAt = Date.now();
      reject(new TypeError("no answer in time"));
    }, Date.now() - gaveUpAt < GIVEN_UP_FOR ? SHORT_PATIENCE : PATIENCE);
  });
  return Promise.race([asked, late]).finally(() => clearTimeout(timer));
}

// Network first. A good answer is stored with the time; a 401 (logged out, session expired) throws
// all stored answers away, so the next person on this device can't read them offline.
// /api/logged-in, asked first at every start, counts the same: "logged_in": false is not stored
// (offline it would show the login) but empties the cache like a 401.
async function apiFetch(request) {
  let response;
  try {
    response = await ask(request, API_CACHE);
    if (noServer(response)) throw new TypeError("no answer from Kwesto");
  } catch (error) {
    const stored = await caches.match(request, { cacheName: API_CACHE });
    if (stored) return stored;
    throw error;
  }
  const loggedOut = response.ok && new URL(request.url).pathname === "/api/logged-in"
    && !(await response.clone().json().catch(() => ({}))).logged_in;
  if (response.status === 401 && fromKwesto(response) || loggedOut) await caches.delete(API_CACHE);
  else if (response.ok) {
    const headers = new Headers(response.headers);
    headers.set("X-Kwesto-Stored", String(Date.now()));
    const copy = new Response(await response.clone().blob(), { status: response.status, statusText: response.statusText, headers });
    await (await caches.open(API_CACHE)).put(request, copy);
  } else if (response.status === 400) await (await caches.open(API_CACHE)).delete(request);   // e.g. an entry erased for good
  return response;
}

const stored = (request) => caches.match(request).then((r) => r || caches.match("/index.html"));

self.addEventListener("fetch", (e) => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET" || url.origin !== self.location.origin) return;
  if (url.pathname.startsWith("/api/")) {
    if (STORED_API.test(url.pathname)) e.respondWith(apiFetch(e.request));
    return;
  }
  // Ask the network first (always up to date), use the stored copy when offline.
  e.respondWith(
    ask(e.request, VERSION)
      .then((response) => {
        const own = response.headers.has("X-Kwesto");
        // A proxy's error page: the stored copy instead, and without one the error page. Anything else a proxy sends
        // in between, like the login of its own or the way there (a redirect), has to be seen.
        if (!own && (response.status === 404 || response.status >= 500)) return stored(e.request).then((r) => r || response);
        if (own && response.ok) {
          const copy = response.clone();
          caches.open(VERSION).then((c) => c.put(e.request, copy));
        }
        return response;
      })
      .catch(() => stored(e.request))
  );
});
