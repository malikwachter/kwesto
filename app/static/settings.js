// Kwesto – the interface: what the lines of the settings page (⚙) hold: look, quests, game rules, time,
// reminders, the Android app, account, devices, two-factor login, backup, Home Assistant, dev mode, admin.
// The page around them (topics, kinds of lines, search) is settings-page.js. New settings get a line in the
// topic they belong to, and other words for the search in every language ("settings.words.<id>").

// The state shown in a line with an arrow. Most often you don't need to open it at all.
const SETTINGS_STATES = {
  labels: () => S.labels.length || "",
  pause: () => {
    const next = pauseRanges(S.pauses)[0];
    return S.pause_today ? t("settings.state_today") : !next ? t("settings.state_none")
      : next[0] === next[1] ? fmtDate(next[0]) : `${fmtDate(next[0])} – ${fmtDate(next[1])}`;
  },
  calendar: () => onOff(S.account.calendar_link),
  mood: () => onOff(S.mood.on),
  totp: () => onOff(S.account.totp),
  sessions: () => deviceCount(),
  css: () => onOff(prefs.css && ownCss.text.trim()),
  ha: () => onOff(S.account.ha_token),
  widgets: () => t("settings.state_widgets", { n: (appCaps?.widgets ?? []).filter((w) => APP_WIDGETS.includes(w?.key) && w.placed).length }),
  app_backup: () => {
    const b = appCaps?.backup;
    return !b?.folder ? onOff(false) : backupProblem(b) ? t("settings.state_problem") : isDay(b.last) ? fmtDate(b.last) : onOff(true);
  },
  dev: () => onOff(S.dev),
  accounts: () => (S.accounts || []).length || "",
};
const onOff = (on) => t(on ? "settings.app_on" : "settings.app_off");
const deviceCount = () => !devices ? "" : devices.length === 1 ? t("settings.state_device") : t("settings.state_devices", { n: devices.length });
const isDay = (text) => typeof text === "string" && /^\d{4}-\d{2}-\d{2}$/.test(text);

// A display setting (saved in the account, see loadPrefs) as a list or a switch.
const prefSelect = (key, options) => `<select data-pref="${key}">${options.map(([value, text]) =>
  `<option value="${value}" ${value === prefs[key] ? "selected" : ""}>${text}</option>`).join("")}</select>`;
const prefSwitch = (key) => setSwitch(`data-pref="${key}"`, prefs[key]);

function drawLook() {
  return setLine("theme", t("settings.theme"), prefSelect("theme", THEMES.map((m) => [m, t("settings.theme_" + m)])))
    + setLine("bars", t("settings.bars"), prefSelect("bars", BARS.map((m) => [m, t("settings.bars_" + m)])))
    + setChoice("font", t("settings.font"), "font", `data-pref="font"`, FONT_SIZES.map((f) => [f, t("settings.font_" + f)]), prefs.font)
    + setLine("start", t("settings.start_page"), prefSelect("start", PAGES.map((p) => [p, t("tab." + p)])))
    + setLine("calm", t("settings.calm"), prefSwitch("calm"))
    + (canVibrate ? setLine("vibrate", t("settings.vibrate"), prefSwitch("vibrate")) : "")
    + setLine("sound", t("settings.sound"), prefSwitch("sound"));
}

function drawQuestSettings() {
  const milestones = Array.from({ length: S.limits.milestones_max }, (_, i) => [i + 1, i + 1]);
  return setGo("view", t("view.title"), `data-action="view-open"`)
    + setLine("done", t("settings.done"), prefSelect("done", DONE_MODES.map((m) => [m, t("settings.done_" + m)])))
    + setLine("confirm_delete", t("settings.confirm_delete"), prefSwitch("confirm_delete"))
    + setLine("trash_days", t("settings.trash_days"), prefSelect("trash_days",
      TRASH_DAYS.map((n) => [n, n ? t("settings.trash_after", { n }) : t("settings.trash_never")])))
    + setChoice("weight", t("settings.weight"), "pref-weight", `data-pref="weight"`, [1, 2, 3].map((w) => [w, esc(t("weight." + w))]), prefs.weight)
    + setLine("milestones", t("settings.milestones"), prefSelect("milestones", milestones))
    + setPage("labels", t("settings.labels"), drawLabelSettings())
    + setPage("calendar", t("settings.calendar"), drawCalendarSettings());
}

