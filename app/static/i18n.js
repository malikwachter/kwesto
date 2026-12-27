// Translations. Every text the player sees lives in a file per language (i18n-en.js, i18n-de.js),
// under a key. The server only sends keys plus values (e.g. "msg.level_up" with {level: 3}),
// t() looks up the text in the current language and fills in the {blanks}.
//
// Adding a language: copy i18n-en.js to i18n-<code>.js (e.g. "fr"), change STRINGS.en to STRINGS.fr,
// translate the texts on the right. Then add it to LANGUAGES below, to index.html and sw.js after the
// other languages, and to LANGUAGES in accounts.py. Missing keys fall back to English.

// Filled by the language files, which come after this one (index.html).
const STRINGS = {};

// Language names, each written in its own language, for the buttons on the settings page.
// Also the list of languages there are: the texts are not loaded yet when pickLanguage() runs.
const LANGUAGES = { de: "Deutsch", en: "English" };
const LANG_STORAGE = "kw-lang";   // key in localStorage

// The current language: the saved choice, else the browser language, else English.
// `let` because setLanguage() changes it later.
let LANG = pickLanguage();

function pickLanguage() {
  let saved = null;
  try { saved = localStorage.getItem(LANG_STORAGE); } catch { /* storage blocked: just don't remember */ }
  if (LANGUAGES[saved]) return saved;
  const browser = (navigator.language || "en").slice(0, 2);   // "de-DE" → "de"
  return LANGUAGES[browser] ? browser : "en";
}

// Switches the language and remembers it in this browser. Redrawing is up to the caller (app.js).
function setLanguage(lang) {
  if (!LANGUAGES[lang]) return;
  LANG = lang;
  try { localStorage.setItem(LANG_STORAGE, lang); } catch { /* see above */ }
  translatePage();
}

// Looks up a text and fills in the {blanks}. Some values are keys themselves
// and get translated first: item, boss, encounter, festival, species, rarity, field, result, day and last_day (dates), hour (a number).
function t(key, params = {}) {
  const p = { ...params };
  // An erased quest (chronicle.py erase) left its old battles and entries with an empty title
  for (const k of ["title", "quest", "project"]) if (p[k] === "") p[k] = t("archive.erased");
  if (p.item) p.item = itemName(p.item);
  if (p.boss) p.boss = t("boss." + p.boss);
  if (p.encounter) p.encounter = t("encounter." + p.encounter);
  if (p.festival) p.festival = t("festival." + p.festival);
  if (p.badge) p.badge = t("badge." + p.badge, { step: p.step });   // "badge.level" + 25 → "Level 25"
  if (p.species) {
    p.species = t("pet." + p.species);
    p.pet = p.pet_name || p.species;   // without its own name the pet is called like its species
  }
  if (p.rarity) p.rarity = t("rarity." + p.rarity);
  if (p.field) p.field = t("field." + p.field);
  if (p.result) p.result = t("result." + p.result);
  if (p.setting) p.setting = t("settings." + p.setting);
  if (p.day) p.day = fmtDate(p.day);
  if (p.last_day) p.last_day = fmtDate(p.last_day);
  if (typeof p.hour === "number") p.hour = fmtHour(p.hour);   // 4 → "4:00" or "4:00 AM"
  if (typeof p.factor === "number") p.factor = p.factor.toLocaleString(LANG);   // 1.2 → "1,2" in German
  const text = (STRINGS[LANG]?.[key] ?? STRINGS.en[key] ?? key).replace(ICON_TAG, (all, name) => mark(name));
  return text.replace(/\{(\w+)\}/g, (all, name) => (p[name] ?? all));
}

// Icons in texts: {i:fire} in a language file becomes the pixel symbol "fire" from sprites.js.
// t() still returns plain text: it puts a marker there (two private-use characters around the name).
// Only the template's own {i:…} count, so a quest title like "{i:fire}" stays text.
// esc() (core.js) turns markers into pictures after escaping, so every esc(t(…)) shows them;
// plain() drops them where no picture fits (tooltip, placeholder, <option>).
const ICON_TAG = /\{i:([a-z0-9_]+)\}/g;
const ICON_MARK = /\uE000([a-z0-9_]+)\uE001/g;
const ICON_MARK_WORD = /\uE000([a-z0-9_]+)\uE001( ?[^\s\uE000]*)/g;   // with the word after it
const mark = (name) => "\uE000" + name + "\uE001";
// A star is part of the meaning ("12 ★" in a tooltip), so it stays as a character.
const plain = (text) => String(text).replace(ICON_MARK, (all, name) => (name === "star" ? "★" : ""))
  .replace(/ {2,}/g, " ").trim();
