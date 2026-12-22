// Kwesto – the interface: the settings page (⚙): game, display, reminders, account,
// devices, two-factor login, backup, Home Assistant, dev mode, admin.

// The cards in groups, each with a heading. Order: what people change most often first
// (looks, then game rules), one-time things after (account, backup), tinkering and admin last.
// On a phone it's one long list from top to bottom. On wide screens the groups go row by row,
// left to right (1 2 / 3 4 / 5), so the two most important groups are both at the top.
// New settings get a card in the group they belong to.
function drawSettings() {
  const langButtons = Object.entries(LANGUAGES).map(([code, name]) =>
    `<label><input type="radio" name="lang" value="${code}" data-action="language" ${code === LANG ? "checked" : ""}><span>${name}</span></label>`).join("");
  // A whole group (heading and all its cards) in one box. On wide screens only the open one shows.
  const group = (key, ...cards) =>
    `<div class="group${key === settingsGroup ? " open" : ""}" data-group="${key}"><h2 class="group-title">${t("settings.group_" + key)}</h2>${cards.join("")}</div>`;
  const admin = S.account.role !== "user";
  if (!settingsMenu().includes(settingsGroup)) settingsGroup = "display";   // e.g. "app", and the app is gone
  $("#page-settings").innerHTML = `
    <nav class="settings-menu">${drawSettingsMenu()}</nav>
    <div class="settings-groups">
    ${group("display", drawDisplay(), `<div class="card">
      <h2>${t("settings.language")}</h2>
      <div class="choice">${langButtons}</div>
    </div>`)}
    ${group("game", drawGameSettings(), drawLabelSettings(), drawPause(), drawMoodSettings(), drawClock())}
    ${group("notifications", drawReminders())}
    ${drawAppGroup()}
    ${group("account", `<div class="card">
      <h2>${t("settings.account")}</h2>
      <p>${esc(t("settings.logged_in_as", { name: S.account.name, role: t("role." + S.account.role) }))}</p>
      <form id="password-form">
        <h3>${t("settings.change_password")}</h3>
        <input name="old" type="password" placeholder="${t("settings.old_password")}" required maxlength="256" autocomplete="current-password">
        <input name="new" type="password" placeholder="${t("settings.password_hint")}" required minlength="8" maxlength="256" autocomplete="new-password">
        <p class="muted">${t("settings.password_logout_hint")}</p>
        <button class="btn">${t("save")}</button>
      </form>
    </div>`, drawTotp(), drawSessions(), drawBackup())}
    ${group("extras", drawOwnCss(), drawHaToken())}
    ${admin ? group("admin", drawDev(), S.account.role === "admin" ? drawAccounts() + drawLegal() : "") : ""}
    <div class="wide">${drawVersion()}</div>
    </div>`;
}

// ------------------------------------------------------------------ Menu of the groups (wide screens)
// From 720 px ⚙ shows a menu on the left and only the chosen group: side by side, a tall group
// (many devices under "Account") left holes next to the shorter ones. On a phone the menu is hidden
// and all groups follow each other as before. Which group is open is only this page's state.
let settingsGroup = "display";

const settingsMenu = () => ["display", "game", "notifications", ...(appCaps ? ["app"] : []), "account", "extras",
  ...(S.account.role !== "user" ? ["admin"] : [])];

const drawSettingsMenu = () => settingsMenu().map((key) =>
  `<button class="${key === settingsGroup ? "on" : ""}" data-action="settings-group" data-kind="${key}">${t("settings.group_" + key)}</button>`).join("");

// Only classes change, nothing is drawn again: what is typed in another group's form stays.
function openSettingsGroup(key) {
  settingsGroup = key;
  document.querySelectorAll("#page-settings [data-group]").forEach((g) => g.classList.toggle("open", g.dataset.group === key));
  document.querySelectorAll(".settings-menu button").forEach((b) => b.classList.toggle("on", b.dataset.kind === key));
  scrollTo({ top: 0 });
}