// The calendar feed: a link for a calendar app (server: game/feed.py, ical.py). What goes in counts at the
// app's next fetch, the link stays. Like the Home Assistant token it is made with the password and shown
// once (showCalendarLink), the server only knows its hash.
function drawCalendarSettings() {
  const a = S.account;
  const row = (key) => `<label class="set-row"><span>${t("settings." + key)}</span>${prefSwitch(key)}</label>`;
  const title = (on, text) => `<label><input type="radio" name="cal_names" value="${on}" data-pref="cal_names" ${
    prefs.cal_names === on ? "checked" : ""}><span>${text}</span></label>`;
  const link = !a.calendar_link ? `<p>${t("settings.cal_none")}</p>` : `
      ${setHead(t("settings.cal_what"))}<div class="cal-rows">${["cal_projects", "cal_todos", "cal_pauses"].map(row).join("")}</div>
      ${setHead(t("settings.cal_titles"))}
      <div class="choice">${title(true, t("settings.cal_named"))}${title(false, t("settings.cal_neutral"))}</div>
      <div class="cal-used"><span class="muted">${esc(calendarUsed())}</span>${calendarDelete()}</div>
      ${setHead(t("settings.cal_renew"))}`;
  return `${link}
      <form id="calendar-form">
        <input name="password" type="password" placeholder="${t("settings.old_password")}" required maxlength="256" autocomplete="current-password">
        ${a.totp ? codeInput() : ""}
        <p class="muted">${t(a.calendar_link ? "settings.cal_renew_hint" : "settings.cal_hint")}</p>
        <button class="btn">${t(a.calendar_link ? "settings.cal_renew" : "settings.cal_create")}</button>
      </form>`;
}
const calendarUsed = () => {
  const used = S.account.calendar_used?.replace(" ", "T");
  return used ? t("settings.cal_used", { when: `${fmtDate(used)} ${fmtTime(used)}` }) : t("settings.cal_never_used");
};
const calendarDelete = () =>
  `<button class="btn small red" data-action="calendar-delete" title="${t("settings.cal_delete")}">${icon("trash")}</button>`;

// The link, right after it was made. webcal:// is how a calendar app says "I subscribe to addresses":
// one tap hands the link over. An account that never chose a language follows the browser, which the
// calendar app doesn't know: the link says it then.
function showCalendarLink(path) {
  const link = location.origin + path + (S.account.language ? "" : "?lang=" + LANG);
  $("#calendar-dialog .cal-ready").innerHTML = `${sprite("calendar_page", 8)}<i class="ring"></i>`;
  $("#calendar-dialog .cal-link").textContent = link;
  $("#calendar-open").href = link.replace(/^http/, "webcal");
  $("#calendar-dialog").showModal();
}
// "Shown once" also means: it doesn't stay in the hidden popup.
$("#calendar-dialog").addEventListener("close", () => {
  $("#calendar-dialog .cal-link").textContent = "";
  $("#calendar-open").removeAttribute("href");
});

// Own CSS: saved with a button, not while typing, so a half-written rule can't hide the box you type in.
// The switch (prefs.css) turns it off without losing the text. 20000 = CUSTOM_CSS_MAX in prefs.py.
function drawOwnCss() {
  return setPage("css", t("settings.custom_css"), `
      <label class="set-row"><span>${t("settings.css_on")}</span>${prefSwitch("css")}</label>
      <textarea id="custom-css" class="code" rows="6" maxlength="20000" spellcheck="false" autocapitalize="none" aria-label="${t("settings.custom_css")}"
        placeholder=".card { border-radius: 8px; }">${esc(ownCss.text)}</textarea>
      <p class="muted">${t("settings.css_hint")}</p>
      <div class="dev-tools spread">
        <button class="btn" data-action="save-css">${t("settings.css_save")}</button>
        <button class="btn grey" data-action="css-guides">${t("settings.css_guides")}</button>
      </div>`);
}

