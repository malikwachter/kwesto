// Kwesto – the interface, part 7 of 8: version and release notes, the Android app, vibration,
// imprint and privacy notice.

// ------------------------------------------------------------------ Version and release notes
// The version comes from the server (app/changes.py); "dev" = started from the source folder, no notes.
const versionName = (v) => v === "dev" ? "Kwesto dev" : `Kwesto v${v}`;

// A tag's text is plain text: git drops lines starting with #, so there are no Markdown headings.
// A short line right before a "- " list is a section title ("New", "Fixed", "Upgrade notes").
function releaseNotes(text) {
  const lines = text.split("\n");
  const title = (line, i) => line.trim() && !line.startsWith("- ") && line.length <= 30 && !/[.:]$/.test(line)
    && lines.slice(i + 1).find((l) => l.trim())?.startsWith("- ");
  return markdown(lines.map((l, i) => title(l, i) ? "### " + l : l).join("\n"));   // markdown() escapes every piece
}

let newsOpen = false;   // the popup shows "New in …": closing it marks the news as seen

// An entry with "app" is one of the Android app's versions (see "Android app" below).
function showChanges(title, list, news = false) {
  $("#changes-title").textContent = title;
  $("#changes-body").innerHTML = list.map((e) => `
    <h3 class="release">${e.app ? esc(t("version.app")) + " " : ""}v${esc(e.version)} <span class="muted">${e.date ? fmtDate(e.date) : ""}</span></h3>
    <div class="note-text">${releaseNotes(e.text)}</div>`).join("");
  newsOpen = news;
  showSheet($("#changes-dialog"));   // a long text: on a phone it gets the whole space between the bars
  $("#changes-body").scrollTop = 0;
}

// Once after an update: the versions this account has not seen yet (all of them, if several were skipped).
// The Android app's news go into the same popup, below the server's: one popup, not two.
function showNews() {
  const news = S.account.news;
  if ((!news.length && !appNews.length) || newsOpen || $("#changes-dialog").open) return;
  const title = news.length ? t("version.news", { version: news[0].version })
    : t("version.app_news", { version: appNews[0].version });
  showChanges(title, [...news, ...appEntries(appNews)], true);
}

$("#changes-dialog").addEventListener("close", () => {
  if (!newsOpen) return;
  newsOpen = false;
  if (S.account.news.length) {
    S.account.news = [];   // no second popup before the next load, even if the request is slow
    api("/api/news/seen", {}).catch((e) => toast(e.message, "error"));
  }
  if (appNews.length) {
    appNews = [];
    tellApp({ type: "app-news-seen" });   // the app remembers it, not the account: it's this phone's app
  }
});

async function openChanges() {
  try {
    const r = await api("/api/changes");
    showChanges(t("version.title"), r.changes);
  } catch (e) { toast(e.message, "error"); }
}

// In ⚙ and in the sidebar the version is a button; while it is "dev" there are no notes to open.
// In ⚙ the imprint and privacy links go below it.
function drawVersion() {
  const v = S.account.version;
  const legal = legalShown.length ? `<p class="version">${legalLinks()}</p>` : "";
  return (v === "dev" ? `<p class="muted version">${versionName(v)}</p>`
    : `<p class="version"><button class="link" data-action="changes">${esc(versionName(v))}</button></p>`)
    + drawAppVersion() + legal + `<p class="muted version">${licenseNote()}</p>`;
}

// Kwesto is under the AGPL: every user may get the source code (server: KW_SOURCE_URL).
// deno-lint-ignore prefer-const -- changed in another file (lint sees one file at a time)
let sourceUrl = "";   // from /api/logged-in
function licenseNote() {
  const source = sourceUrl ? ` · <a href="${esc(sourceUrl)}" target="_blank" rel="noopener">${t("version.source")}</a>` : "";
  return `${t("version.license")}${source}`;
}

// ------------------------------------------------------------------ Android app
// Inside the Kwesto Android app, the app puts globalThis.kwestoApp into the page before this script
// runs: { version: "0.2.0", news: [...], changes: [...] }, each entry { version, text: { en, de } },
// newest first. "news" are the app's versions this phone hasn't seen yet. An app that sends the
// notifications adds reminders: true (then ⚙ shows "Advanced", see drawReminders), one that can share a
// badge as a picture share_badge: true (then the profile shows "Share"). The app listens on
// KwestoApp (only for this server's own page); in a browser both are missing and nothing happens.
const APP = globalThis.kwestoApp && typeof globalThis.kwestoApp === "object" ? globalThis.kwestoApp : null;
let appNews = Array.isArray(APP?.news) ? APP.news : [];

function tellApp(message) {
  try { globalThis.KwestoApp?.postMessage(JSON.stringify(message)); } catch { /* old app: nothing to tell */ }
}