// Display settings: saved in the account (see loadPrefs).
function drawDisplay() {
  const done = DONE_MODES.map((m) => `<option value="${m}" ${m === prefs.done ? "selected" : ""}>${t("settings.done_" + m)}</option>`).join("");
  const weights = [1, 2, 3].map((w) =>
    `<label><input type="radio" name="pref-weight" value="${w}" data-pref="weight" ${w === prefs.weight ? "checked" : ""}><span>${esc(t("weight." + w))}</span></label>`).join("");
  const milestones = Array.from({ length: S.limits.milestones_max }, (_, i) => i + 1).map((n) =>
    `<option value="${n}" ${n === prefs.milestones ? "selected" : ""}>${n}</option>`).join("");
  const pages = PAGES.map((p) => `<option value="${p}" ${p === prefs.start ? "selected" : ""}>${t("tab." + p)}</option>`).join("");
  const fonts = FONT_SIZES.map((f) =>
    `<label><input type="radio" name="font" value="${f}" data-pref="font" ${f === prefs.font ? "checked" : ""}><span>${t("settings.font_" + f)}</span></label>`).join("");
  const themes = THEMES.map((m) => `<option value="${m}" ${m === prefs.theme ? "selected" : ""}>${t("settings.theme_" + m)}</option>`).join("");
  const barLooks = BARS.map((m) => `<option value="${m}" ${m === prefs.bars ? "selected" : ""}>${t("settings.bars_" + m)}</option>`).join("");
  // Each choice shows itself with today's date / 16:30, so no extra explanation is needed.
  const dates = DATE_LOOKS.map((m) => `<option value="${m}" ${m === prefs.date ? "selected" : ""}>${
    m === "auto" ? `${t("settings.date_auto")} (${fmtDate(S.today, m)})` : fmtDate(S.today, m)}</option>`).join("");
  const clocks = CLOCKS.map((c) => `<option value="${c}" ${c === prefs.clock ? "selected" : ""}>${fmtHour(16, "30", c)}</option>`).join("");
  return `
    <div class="card">
      <h2>${t("settings.display")}</h2>
      <label class="field-line">${t("settings.start_page")} <select data-pref="start">${pages}</select></label>
      <label class="field-line">${t("settings.theme")} <select data-pref="theme">${themes}</select></label>
      <label class="field-line">${t("settings.bars")} <select data-pref="bars">${barLooks}</select></label>
      <h3>${t("settings.font")}</h3>
      <div class="choice">${fonts}</div>
      <label class="check-line"><input type="checkbox" data-pref="calm" ${prefs.calm ? "checked" : ""}> ${t("settings.calm")}</label>
      ${canVibrate ? `<label class="check-line"><input type="checkbox" data-pref="vibrate" ${prefs.vibrate ? "checked" : ""}> ${t("settings.vibrate")}</label>` : ""}
      <label class="check-line"><input type="checkbox" data-pref="sound" ${prefs.sound ? "checked" : ""}> ${t("settings.sound")}</label>
      <h3>${t("settings.date_time")}</h3>
      <label class="field-line">${t("settings.date")} <select data-pref="date">${dates}</select></label>
      <label class="field-line">${t("settings.time")} <select data-pref="clock">${clocks}</select></label>
      <h3>${t("settings.lists")}</h3>
      <button type="button" class="btn small grey" data-action="view-open">${t("view.title")}</button>
      <label class="field-line">${t("settings.done")} <select data-pref="done">${done}</select></label>
      <label class="check-line"><input type="checkbox" data-pref="confirm_delete" ${prefs.confirm_delete ? "checked" : ""}> ${t("settings.confirm_delete")}</label>
      <h3>${t("settings.weight")}</h3>
      <div class="choice">${weights}</div>
      <label class="field-line">${t("settings.milestones")} <select data-pref="milestones">${milestones}</select></label>
    </div>`;
}

// Own CSS: saved with a button, not while typing, so a half-written rule can't hide the box you type in.
// The switch (prefs.css) turns it off without losing the text. 20000 = CUSTOM_CSS_MAX in prefs.py.
function drawOwnCss() {
  return `
    <div class="card">
      <h2>${t("settings.custom_css")}</h2>
      <label class="check-line"><input type="checkbox" data-pref="css" ${prefs.css ? "checked" : ""}> ${t("settings.css_on")}</label>
      <textarea id="custom-css" class="code" rows="6" maxlength="20000" spellcheck="false" autocapitalize="none"
        placeholder=".card { border-radius: 8px; }">${esc(ownCss.text)}</textarea>
      <p class="muted">${t("settings.css_hint")}</p>
      <div class="dev-tools spread">
        <button class="btn" data-action="save-css">${t("settings.css_save")}</button>
        <button class="btn grey" data-action="css-guides">${t("settings.css_guides")}</button>
      </div>
    </div>`;
}

// Day change and time zone live in the account: the server's rules need them.
// A change that would skip or repeat a game day waits for the next one (clock_next):
// the lists then show the waiting values, and a line below says from when they count.
function drawClock() {
  const a = S.account;
  const next = a.clock_next ?? { day_change_hour: a.day_change_hour, timezone: a.timezone };
  const zoneName = (z) => z ? z.replaceAll("_", " ") : t("settings.timezone_server");
  const hours = S.limits.day_change_hours.map((h) =>
    `<option value="${h}" ${h === next.day_change_hour ? "selected" : ""}>${fmtHour(h)}</option>`).join("");
  const device = Intl.DateTimeFormat().resolvedOptions().timeZone;   // offered in the list even if the server lacks it
  let zones = [];
  try { zones = Intl.supportedValuesOf("timeZone"); } catch { /* old browser: only the zones below */ }
  zones = [...new Set([device, a.timezone, next.timezone, ...zones].filter(Boolean))].sort();
  const options = `<option value="">${t("settings.timezone_server")}</option>` + zones.map((z) =>
    `<option value="${esc(z)}" ${z === next.timezone ? "selected" : ""}>${esc(zoneName(z))}</option>`).join("");
  const planned = a.clock_next
    ? `<p class="muted">${esc(t("settings.clock_planned", { hour: next.day_change_hour, zone: zoneName(next.timezone) }))}</p>` : "";
  return `
    <div class="card">
      <h2>${t("settings.clock")}</h2>
      <label class="field-line">${t("settings.day_change")} <select data-setting="day_change">${hours}</select></label>
      <p class="muted">${t("settings.day_change_hint")}</p>
      <label class="field-line">${t("settings.timezone")} <select data-setting="timezone">${options}</select></label>
      ${planned}
    </div>`;
}