const tPlain = (key, params) => plain(t(key, params));

// A message from the server ({key, params}) as text.
const tm = (m) => t(m.key, m.params);

function itemName(key) {
  return t(`item.${key}.name`);
}

// Weapons and armor share one description each; the numbers come from items.py.
function itemText(key, info) {
  if (info.type === "weapon") return t("item.weapon.text", info);
  if (info.type === "armor") return t("item.armor.text", info);
  return t(`item.${key}.text`, info);
}

// How dates and times look (⚙ Display, PREFS in prefs.py "date" and "clock"). core.js fills it in
// from the account; the defaults are how Kwesto always looked.
const TIME_LOOK = { date: "auto", clock: "24" };

// "auto" leaves the date to the browser (Intl) in the chosen language; the others are fixed patterns.
// The second value is only for the examples in ⚙, which show every choice side by side.
function fmtDate(iso, look = TIME_LOOK.date) {
  const [y, m, d] = iso.slice(0, 10).split("-");
  if (look === "iso") return `${y}-${m}-${d}`;   // with the year: clear across New Year
  if (look === "dmy") return `${Number(d)}.${Number(m)}.`;
  if (look === "mdy") return `${Number(m)}/${Number(d)}`;
  return new Date(iso.slice(0, 10) + "T12:00:00").toLocaleDateString(LANG, { day: "numeric", month: "numeric" });
}
function fmtTime(iso) {
  if (TIME_LOOK.clock === "24") return iso.slice(11, 16);   // "09:05", as it always was
  return fmtHour(Number(iso.slice(11, 13)), iso.slice(14, 16));
}
// An hour (0–23) like 4:00 or 4:00 AM. 12-hour clocks have no 0: midnight is 12 AM, noon 12 PM.
function fmtHour(hour, minutes = "00", clock = TIME_LOOK.clock) {
  if (clock === "24") return `${hour}:${minutes}`;
  return `${hour % 12 || 12}:${minutes} ${t(hour < 12 ? "time.am" : "time.pm")}`;
}
// 1 = Monday … 7 = Sunday. 2024-01-01 was a Monday, so day n of that week is weekday n.
function weekdayName(n) {
  return new Date(2024, 0, n).toLocaleDateString(LANG, { weekday: "short" });
}
function monthName(n) {
  return new Date(2024, n - 1, 1).toLocaleDateString(LANG, { month: "short" });
}

// The short text for a rhythm, e.g. "Mon, Wed, Fri" or "on day 1, 15 in Jan, Jul".
function rhythmText(parts) {
  if (!parts) return "";
  if (parts.every) return t("rhythm.every", { n: parts.every });
  const texts = [];
  if (parts.days.length) texts.push(t("rhythm.on_days", { days: parts.days.join(", ") }));
  if (parts.weekdays.length && parts.weekdays.length < 7) texts.push(parts.weekdays.map(weekdayName).join(", "));
  let text = texts.join(t("rhythm.or")) || t("rhythm.daily");
  if (parts.months.length) text += t("rhythm.in_months", { months: parts.months.map(monthName).join(", ") });
  return text;
}

// Fills the fixed texts in index.html: data-i18n="key" sets the text,
// data-i18n-html the HTML (no icons there), data-i18n-placeholder the placeholder, data-i18n-title the tooltip.
function translatePage() {
  document.documentElement.lang = LANG;
  document.querySelectorAll("[data-i18n]").forEach((el) => (el.innerHTML = esc(t(el.dataset.i18n))));   // esc: icons
  document.querySelectorAll("[data-i18n-html]").forEach((el) => (el.innerHTML = t(el.dataset.i18nHtml)));
  document.querySelectorAll("[data-i18n-placeholder]").forEach((el) => (el.placeholder = tPlain(el.dataset.i18nPlaceholder)));
  document.querySelectorAll("[data-i18n-title]").forEach((el) => (el.title = tPlain(el.dataset.i18nTitle)));
}