// Day change and time zone live in the account: the server's rules need them.
// A change that would skip or repeat a game day waits for the next one (clock_next):
// the lists then show the waiting values, and a line below says from when they count.
function drawTimeSettings() {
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
    ? esc(t("settings.clock_planned", { hour: next.day_change_hour, zone: zoneName(next.timezone) })) : "";
  // Each choice shows itself with today's date / 16:30, so no extra explanation is needed.
  const dates = DATE_LOOKS.map((m) => [m, m === "auto" ? `${t("settings.date_auto")} (${fmtDate(S.today, m)})` : fmtDate(S.today, m)]);
  return setChoice("language", t("settings.language"), "lang", `data-action="language"`, Object.entries(LANGUAGES), LANG)
    + setLine("date", t("settings.date"), prefSelect("date", dates))
    + setLine("clock", t("settings.time"), prefSelect("clock", CLOCKS.map((c) => [c, fmtHour(16, "30", c)])))
    + setLine("day_change", t("settings.day_change"), `<select data-setting="day_change">${hours}</select>`, t("settings.day_change_hint"))
    + setLine("timezone", t("settings.timezone"), `<select data-setting="timezone">${options}</select>`, planned);
}

// The own account. The import replaces the whole game and asks for the password.
function drawAccountSettings() {
  const password = `<input name="password" type="password" placeholder="${t("settings.old_password")}" required maxlength="256" autocomplete="current-password">`;
  return `<p class="set-info">${esc(t("settings.logged_in_as", { name: S.account.name, role: t("role." + S.account.role) }))}</p>`
    + setPage("password", t("settings.change_password"), `<form id="password-form">
        <input name="old" type="password" placeholder="${t("settings.old_password")}" required maxlength="256" autocomplete="current-password">
        <input name="new" type="password" placeholder="${t("settings.password_hint")}" required minlength="8" maxlength="256" autocomplete="new-password">
        <p class="muted">${t("settings.password_logout_hint")}</p>
        <button class="btn">${t("save")}</button>
      </form>`)
    + setPage("totp", t("settings.totp"), drawTotp())
    + setPage("sessions", t("settings.sessions"), drawSessions())
    + setPage("backup", t("settings.data"), `<div class="dev-tools">
        <button class="btn grey" data-action="export" data-id="game">${t("settings.export_game")}</button>
        <button class="btn grey" data-action="export" data-id="all">${t("settings.export_all")}</button>
      </div>
      <form id="import-form">
        <h3>${t("settings.import")}</h3>
        <input name="file" type="file" accept=".json,application/json" required>
        ${password}
        <p class="muted">${t("settings.import_hint")}</p>
        <button class="btn red">${t("settings.import")}</button>
      </form>`)
    + setPage("delete_account", t("settings.delete_account"), `<form id="delete-account-form">
        ${password}
        <button class="btn red">${t("settings.delete_account")}</button>
      </form>`);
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

// The Android app's notifications: one switch per kind (PREFS in prefs.py remind_*), in the same groups as
// the app's notification channels. They live in the account, so a browser shows them too, but only the
// app sends. "Advanced" (sound, importance …) is Android's own channel screen: only an app that can open it.
const REMIND_GROUPS = {
  day: ["remind_evening", "remind_hour", "remind_daily", "remind_morning", "remind_morning_hour"],
  battle: ["remind_battle", "remind_result", "remind_hp", "remind_lonely", "remind_badge", "remind_encounter"],
  deadlines: ["remind_due", "remind_overdue", "remind_week_goal", "remind_goal"],
  review: ["remind_review", "remind_sticky", "remind_promote"],
};
// Shown only if the app says it can do it (kwestoApp.promote: Android 16's highlighted notifications).
const REMIND_APP_ONLY = { remind_promote: "promote" };
const REMIND_HOURS = { remind_hour: [18, 19, 20, 21, 22, 23], remind_morning_hour: [6, 7, 8, 9, 10, 11] };   // PREFS in prefs.py

const remindShown = (key) => !REMIND_APP_ONLY[key] || APP?.[REMIND_APP_ONLY[key]] === true;

function drawReminders() {
  const line = (key) => setLine(key, t("settings." + key), REMIND_HOURS[key]
    ? prefSelect(key, REMIND_HOURS[key].map((h) => [h, fmtHour(h)])) : prefSwitch(key));
  return (APP?.reminders ? "" : `<p class="set-info">${t("settings.reminders_app_only")}</p>`)
    + Object.entries(REMIND_GROUPS).map(([name, keys]) =>
      setHead(t("settings.remind_group_" + name)) + keys.filter(remindShown).map(line).join("")).join("")
    + (APP?.reminders ? setGo("remind_advanced", t("settings.remind_advanced"), `data-action="app-notifications"`) : "");
}

// The topic "App": only inside the Android app, once it told the page what it can (appCaps, about.js).
// Every permission line opens Android's own page, also when it is on: taking a permission back should be
// as easy as giving it. A placed widget has no button, since only the home screen itself can remove it.
const APP_WIDGETS = ["right_now", "hero", "boss", "habits", "habit", "pet", "stage", "streak", "project"];   // an unknown key (a newer app) has no name here and is left out

// A tiny picture of each widget, drawn from the page's own parts so it follows the color scheme.
const APP_WIDGET_PREVIEW = {
  right_now: () => `<b>${t("settings.app_widget_right_now")}</b>
    <span>${icon("checkbox")}<i class="stroke"></i></span><span>${icon("checkbox")}<i class="stroke"></i></span>`,
  hero: () => `<span>${sprite("hero", 2)}<span class="widget-bars"><span class="bar xp"><i style="width:60%"></i></span>
    <span class="bar hp"><i style="width:80%"></i></span></span></span>`,
  boss: () => `<span>${sprite("slime", 2)}<span class="widget-bars"><span class="bar boss"><i style="width:55%"></i></span>
    <span>${icon("swords")}<i class="stroke"></i></span></span></span>`,
  habits: () => `<b>${t("settings.app_widget_habits")}</b>
    <span><i class="stroke"></i>${icon("checkbox")}</span><span><i class="stroke"></i>${icon("checkbox")}</span>`,
  habit: () => `<span>${icon("checkbox")}<i class="stroke"></i></span>`,
  // The player's own pet, or a fox while the egg has not hatched yet
  pet: () => `<div class="meadow">${sprite(S.pet ? petPicture(S.pet) : "fox", 1)}</div><b>${esc(S.pet ? petName(S.pet) : t("settings.app_widget_pet"))}</b>`,
  // The quest page's stage, tiny: the pet at the flag, the boss in its night
  stage: () => `<div class="tiny-stage"><span>${sprite(S.pet ? petPicture(S.pet) : "fox", 1)}</span>${sprite("st_flag", 2)}<span>${sprite(S.boss?.image || "slime", 1)}</span></div>`,
  // The flame, the days, and a brick for each quest the day needs
  streak: () => `<div class="tiny-streak">${sprite("i:fire", 3)}<b>${S.player.streak}</b></div><div class="tiny-bricks"><i class="on"></i><i class="on"></i><i></i></div>`,
  // The wall of the project's page (siege.js): cleared, the next milestone, later
  project: () => `<b>${t("settings.app_widget_project")}</b><div class="siege"><div class="blocks">${["11", "10", "00"].map((bricks, k) =>
    `<div class="blk${k === 1 ? " next" : ""}">${[...bricks].map((b) => `<i class="${b === "1" ? "on" : ""}"></i>`).join("")}</div>`).join("")}</div></div>`,
};

// Daily backup into a folder the player picked on the phone (the app saves POST /api/export there).
// The folder's name comes from the phone: escaped like any foreign text. A problem turns the light red.
const APP_BACKUP_PROBLEMS = ["folder_gone", "failed", "test_time"];   // an unknown one (a newer app) shows no line
const backupProblem = (b) => APP_BACKUP_PROBLEMS.includes(b.problem) ? b.problem : null;

function drawAppBackup() {
  const b = appCaps.backup;
  if (!b || typeof b !== "object") return "";   // an app without the feature: no row
  const folder = typeof b.folder === "string" && b.folder ? b.folder : null;
  const problem = backupProblem(b);
  const ok = folder !== null && !problem;
  const state = t(ok ? "settings.app_on" : "settings.app_off");
  const button = (what, key, grey = true) =>
    `<button class="btn${grey ? " grey" : ""} small" data-action="app-backup" data-kind="${what}">${t(key)}</button>`;
  const last = isDay(b.last)
    ? t("settings.app_backup_last", { date: fmtDate(b.last) }) : t("settings.app_backup_none");
  return setPage("app_backup", t("settings.app_backup"), `<div class="field-line"><span><i class="app-state ${ok ? "on" : "off"}" role="img" aria-label="${state}" title="${state}"></i>
      ${folder === null ? t("settings.app_off") : esc(folder)}</span>
      <span>${folder === null ? button("folder", "settings.app_backup_choose", false)
        : button("folder", "settings.app_change") + " " + button("off", "settings.app_backup_off")}</span></div>
    ${folder === null ? "" : `<p class="muted">${last}</p>`}
    ${problem ? `<p class="muted">${t("settings.app_backup_" + problem)}</p>` : ""}`);
}

function drawAppSettings() {
  const perm = (kind, offNote) => {
    if (typeof appCaps[kind] !== "boolean") return "";   // exact: null below Android 12
    const on = appCaps[kind];
    return setGo("app_" + kind, t("settings.app_" + kind), `data-action="app-permission" data-kind="${kind}"`,
      `<i class="app-state ${on ? "on" : "off"}"></i><span class="set-state">${onOff(on)}</span>`, on ? "" : t(offNote));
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
  return drawAppAccounts() + perm("notify", "settings.app_notify_off") + perm("exact", "settings.app_exact_off")
    + (widgets ? setPage("widgets", t("settings.app_widgets"), `<div class="app-widgets">${widgets}</div>`) : "")
    + drawAppIcon() + drawAppLock() + drawAppBackup();
}

// Several accounts and servers live in the app (a phone's matter): the row only opens the app's own switcher.
// An app that can't do it leaves "accounts" out: no row.
function drawAppAccounts() {
  const n = appCaps.accounts?.count;
  return Number.isInteger(n) ? setGo("app_accounts", t("settings.app_accounts"), 'data-action="app-accounts"', `<span class="set-state">${n}</span>`) : "";
}

// The app's icon on the home screen in the colors chosen in ⚙. Like the lock it belongs to the phone:
// the app keeps it and says what is on (an older app leaves "icon" out: no row). Android only swaps
// the icon once the app is left, so the line says so; otherwise the switch seems to do nothing.
function drawAppIcon() {
  const own = appCaps.icon;
  if (!own || typeof own !== "object") return "";
  return setLine("app_icon", t("settings.app_icon"), setSwitch("data-app-icon", own.on === true), t("settings.app_icon_hint"));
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
  return setLine("app_lock", t("settings.app_lock"), setSwitch(`data-app-lock="on" ${can ? "" : "disabled"}`, on), can ? "" : t("settings.app_lock_needs"))
    + (on ? setLine("app_lock_after", t("settings.app_lock_after"), `<select data-app-lock="after">${options}</select>`) : "");
}

// Difficulty and battle deadline live in the account too. A new difficulty only counts from
// tomorrow (the server decides), so the line tells what is planned next to today's level.
function drawGameSettings() {
  const levels = ["easy", "normal", "hard", "hardcore"].map((d) =>
    `<option value="${d}" ${d === S.difficulty_tomorrow ? "selected" : ""}>${t("difficulty." + d)}</option>`).join("");
  const hours = S.limits.deadline_hours.map((h) =>
    `<option value="${h}" ${h === S.account.battle_deadline_hour ? "selected" : ""}>${fmtHour(h)}</option>`).join("");
  const starts = [0, 6].map((d) =>   // 0 = Monday, 6 = Sunday, like Python's weekday()
    `<option value="${d}" ${d === (S.week_start_next ?? S.week_start) ? "selected" : ""}>${weekdayName(d === 0 ? 1 : 7)}</option>`).join("");
  const startPlanned = S.week_start_next !== null
    ? t("settings.week_start_planned", { date: fmtDate(S.week_start_from), weekday: weekdayName(S.week_start_next === 0 ? 1 : 7) }) : "";
  const planned = S.difficulty_tomorrow !== S.difficulty
    ? t("settings.difficulty_planned", { now: t("difficulty." + S.difficulty), next: t("difficulty." + S.difficulty_tomorrow) }) : "";
  return setLine("difficulty", t("settings.difficulty"), `<select data-setting="difficulty">${levels}</select>`, planned, t("settings.difficulty_hint"))
    + setLine("battle_deadline", t("settings.battle_deadline"), `<select data-setting="battle_deadline">${hours}</select>`, t("settings.battle_deadline_hint"))
    + setLine("week_start", t("settings.week_start"), `<select data-setting="week_start">${starts}</select>`, startPlanned, t("settings.week_start_hint"))
    + setPage("pause", t("pause.title"), drawPause())
    + setPage("mood", t("mood.title"), drawMoodSettings());
}

// The own logins, one per device (server: sessions.py). Their own address (/api/sessions):
// only fetched while ⚙ is open. Afterwards only this list is drawn again, not the whole page.
let devices = null;   // last list from the server, null = not fetched yet

async function loadSessions() {
  try {
    devices = (await api("/api/sessions")).sessions;
    const list = $("#sessions-list");
    if (!list) return;
    const putBack = keepForms($("#page-settings"));
    list.outerHTML = drawSessions();
    putBack();
    settingsStates();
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
    </div>`).join("") + drawHaDevice(when) + drawCalendarDevice();
  const others = (devices ?? []).some((s) => !s.current);
  return `<div id="sessions-list">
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

// The calendar link too: whoever has it can read along.
const drawCalendarDevice = () => !S.account.calendar_link ? "" : `<div class="shop-row session">
      <span class="title">${icon("calendar")} ${t("settings.calendar")} <small class="muted">${esc(calendarUsed())}</small></span>
      ${calendarDelete()}
    </div>`;

// Home Assistant token of the own account: make or renew it. The server only knows its hash, so the
// token itself is shown once, right after it was made. Whether there is one, when HA last used it
// and deleting it: in the list of logged-in devices (drawHaDevice).
function drawHaToken() {
  const a = S.account;
  return setPage("ha", t("settings.ha"), `
      ${a.ha_token ? "" : `<p>${t("settings.ha_none")}</p>`}
      <form id="ha-token-form">
        <input name="password" type="password" placeholder="${t("settings.old_password")}" required maxlength="256" autocomplete="current-password">
        ${a.totp ? codeInput() : ""}
        <p class="muted">${t(a.ha_token ? "settings.ha_renew_hint" : "settings.ha_hint")}</p>
        <button class="btn">${t(a.ha_token ? "settings.ha_renew" : "settings.ha_create")}</button>
      </form>`);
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
  return body;
}

// Only for testers and admins. Before switching on: a warning and one button.
// After: the tools. Each button sends its tool (and step) to /api/dev/<tool>; the server decides.
function drawDev() {
  if (!S.dev) {
    return setPage("dev", esc(t("settings.dev")), `
      <p class="muted">${t("settings.dev_hint")}</p>
      <button class="btn grey" data-action="dev-enable">${t("settings.dev_enable")}</button>`);
  }
  const tool = (name, label, step = "") =>
    `<button class="btn small" data-action="dev" data-id="${name}" data-step="${step}">${t(label)}</button>`;
  const items = S.dev.items.map((k) => `<option value="${k}">${esc(itemName(k))}</option>`).join("");
  return setPage("dev", esc(t("settings.dev")), `
      <p>${t("settings.dev_time", { date: fmtDate(S.dev.now), time: fmtTime(S.dev.now) })}</p>
      <div class="dev-tools">${tool("level", "dev.level")}${tool("gold", "dev.gold")}${tool("heal", "dev.heal")}</div>
      <div class="dev-tools"><select id="dev-item">${items}</select>${tool("item", "dev.item")}</div>
      <div class="dev-tools"><select id="dev-encounter">${S.dev.encounters.map((k) => `<option value="${k}">${esc(t("encounter." + k))}</option>`).join("")}</select>
        <button class="btn small" data-action="dev-encounter">${t("dev.encounter")}</button></div>
      <div class="dev-tools">${tool("time", "dev.hour", "hour")}${tool("time", "dev.day", "day")}${tool("time", "dev.day_change", "day_change")}</div>
      <div class="dev-tools"><input type="datetime-local" id="dev-jump" value="${S.dev.now.slice(0, 16)}" aria-label="${t("dev.jump")}">
        <button class="btn small" data-action="dev-jump">${t("dev.jump")}</button></div>
      <p class="muted">${t("dev.time_hint")}</p>
      <button class="btn red" data-action="dev-reset">${t("dev.reset")}</button>`);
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
  return setPage("accounts", t("settings.accounts"), `<p class="muted">${t("settings.admin_hint")}</p>
      ${(S.accounts || []).map(accountRow).join("")}`)
    + setLine("signup", t("settings.signup"), setSwitch("data-signup", S.signup), `${t("settings.signup_on")}. ${esc(t("settings.signup_hint"))}`)
    + setPage("new_account", t("settings.new_account"), `
      <form id="account-form">
        <input name="username" placeholder="${t("login.name")}" required maxlength="30" pattern="[A-Za-z0-9_.\\-]+" autocomplete="off">
        <input name="password" type="password" placeholder="${t("settings.password_hint")}" required minlength="8" maxlength="256" autocomplete="new-password">
        <div class="choice">${roles}</div>
        <button class="btn">${t("create")}</button>
      </form>`);
}


// Only for admins: both texts in Markdown, saved together.
function drawLegal() {
  const field = (kind) => `<h3>${t("legal." + kind)}</h3>
      <textarea name="${kind}" rows="6" maxlength="20000" aria-label="${t("legal." + kind)}">${esc(legalTexts?.[kind] || "")}</textarea>`;
  return setPage("legal", t("settings.legal"), `
      <form id="legal-form">
        ${field("imprint")}
        ${field("privacy")}
        <p class="muted">${t("settings.legal_hint")}</p>
        <button class="btn">${t("save")}</button>
      </form>`);
}

// The pause days: a setting of the game (see drawGameSettings), not part of the chronicle.
// Planned from tomorrow on (a range), or today with the quota (the server checks quota and check days).
function drawPause() {
  const q = S.pause_quota;
  const today = S.pause_today
    ? `<p>${t("pause.today_paused")}</p>`
    : `<div class="row"><button class="btn small" data-action="pause-today" ${q.left && !S.closed ? "" : "disabled"}>${t("pause.today")}</button>
        <span class="muted">${q.left ? t("pause.quota", { left: q.left, max: q.max, days: q.window }) : t("pause.quota_none", { day: q.next })}</span></div>`;
  const tomorrow = addDays(S.today, 1);
  return `
      <p class="muted">${t("pause.hint")}</p>
      ${today}
      <form id="pause-form" class="row">
        <input type="date" name="from" required min="${tomorrow}" value="${tomorrow}" aria-label="${t("pause.from")}" style="flex:2">
        <input type="date" name="to" min="${tomorrow}" aria-label="${t("pause.to")}" style="flex:2">
        <button class="btn small">${t("pause.add")}</button></form>
      ${pauseRanges(S.pauses).map(([a, b]) => `<div class="shop-row"><span class="title">${a === b ? fmtDate(a) : `${fmtDate(a)} – ${fmtDate(b)}`}</span><button class="x" data-action="pause-remove" data-id="${a}/${b}" title="${t("quest.delete")}" aria-label="${t("quest.delete")}">${icon("cross")}</button></div>`).join("")}`;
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