// Backup: export the own game as a file, import one (replaces the whole game, asks for the password).
function drawBackup() {
  return `
    <div class="card">
      <h2>${t("settings.data")}</h2>
      <div class="dev-tools">
        <button class="btn grey" data-action="export" data-id="game">${t("settings.export_game")}</button>
        <button class="btn grey" data-action="export" data-id="all">${t("settings.export_all")}</button>
      </div>
      <form id="import-form">
        <h3>${t("settings.import")}</h3>
        <input name="file" type="file" accept=".json,application/json" required>
        <input name="password" type="password" placeholder="${t("settings.old_password")}" required maxlength="256" autocomplete="current-password">
        <p class="muted">${t("settings.import_hint")}</p>
        <button class="btn red">${t("settings.import")}</button>
      </form>
      <form id="delete-account-form" class="danger-zone">
        <h3>${t("settings.delete_account")}</h3>
        <input name="password" type="password" placeholder="${t("settings.old_password")}" required maxlength="256" autocomplete="current-password">
        <button class="btn red">${t("settings.delete_account")}</button>
      </form>
    </div>`;
}

// Deleting the own account: one question that says it's for good, with an export button for
// someone who only moves to another server. Afterwards nothing of the account stays in this
// browser either: no settings copy, no CSS copy (showLogin), no cookie (the server clears it).
async function deleteOwnAccount(form) {
  const exportFirst = { label: t("settings.export_all"), onClick: () => exportFile(true) };
  if (!(await ask(t("settings.delete_account_confirm", { name: S.account.name }),
    { level: "danger", extra: exportFirst }))) return;
  try {
    await api("/api/account/delete", { password: form.password.value });
  } catch (e) { toast(e.message, "error"); return; }
  try { localStorage.removeItem(PREFS_STORAGE); } catch { /* blocked: nothing kept anyway */ }
  await forgetStored();   // the service worker's copies of the game pages too: nothing of the account stays
  showLogin();
  toast(t("settings.account_deleted"));
}

// The server sends the file as text; saved unchanged, so its signature still fits.
async function exportFile(withSettings) {
  try {
    const r = await api("/api/export", { settings: withSettings });
    const link = document.createElement("a");
    link.href = URL.createObjectURL(new Blob([r.text], { type: "application/json" }));
    link.download = r.name;
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
  } catch (e) { toast(e.message, "error"); }
}

// First the server reads the file and says what is in it (date, signature, unknown things),
// then the player decides, then the import.
async function importFile(form) {
  try {
    const text = await form.file.files[0].text();
    const facts = await api("/api/import/check", { text });
    const lines = [t("settings.import_confirm", { day: facts.day })];
    if (facts.settings) lines.push(t("settings.import_settings"));
    // What the server found out about the file, then what follows from it (same rule as backup.import_file):
    // a test account stays one / becomes one, otherwise everything is taken over in full.
    const found = t("settings.import_from_" + facts.origin);
    if (facts.test && !S.account.test_account) lines.push(`${found} ${t("settings.import_test")}`);
    else if (S.account.test_account) lines.push(`${found} ${t("settings.import_full_test")}`);
    else lines.push(`${found} ${t("settings.import_full")}`);
    if (facts.newer) lines.push(t("settings.import_newer"));
    if (facts.unknown.length) lines.push(t("settings.import_unknown", { list: facts.unknown.join(", ") }));
    if (!(await ask(lines.join("\n\n"), { level: "danger" }))) return;
    if (await run("/api/import", { text, password: form.password.value })) form.reset();
  } catch (e) { toast(e.message, "error"); }
}

// Difficulty and battle deadline live in the account too. A new difficulty only counts from
// tomorrow (the server decides), so the card shows what is planned next to today's level.
// The Android app's notifications: one switch per kind (PREFS in prefs.py remind_*), in the same groups as
// the app's notification channels. They live in the account, so a browser shows them too, but only the
// app sends. "Advanced" (sound, importance …) is Android's own channel screen: only an app that can open it.
const REMIND_GROUPS = {
  day: ["remind_evening", "remind_hour", "remind_daily", "remind_morning", "remind_morning_hour"],
  battle: ["remind_battle", "remind_result", "remind_hp", "remind_badge", "remind_encounter"],
  deadlines: ["remind_due", "remind_overdue", "remind_week_goal", "remind_goal"],
  review: ["remind_review", "remind_sticky", "remind_promote"],
};
// Shown only if the app says it can do it (kwestoApp.promote: Android 16's highlighted notifications).
const REMIND_APP_ONLY = { remind_promote: "promote" };
const REMIND_HOURS = { remind_hour: [18, 19, 20, 21, 22, 23], remind_morning_hour: [6, 7, 8, 9, 10, 11] };   // PREFS in prefs.py