// What the app can do on this phone right now: Android's permissions and the placed home screen widgets.
// kwestoApp above is set once when the page loads, but these change while it is open (the player allows
// notifications in Android's settings and comes back). So the page asks ({"type": "capabilities"}) and
// the app answers by calling kwestoAppCapabilities(), and again each time it comes back to the front:
// { notify: bool, exact: bool or null (Android below 12 has no such permission), widgets: [{ key, placed, add }] }.
// null = no answer (a browser, or an app older than 0.3): ⚙ shows no "App" group (drawAppGroup).
let appCaps = null;
globalThis.kwestoAppCapabilities = (info) => {
  appCaps = info && typeof info === "object" ? info : null;
  // Only the group is drawn again: a whole new ⚙ would throw away what is typed in its forms.
  const old = document.getElementById("app-group");
  if (old) old.outerHTML = drawAppGroup();
  const menu = document.querySelector(".settings-menu");   // the menu gains or loses "App"
  if (menu) menu.innerHTML = drawSettingsMenu();
};
function askAppCapabilities() {
  if (APP) tellApp({ type: "capabilities" });
}
askAppCapabilities();
document.addEventListener("visibilitychange", () => { if (!document.hidden) askAppCapabilities(); });

// ------------------------------------------------------------------ Vibration
// Short patterns in milliseconds: vibrate, pause, vibrate … Each one is over before the battle shows
// its next message (650 ms), because a new pattern would cut off the running one.
const BUZZ = {
  boss: [120],                        // the boss hits you: one short knock
  crit: [60, 40, 60, 40, 180],        // a finished project's critical hit: rat-a-tat, boom
  level_up: [80, 60, 80, 60, 250],    // level-up: a little fanfare
  badge: [250, 80, 40, 40, 40],       // a new badge: the seal is pressed (long), then a short ring
};
// A phone's browser can vibrate by itself. Inside the app the WebView needs the app's permission:
// an app that has it says so in kwestoApp (an older app, without it, doesn't, and stays silent).
// Desktop Chromium has navigator.vibrate too but no motor, so a browser also needs a touch screen.
const canVibrate = typeof navigator.vibrate === "function" &&
  (APP ? APP.vibrate === true : navigator.maxTouchPoints > 0);

function buzz(kind) {
  if (canVibrate && prefs.vibrate) navigator.vibrate(BUZZ[kind]);
}

// The app's entries in the shape showChanges() wants, in the page's language (English if missing).
const appEntries = (list) => list.map((e) => ({ version: e.version, text: e.text?.[LANG] || e.text?.en || "", app: true }));

function drawAppVersion() {
  if (!APP) return "";
  const name = esc(`${t("version.app")} v${APP.version}`);
  // "About the app": the app shows its license, source code and libraries itself (its own screen).
  const about = ` · <button class="link" data-action="app-about">${t("version.app_about")}</button>`;
  return Array.isArray(APP.changes) && APP.changes.length
    ? `<p class="version"><button class="link" data-action="app-changes">${name}</button>${about}</p>`
    : `<p class="muted version">${name}${about}</p>`;
}

// ------------------------------------------------------------------ Imprint and privacy notice (legal.py)
// The admin writes them in ⚙; an empty one has no link. Anybody can read them, logged in or not.
const LEGAL_KINDS = ["imprint", "privacy"];
// deno-lint-ignore prefer-const -- changed in another file (lint sees one file at a time)
let legalShown = [];   // which ones are filled in: from /api/logged-in, for admins from load()
// deno-lint-ignore prefer-const -- changed in another file (lint sees one file at a time)
let legalTexts = null;   // admins only: both texts for the form in ⚙ (null = fetch them in the next load())

const legalLinks = () => legalShown.map((kind) =>
  // type="button": on the login page these sit inside the login form, and a plain button there
  // would submit it (the browser then complains about the empty name field first).
  `<button type="button" class="link" data-action="legal" data-kind="${kind}">${t("legal." + kind)}</button>`).join(" · ");

async function openLegal(kind) {
  try {
    const text = (await api("/api/legal")).texts[kind];
    if (!text) return;   // switched off in the meantime (or an old link)
    $("#legal-title").textContent = t("legal." + kind);
    $("#legal-body").innerHTML = markdown(text);   // safe: markdown() escapes every piece
    $("#legal-dialog").showModal();
    $("#legal-body").scrollTop = 0;
  } catch (e) { toast(e.message, "error"); }
}

// A shared link like https://…/#imprint opens the text right away. The address loses the #… when
// the popup closes: otherwise the same link tapped again would not count as a change and do nothing.
const openLegalFromLink = () => LEGAL_KINDS.includes(location.hash.slice(1)) && openLegal(location.hash.slice(1));
globalThis.addEventListener("hashchange", openLegalFromLink);
$("#legal-dialog").addEventListener("close", () => {
  if (location.hash) history.replaceState(null, "", location.pathname + location.search);
});