function drawReminders() {
  const line = (key) => REMIND_HOURS[key]
    ? `<label class="field-line">${t("settings." + key)} <select data-pref="${key}">${
      REMIND_HOURS[key].map((h) => option(h, fmtHour(h), h === prefs[key])).join("")}</select></label>`
    : `<label class="check-line"><input type="checkbox" data-pref="${key}" ${prefs[key] ? "checked" : ""}> ${t("settings." + key)}</label>`;
  const shown = (key) => !REMIND_APP_ONLY[key] || APP?.[REMIND_APP_ONLY[key]] === true;
  const groups = Object.entries(REMIND_GROUPS).map(([name, keys]) =>
    `<h3>${t("settings.remind_group_" + name)}</h3>${keys.filter(shown).map(line).join("")}`).join("");
  return `
    <div class="card">
      <h2>${t("settings.reminders")}</h2>
      ${APP?.reminders ? "" : `<p class="muted">${t("settings.reminders_app_only")}</p>`}
      ${groups}
      ${APP?.reminders ? `<button class="btn grey" data-action="app-notifications">${t("settings.remind_advanced")}</button>` : ""}
    </div>`;
}

// The "App" group: only inside the Android app, once it told the page what it can (appCaps, about.js).
// Every permission line has "Change", also when it is on: taking a permission back should be as easy as
// giving it. A placed widget has no button, since only the home screen itself can remove it.
const APP_WIDGETS = ["right_now", "hero", "boss", "habits", "habit", "pet"];   // an unknown key (a newer app) has no name here and is left out

// A tiny picture of each widget, drawn from the page's own parts so it follows the color scheme.
const APP_WIDGET_PREVIEW = {
  right_now: () => `<b>${t("settings.app_widget_right_now")}</b>
    <span>${icon("checkbox")}<i class="stroke"></i></span><span>${icon("checkbox")}<i class="stroke"></i></span>`,
  hero: () => `<span>${sprite("hero", 2)}<span class="widget-bars"><span class="bar xp"><i style="width:60%"></i></span>
    <span class="bar hp"><i style="width:80%"></i></span></span></span>`,
  boss: () => `<span>${sprite("slime", 3)}<span class="widget-bars"><span class="bar boss"><i style="width:55%"></i></span>
    <span>${icon("swords")}<i class="stroke"></i></span></span></span>`,
  habits: () => `<b>${t("settings.app_widget_habits")}</b>
    <span><i class="stroke"></i>${icon("checkbox")}</span><span><i class="stroke"></i>${icon("checkbox")}</span>`,
  habit: () => `<span>${icon("checkbox")}<i class="stroke"></i></span>`,
  // The player's own pet, or a fox while the egg has not hatched yet
  pet: () => `<div class="meadow">${sprite(S.pet?.species || "fox", 2)}</div><b>${esc(S.pet ? petName(S.pet) : t("settings.app_widget_pet"))}</b>`,
};

// Daily backup into a folder the player picked on the phone (the app saves POST /api/export there).
// The folder's name comes from the phone: escaped like any foreign text. A problem turns the light red.
const APP_BACKUP_PROBLEMS = ["folder_gone", "failed", "test_time"];   // an unknown one (a newer app) shows no line

function drawAppBackup() {
  const b = appCaps.backup;
  if (!b || typeof b !== "object") return "";   // an app without the feature: no row
  const folder = typeof b.folder === "string" && b.folder ? b.folder : null;
  const problem = APP_BACKUP_PROBLEMS.includes(b.problem) ? b.problem : null;
  const ok = folder !== null && !problem;
  const state = t(ok ? "settings.app_on" : "settings.app_off");
  const button = (what, key, grey = true) =>
    `<button class="btn${grey ? " grey" : ""} small" data-action="app-backup" data-kind="${what}">${t(key)}</button>`;
  const last = typeof b.last === "string" && /^\d{4}-\d{2}-\d{2}$/.test(b.last)
    ? t("settings.app_backup_last", { date: fmtDate(b.last) }) : t("settings.app_backup_none");
  return `<div class="card"><h2>${t("settings.app_backup")}</h2>
    <div class="field-line"><span><i class="app-state ${ok ? "on" : "off"}" role="img" aria-label="${state}" title="${state}"></i>
      ${folder === null ? t("settings.app_off") : esc(folder)}</span>
      <span>${folder === null ? button("folder", "settings.app_backup_choose", false)
        : button("folder", "settings.app_change") + " " + button("off", "settings.app_backup_off")}</span></div>
    ${folder === null ? "" : `<p class="muted">${last}</p>`}
    ${problem ? `<p class="muted">${t("settings.app_backup_" + problem)}</p>` : ""}
  </div>`;
}

function drawAppGroup() {
  if (!appCaps) return `<div class="group" id="app-group" hidden></div>`;
  const open = settingsGroup === "app" ? " open" : "";
  const perm = (kind, offNote) => {
    if (typeof appCaps[kind] !== "boolean") return "";   // exact: null below Android 12
    const on = appCaps[kind];
    const state = t(on ? "settings.app_on" : "settings.app_off");
    return `<div class="field-line"><span><i class="app-state ${on ? "on" : "off"}" role="img" aria-label="${state}" title="${state}"></i>
      ${t("settings.app_" + kind)}</span>
      <button class="btn grey small" data-action="app-permission" data-kind="${kind}">${t("settings.app_change")}</button></div>
      ${on ? "" : `<p class="muted">${t(offNote)}</p>`}`;
  };
  const widgets = (Array.isArray(appCaps.widgets) ? appCaps.widgets : [])
    .filter((w) => APP_WIDGETS.includes(w?.key))
    .map((w) => `<div class="app-widget">
      <div class="widget-preview">${APP_WIDGET_PREVIEW[w.key]()}</div>
      <span>${t("settings.app_widget_" + w.key)}</span>
      ${w.placed ? `<span class="muted">${t("settings.app_widget_placed")}</span>`
        : w.add ? `<button class="btn small" data-action="app-widget" data-kind="${w.key}">${t("settings.app_widget_add")}</button>`
        : `<span class="muted">${t("settings.app_widget_howto")}</span>`}
    </div>`).join("");
  return `<div class="group${open}" id="app-group" data-group="app"><h2 class="group-title">${t("settings.group_app")}</h2>
    <div class="card">
      <h2>${t("settings.app_permissions")}</h2>
      ${perm("notify", "settings.app_notify_off")}${perm("exact", "settings.app_exact_off")}
    </div>
    ${widgets ? `<div class="card"><h2>${t("settings.app_widgets")}</h2><div class="app-widgets">${widgets}</div></div>` : ""}
    ${drawAppLock()}
    ${drawAppBackup()}
  </div>`;
}

// App lock (Android's own unlock on opening): per phone, so the app keeps it, not the account. Only
// when the app reports it (an older app leaves "lock" out: no rows). The page never flips the switch
// itself: turning it on asks to unlock once first, and the app answers with fresh capabilities.
// The choices come from the app (lock.choices, app 0.6); this list is for an app that sends none.
const APP_LOCK_AFTER = [0, 60, 300, 1800];   // seconds: immediately, 1, 5, 30 minutes

function drawAppLock() {
  const lock = appCaps.lock;
  if (!lock || typeof lock !== "object") return "";
  const can = lock.can === true, on = can && lock.on === true;   // no screen lock on the phone: off and greyed
  const sent = Array.isArray(lock.choices) && lock.choices.length > 0 && lock.choices.every((s) => Number.isInteger(s) && s >= 0);
  const choices = sent ? lock.choices : APP_LOCK_AFTER;
  const after = choices.includes(lock.after) ? lock.after : choices[0];
  const options = choices.map((s) => `<option value="${s}" ${s === after ? "selected" : ""}>${
    s ? t("settings.app_lock_min", { n: s / 60 }) : t("settings.app_lock_now")}</option>`).join("");
  return `<div class="card">
    <label class="check-line"><input type="checkbox" data-app-lock="on" ${on ? "checked" : ""} ${can ? "" : "disabled"}> ${t("settings.app_lock")}</label>
    ${can ? "" : `<p class="muted">${t("settings.app_lock_needs")}</p>`}
    ${on ? `<label class="field-line">${t("settings.app_lock_after")} <select data-app-lock="after">${options}</select></label>` : ""}
  </div>`;
}

function drawGameSettings() {
  const levels = ["easy", "normal", "hard", "hardcore"].map((d) =>
    `<option value="${d}" ${d === S.difficulty_tomorrow ? "selected" : ""}>${t("difficulty." + d)}</option>`).join("");
  const hours = S.limits.deadline_hours.map((h) =>
    `<option value="${h}" ${h === S.account.battle_deadline_hour ? "selected" : ""}>${fmtHour(h)}</option>`).join("");
  const starts = [0, 6].map((d) =>   // 0 = Monday, 6 = Sunday, like Python's weekday()
    `<option value="${d}" ${d === (S.week_start_next ?? S.week_start) ? "selected" : ""}>${weekdayName(d === 0 ? 1 : 7)}</option>`).join("");
  const startPlanned = S.week_start_next !== null
    ? `<p class="muted">${t("settings.week_start_planned", { date: fmtDate(S.week_start_from), weekday: weekdayName(S.week_start_next === 0 ? 1 : 7) })}</p>` : "";
  const planned = S.difficulty_tomorrow !== S.difficulty
    ? `<p class="muted">${t("settings.difficulty_planned", { now: t("difficulty." + S.difficulty), next: t("difficulty." + S.difficulty_tomorrow) })}</p>` : "";
  return `
    <div class="card">
      <h2>${t("settings.game")}</h2>
      <label class="field-line">${t("settings.difficulty")} <select data-setting="difficulty">${levels}</select></label>
      ${planned}
      <p class="muted">${t("settings.difficulty_hint")}</p>
      <label class="field-line">${t("settings.battle_deadline")} <select data-setting="battle_deadline">${hours}</select></label>
      <p class="muted">${t("settings.battle_deadline_hint")}</p>
      <label class="field-line">${t("settings.week_start")} <select data-setting="week_start">${starts}</select></label>
      ${startPlanned}
      <p class="muted">${t("settings.week_start_hint")}</p>
    </div>`;
}

// The own logins, one per device (server: sessions.py). Their own address (/api/sessions):
// only fetched while ⚙ is open. Afterwards only this card is drawn again, not the whole page.
let devices = null;   // last list from the server, null = not fetched yet

async function loadSessions() {
  try {
    devices = (await api("/api/sessions")).sessions;
    const card = $("#sessions-card");
    if (card) card.outerHTML = drawSessions();
  } catch (e) { toast(e.message, "error"); }
}

// Before the list has arrived (or if it couldn't be fetched) the Home Assistant row still shows:
// it comes from the account, so its 🗑 always works.
function drawSessions() {
  const when = (iso) => iso ? `${fmtDate(iso)} ${fmtTime(iso)}` : "–";
  const rows = (devices ?? []).map((s) => `<div class="shop-row session">
      <span class="title">${esc(s.name || s.device || t("settings.session_unknown"))}
        ${s.current ? `<span class="badge here">${t("settings.session_this")}</span>` : ""}
        <small class="muted">${esc(t("settings.session_seen", { when: when(s.last_seen) }))}</small></span>
      <button class="btn small" data-action="session-rename" data-id="${s.id}" title="${t("settings.session_rename")}">${icon("pencil")}</button>
      ${s.current ? "" : `<button class="btn small red" data-action="session-end" data-id="${s.id}" title="${t("settings.session_end")}">${icon("door")}</button>`}
    </div>`).join("") + drawHaDevice(when);
  const others = (devices ?? []).some((s) => !s.current);
  return `
    <div class="card" id="sessions-card">
      <h2>${t("settings.sessions")}</h2>
      ${rows}
      ${others ? `<form id="sessions-form">
        <input name="password" type="password" placeholder="${t("settings.old_password")}" required maxlength="256" autocomplete="current-password">
        <button class="btn red">${t("settings.sessions_end_others")}</button>
      </form>` : ""}
    </div>`;
}

// The own Home Assistant token as one more "device" in the list: it is a way into the game too.
// Not a session (HA sends the token, no cookie), so it comes from the account, not from /api/sessions.
// "Used" is stored as "2026-12-10 20:00"; with a "T" it reads like the other times.
function drawHaDevice(when) {
  const a = S.account;
  if (!a.ha_token) return "";
  const used = a.ha_token_used ? t("settings.ha_used", { when: when(a.ha_token_used.replace(" ", "T")) })
    : t("settings.ha_never_used");
  return `<div class="shop-row session">
      <span class="title">${icon("home")} ${t("settings.ha")} <small class="muted">${esc(used)}</small></span>
      <button class="btn small red" data-action="ha-token-delete" title="${t("settings.ha_delete")}">${icon("trash")}</button>
    </div>`;
}

// Home Assistant token of the own account: make or renew it. The server only knows its hash, so the
// token itself is shown once, right after it was made. Whether there is one, when HA last used it
// and deleting it: in the list of logged-in devices (drawHaDevice).
function drawHaToken() {
  const a = S.account;
  return `
    <div class="card">
      <h2>${t("settings.ha")}</h2>
      ${a.ha_token ? "" : `<p>${t("settings.ha_none")}</p>`}
      <form id="ha-token-form">
        <input name="password" type="password" placeholder="${t("settings.old_password")}" required maxlength="256" autocomplete="current-password">
        ${a.totp ? codeInput() : ""}
        <p class="muted">${t(a.ha_token ? "settings.ha_renew_hint" : "settings.ha_hint")}</p>
        <button class="btn">${t(a.ha_token ? "settings.ha_renew" : "settings.ha_create")}</button>
      </form>
    </div>`;
}

// Two-factor login (server: totp.py): off → password → QR code and first code → on, with recovery
// codes shown once. totpSetup/totpCodes live outside S, so a redraw after any click keeps them.
// deno-lint-ignore prefer-const -- changed in another file (lint sees one file at a time)
let totpSetup = null;   // { secret, uri, qr } while setting up
// deno-lint-ignore prefer-const -- changed in another file (lint sees one file at a time)
let totpCodes = null;   // recovery codes right after they were made

// With two-factor login on, lasting changes (switch it off, new recovery codes, HA token) also need a
// code from the app (or a recovery code), like the login. maxlength 40 = totp.CODE_MAX.
const codeInput = () =>
  `<input name="code" placeholder="${t("login.code")}" required maxlength="40" autocomplete="one-time-code" autocapitalize="none">`;

// A QR code as SVG, from the server's rows of "1" (dark) and "0" (light), with the quiet zone around it.
function qrSvg(rows) {
  const size = rows.length;
  let path = "";
  rows.forEach((row, y) => [...row].forEach((c, x) => { if (c === "1") path += `M${x} ${y}h1v1h-1z`; }));
  return `<svg class="qr" viewBox="-4 -4 ${size + 8} ${size + 8}" shape-rendering="crispEdges" role="img"
      aria-label="${t("settings.totp_qr")}"><rect x="-4" y="-4" width="${size + 8}" height="${size + 8}" fill="#fff"/>
      <path d="${path}" fill="#000"/></svg>`;
}

function drawTotp() {
  const a = S.account;
  let body;
  if (totpCodes) {
    body = `
      <p>${t("settings.totp_codes_hint")}</p>
      <pre class="recovery-codes">${totpCodes.map(esc).join("\n")}</pre>
      <div class="dev-tools">
        <button type="button" class="btn small grey" data-action="totp-copy">${t("settings.totp_copy")}</button>
        <button type="button" class="btn small" data-action="totp-codes-done">${t("settings.totp_codes_done")}</button>
      </div>`;
  } else if (a.totp) {
    body = `
      <p>${icon("ok")} ${t("settings.totp_is_on")} <span class="muted">${t("settings.totp_left", { count: a.totp_recovery_left })}</span></p>
      <form id="totp-form">
        <input name="password" type="password" placeholder="${t("settings.old_password")}" required maxlength="256" autocomplete="current-password">
        ${codeInput()}
        <div class="dev-tools">
          <button type="button" class="btn small grey" data-action="totp-recovery">${t("settings.totp_new_codes")}</button>
          <button type="button" class="btn small red" data-action="totp-off">${t("settings.totp_off")}</button>
        </div>
      </form>`;
  } else if (totpSetup) {
    const grouped = totpSetup.secret.match(/.{1,4}/g).join(" ");
    body = `
      <p>${t("settings.totp_scan")}</p>
      ${qrSvg(totpSetup.qr)}
      <p class="muted">${t("settings.totp_manual")}<br><code class="totp-secret">${esc(grouped)}</code></p>
      <p><a href="${esc(totpSetup.uri)}">${t("settings.totp_open_app")}</a></p>
      <form id="totp-enable-form">
        <input name="code" placeholder="${t("login.code")}" required maxlength="10" inputmode="numeric" autocomplete="one-time-code">
        <div class="dev-tools">
          <button class="btn">${t("settings.totp_enable")}</button>
          <button type="button" class="btn grey" data-action="totp-cancel">${t("cancel")}</button>
        </div>
      </form>`;
  } else {
    body = `
      <p class="muted">${t("settings.totp_hint")}</p>
      <form id="totp-setup-form">
        <input name="password" type="password" placeholder="${t("settings.old_password")}" required maxlength="256" autocomplete="current-password">
        <button class="btn">${t("settings.totp_setup")}</button>
      </form>`;
  }
  return `<div class="card" id="totp-card"><h2>${t("settings.totp")}</h2>${body}</div>`;
}

// Only for testers and admins. Before switching on: a warning and one button.
// After: the tools. Each button sends its tool (and step) to /api/dev/<tool>; the server decides.
function drawDev() {
  if (!S.dev) {
    return `
    <div class="card">
      <h2>${esc(t("settings.dev"))}</h2>
      <p class="muted">${t("settings.dev_hint")}</p>
      <button class="btn grey" data-action="dev-enable">${t("settings.dev_enable")}</button>
    </div>`;
  }
  const tool = (name, label, step = "") =>
    `<button class="btn small" data-action="dev" data-id="${name}" data-step="${step}">${t(label)}</button>`;
  const items = S.dev.items.map((k) => `<option value="${k}">${esc(itemName(k))}</option>`).join("");
  return `
    <div class="card">
      <h2>${esc(t("settings.dev"))}</h2>
      <p>${t("settings.dev_time", { date: fmtDate(S.dev.now), time: fmtTime(S.dev.now) })}</p>
      <div class="dev-tools">${tool("level", "dev.level")}${tool("gold", "dev.gold")}${tool("heal", "dev.heal")}</div>
      <div class="dev-tools"><select id="dev-item">${items}</select>${tool("item", "dev.item")}</div>
      <div class="dev-tools"><select id="dev-encounter">${S.dev.encounters.map((k) => `<option value="${k}">${esc(t("encounter." + k))}</option>`).join("")}</select>
        <button class="btn small" data-action="dev-encounter">${t("dev.encounter")}</button></div>
      <div class="dev-tools">${tool("time", "dev.hour", "hour")}${tool("time", "dev.day", "day")}${tool("time", "dev.day_change", "day_change")}</div>
      <div class="dev-tools"><input type="datetime-local" id="dev-jump" value="${S.dev.now.slice(0, 16)}" aria-label="${t("dev.jump")}">
        <button class="btn small" data-action="dev-jump">${t("dev.jump")}</button></div>
      <p class="muted">${t("dev.time_hint")}</p>
      <button class="btn red" data-action="dev-reset">${t("dev.reset")}</button>
    </div>`;
}

// Only for admins: all accounts (role, new password, delete) and a form for a new one.
// The server refuses what is not allowed (e.g. the last admin), the app only shows its message.
function accountRow(a) {
  const roles = ["user", "tester", "admin"].map((r) =>
    `<option value="${r}" ${r === a.role ? "selected" : ""}>${t("role." + r)}</option>`).join("");
  const test = (a.test_account ? `<span class="badge test">TEST</span>` : "")
    + (a.totp ? ` <span class="badge here" title="${t("settings.totp")}">2FA</span>` : "");
  const seen = a.last_active ? t("settings.account_seen", { when: `${fmtDate(a.last_active)} ${fmtTime(a.last_active)}` })
    : t("settings.account_never_seen");
  return `<div class="shop-row session">
      <span class="title">${esc(a.name)} ${test} <small class="muted">${esc(seen)}</small></span>
      <select data-role="${a.id}" aria-label="${t("settings.role")}">${roles}</select>
      <button class="btn small" data-action="account-password" data-id="${a.id}" title="${t("settings.reset_password")}">${icon("key")}</button>
      ${a.totp ? `<button class="btn small grey" data-action="account-totp-off" data-id="${a.id}" title="${t("settings.totp_admin_off")}">${icon("unlock")}</button>` : ""}
      <button class="btn small red" data-action="account-delete" data-id="${a.id}" title="${t("settings.delete_account")}">${icon("trash")}</button>
    </div>`;
}

function drawAccounts() {
  const roles = ["user", "tester", "admin"].map((r) =>
    `<label><input type="radio" name="role" value="${r}" ${r === "user" ? "checked" : ""}><span>${t("role." + r)}</span></label>`).join("");
  return `
    <div class="card">
      <h2>${t("settings.accounts")}</h2>
      <p class="muted">${t("settings.admin_hint")}</p>
      ${(S.accounts || []).map(accountRow).join("")}
      <h3>${t("settings.signup")}</h3>
      <label class="check-line"><input type="checkbox" data-signup ${S.signup ? "checked" : ""}> ${t("settings.signup_on")}</label>
      <p class="muted">${esc(t("settings.signup_hint"))}</p>
      <h3>${t("settings.new_account")}</h3>
      <form id="account-form">
        <input name="username" placeholder="${t("login.name")}" required maxlength="30" pattern="[A-Za-z0-9_.\\-]+" autocomplete="off">
        <input name="password" type="password" placeholder="${t("settings.password_hint")}" required minlength="8" maxlength="256" autocomplete="new-password">
        <div class="choice">${roles}</div>
        <button class="btn">${t("create")}</button>
      </form>
    </div>`;
}


// Only for admins: both texts in Markdown, saved together.
function drawLegal() {
  const field = (kind) => `<h3>${t("legal." + kind)}</h3>
      <textarea name="${kind}" rows="6" maxlength="20000" aria-label="${t("legal." + kind)}">${esc(legalTexts?.[kind] || "")}</textarea>`;
  return `
    <div class="card">
      <h2>${t("settings.legal")}</h2>
      <form id="legal-form">
        ${field("imprint")}
        ${field("privacy")}
        <p class="muted">${t("settings.legal_hint")}</p>
        <button class="btn">${t("save")}</button>
      </form>
    </div>`;
}

// The pause days: a setting of the game (see drawSettings), not part of the chronicle.
// Planned from tomorrow on (a range), or today with the quota (the server checks quota and check days).
function drawPause() {
  const q = S.pause_quota;
  const today = S.pause_today
    ? `<p>${t("pause.today_paused")}</p>`
    : `<div class="row"><button class="btn small" data-action="pause-today" ${q.left && !S.closed ? "" : "disabled"}>${t("pause.today")}</button>
        <span class="muted">${q.left ? t("pause.quota", { left: q.left, max: q.max, days: q.window }) : t("pause.quota_none", { day: q.next })}</span></div>`;
  const tomorrow = addDays(S.today, 1);
  return `<div class="card">
      <h2>${t("pause.title")}</h2>
      <p class="muted">${t("pause.hint")}</p>
      ${today}
      <form id="pause-form" class="row">
        <input type="date" name="from" required min="${tomorrow}" value="${tomorrow}" aria-label="${t("pause.from")}" style="flex:2">
        <input type="date" name="to" min="${tomorrow}" aria-label="${t("pause.to")}" style="flex:2">
        <button class="btn small">${t("pause.add")}</button></form>
      ${pauseRanges(S.pauses).map(([a, b]) => `<div class="shop-row"><span class="title">${a === b ? fmtDate(a) : `${fmtDate(a)} – ${fmtDate(b)}`}</span><button class="x" data-action="pause-remove" data-id="${a}/${b}" title="${t("quest.delete")}" aria-label="${t("quest.delete")}">${icon("cross")}</button></div>`).join("")}
    </div>`;
}

// Neighbouring pause days shown as one range: the server keeps one row per day.
function pauseRanges(days) {
  const ranges = [];
  for (const d of days) {
    const last = ranges.at(-1);
    if (last && addDays(last[1], 1) === d) last[1] = d;
    else ranges.push([d, d]);
  }
  return ranges;
}

// The drafts' saves (see DRAFTS in core.js) return true when the server took them: "save all" goes on only then.
function saveOwnCss() {   // load() afterwards puts the new CSS on (takePrefs)
  return saveDraft($("#custom-css"), async () => {
    const r = await run("/api/settings", { custom_css: $("#custom-css").value });
    if (r) toast(t("settings.css_saved"));
    return r;
  });
}

// Not run(): the stored copy may only be dropped after a successful save, so a failed one
// never redraws the form empty (saving that would delete both texts).
function saveLegal() {
  const f = $("#legal-form");
  return saveDraft(f, async () => {
    try {
      await api("/api/legal", { imprint: f.imprint.value, privacy: f.privacy.value });
      legalTexts = null;   // load() fetches the cleaned texts and the links again
      await load();
      toast(t("settings.legal_saved"));
      return true;
    } catch (err) { toast(err.message, "error"); }
  });
}
