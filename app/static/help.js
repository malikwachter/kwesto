// Kwesto – the interface: the help page (a short version of the rules).

// ------------------------------------------------------------------ Help
// The texts are in the language files ("help.<topic>" is the title, "help.<topic>.1", ".2" … its lines,
// as many as the file has). The numbers in them come from the server (/api/help, game/help.py), so they
// are this player's own (day change, difficulty, pause days left) and follow knobs.py when a rule changes.
// Each topic is a <details>: the browser opens and closes it, nothing to keep track of.
let HELP = null;   // last numbers from the server

// Topic and its pixel icon, in reading order. "mood" only while the logbook is on.
const HELP_TOPICS = [
  ["quests", "checkbox_done"], ["habits", "repeat"], ["day", "swords"], ["items", "flask"], ["boss", "monster"],
  ["pet", "paw"], ["death", "skull"], ["streak", "fire"], ["pause", "pause"], ["phase", "phase_rest"],
  ["mood", "moon"], ["encounters", "people"], ["badges", "trophy"], ["gold", "coin"], ["pages", "book"],
  ["settings", "gear"],
];

async function loadHelp() {
  try {
    HELP = await api("/api/help");
    drawHelp();
  } catch (e) { toast(e.message, "error"); }
}

// The numbers as the texts want them: hours on the player's clock, the difficulty by name,
// and the few lines that read differently for some players (a missed day that kills, no healing).
function helpParams(h) {
  return {
    ...h,
    day_change: fmtHour(h.day_change),
    deadline: fmtHour(h.deadline),
    difficulty: t("difficulty." + h.difficulty),
    miss: h.full_miss >= 100 ? t("help.kills") : t("help.hp", { n: h.full_miss }),
    heal: h.heal ? t("help.heal", { n: h.heal }) : t("help.no_heal"),
  };
}

// A little markup inside the help texts, so a card can be more than one sentence:
//   a line break starts a new row; "# Title" is a small heading row; a row that starts with {i:name}
//   gets that icon in its own column; **term** is a key word; [[value]] is a number to notice
//   ([[hp:…]] red like life, [[ok:…]] jade like XP); [Label](target) jumps there (see helpGo).
// Each piece is escaped on its own, so nothing from a text can become HTML.
const HELP_MARKUP = /\[\[(?:(hp|ok):)?(.+?)\]\]|\[([^\]]+)\]\(([\w:.]+)\)|\*\*(.+?)\*\*/g;
const HELP_ROW_ICON = /^\uE000([a-z_]+)\uE001\s*/;   // the marker t() leaves for {i:name}

function helpRich(text) {
  let out = "", last = 0;
  for (const m of text.matchAll(HELP_MARKUP)) {
    out += esc(text.slice(last, m.index));
    if (m[2] !== undefined) out += `<span class="help-val ${m[1] || ""}">${esc(m[2])}</span>`;
    else if (m[3] !== undefined) out += helpLink(m[3], m[4]);
    else out += `<b class="help-term">${esc(m[5])}</b>`;
    last = m.index + m[0].length;
  }
  return out + esc(text.slice(last));
}

function helpRow(line) {
  if (line.startsWith("# ")) return `<div class="help-head">${helpRich(line.slice(2))}</div>`;
  const m = line.match(HELP_ROW_ICON);
  return m ? `<div class="help-row">${icon(m[1])}<span>${helpRich(line.slice(m[0].length))}</span></div>`
    : `<div class="help-row plain"><span>${helpRich(line)}</span></div>`;
}

function helpLines(topic, params) {
  const cards = [];
  for (let n = 1; STRINGS.en[`help.${topic}.${n}`]; n++) {
    cards.push(`<li>${t(`help.${topic}.${n}`, params).split("\n").map(helpRow).join("")}</li>`);
  }
  return cards.join("");
}

// ------------------------------------------------------------------ Jumps
// Targets: a page ("shop", "hero", "stats", "chronicle"), "new" (the quest form) or
// "settings:<topic>" or "settings:<topic>:<line>": that topic of ⚙, with that line opened.
const HELP_JUMP_ICONS = { settings: "gear", shop: "coin", hero: "shield", stats: "sort", chronicle: "book", new: "pencil" };

function helpLink(label, to) {
  return `<button class="help-go" data-action="help-go" data-kind="${esc(to)}">${icon(HELP_JUMP_ICONS[to.split(":")[0]] || "right")}${esc(label)}</button>`;
}

function helpGo(to) {
  const [page, topic, line] = to.split(":");
  if (page === "new") return openQuestForm(null);
  openTab(page);
  if (topic) openSettingsGroup(topic, line);
}

function drawHelp() {
  if (!HELP) return;
  const params = helpParams(HELP);
  const page = $("#page-help");
  const open = new Set([...page.querySelectorAll("details[open]")].map((d) => d.dataset.topic));
  if (!$("#help-q")) {   // once: the search field keeps its text and the cursor over a redraw
    page.innerHTML = `<div class="help-top"><label class="settings-find">${icon("search")}<input id="help-q" type="search" autocomplete="off" enterkeyhint="search"></label>
      <button type="button" class="settings-back" id="help-back" data-action="help-back" hidden></button></div>
      <div class="card help help-hits" id="help-hits" hidden></div>
      <p class="settings-none muted" id="help-none" hidden></p>
      <div class="card help wide" id="help-topics"></div>`;
  }
  $("#help-q").placeholder = t("help.search");
  $("#help-q").setAttribute("aria-label", t("help.search"));
  $("#help-none").textContent = t("settings.search_none");
  $("#help-back").innerHTML = `${icon("left")} ${t("settings.search_back")}`;
  $("#help-topics").innerHTML = `<h2>${esc(t("tab.help"))}</h2>
    <div class="row"><button class="btn small" data-action="tour-again">${t("tour.again")}</button>
      <button class="btn small" data-action="practice">${t("tour.practice")}</button></div>
    ${HELP_TOPICS.filter(([topic]) => topic !== "mood" || HELP.mood).map(([topic, picture]) => `
      <details data-topic="${topic}" ${open.has(topic) ? "open" : ""}>
        <summary>${icon(picture)} <span>${esc(t("help." + topic))}</span></summary>
        <ul>${helpLines(topic, params)}</ul>
      </details>`).join("")}`;
  helpShow();
}

// ------------------------------------------------------------------ Search
// Results are the lines with the word, under their topic. A tap opens the topic at that line; "Search
// results" above it leads back. The rules for comparing words are in find.js.
let helpQuery = "";
let helpJumped = false;   // a result was opened: its topic shows, the search waits behind "back"

// Everything a result can be: each topic's title, each small heading, each row. words = its own words,
// other = the words around it (heading, topic), which only help when several words are typed.
function helpPlaces() {
  return [...document.querySelectorAll("#help-topics details")].flatMap((topic) => {
    const title = topic.querySelector("summary span");
    const titleWords = textWords(title.textContent), more = textWords(STRINGS[LANG]["help.words." + topic.dataset.topic] ?? "");
    return [{ el: topic.querySelector("summary"), topic, title: true, words: titleWords, more, other: [] },
      ...[...topic.querySelectorAll("li > div")].map((el) => {
        const isHead = el.classList.contains("help-head");
        const head = isHead ? null : el.parentElement.querySelector(".help-head");
        const terms = [...el.querySelectorAll(".help-term")].flatMap((b) => textWords(b.textContent));
        return { el, topic, terms: isHead ? textWords(el.textContent) : terms, words: textWords(el.textContent), more: [],
          other: [...titleWords, ...more, ...(head ? textWords(head.textContent) : [])] };
      })];
  });
}

// 0 = the topic's title, 1 = a key word or small heading, 2 = in the line, 3 = another word for the topic,
// 4 = only with a typo; null = not at all. At least one typed word has to be the place's own.
function helpRank(place, typed) {
  const has = (words, q) => words.some((w) => w.startsWith(q) || inside(q) && w.includes(q));
  let own = false;
  const ranks = typed.map((q) => {
    let rank = null;
    if (has(place.words, q)) rank = place.title ? 0 : has(place.terms, q) ? 1 : 2;
    else if (has(place.more, q)) rank = 3;
    else if (q.length >= TYPO_MIN && [...place.words, ...place.more].some((w) => oneTypo(q, w))) rank = 4;
    if (rank !== null) own = true;
    return rank ?? (has(place.other, q) ? 3 : null);
  });
  return !own || ranks.includes(null) ? null : Math.max(...ranks);
}

function helpShow() {
  const typed = textWords(helpQuery), searching = typed.length > 0 && !helpJumped;
  let found = searching ? helpPlaces().map((p, i) => ({ ...p, i, rank: helpRank(p, typed) })).filter((p) => p.rank !== null) : [];
  if (found.some((p) => p.rank < 4)) found = found.filter((p) => p.rank < 4);   // a typo only if nothing else fits
  // The best topic first, and in each the best line first (equal ones stay in reading order)
  const topics = new Map();
  for (const p of found) topics.set(p.topic, [...(topics.get(p.topic) ?? []), p]);
  const best = (places) => Math.min(...places.map((p) => p.rank));
  $("#help-hits").innerHTML = [...topics].sort(([, a], [, b]) => best(a) - best(b)).map(([topic, places]) =>
    `<h2 class="group-title">${esc(topic.querySelector("summary span").textContent)}</h2>${
      places.sort((a, b) => a.rank - b.rank).map((p) => helpHit(p, typed)).join("")}`).join("");
  $("#help-hits").hidden = !found.length;
  $("#help-none").hidden = !searching || found.length > 0;
  $("#help-topics").hidden = searching;
  $("#help-back").hidden = !helpJumped;
  document.dispatchEvent(new Event("kwestoback"));   // for the app, see kwestoCanGoBack in app.js
}

// A copy of the line, the letters marked in it. The arrow is the button for keyboard and screen reader;
// a tap anywhere on the line does the same. Links inside the line keep working.
function helpHit(place, typed) {
  const copy = place.title ? Object.assign(document.createElement("div"), { className: "help-row", innerHTML: place.el.innerHTML }) : place.el.cloneNode(true);
  copy.classList.remove("help-found");
  const texts = document.createTreeWalker(copy, NodeFilter.SHOW_TEXT), nodes = [];
  while (texts.nextNode()) nodes.push(texts.currentNode);
  for (const node of nodes) {
    const marked = document.createElement("template");
    marked.innerHTML = markLetters(node.data, typed);
    node.replaceWith(marked.content);
  }
  return `<div class="help-hit" data-action="help-hit" data-id="${place.i}">${copy.outerHTML}
    <button type="button" data-action="help-hit" data-id="${place.i}" aria-label="${esc(place.el.textContent.trim())}">${icon("right")}</button></div>`;
}

function openHelpHit(i) {
  const { el, topic, title } = helpPlaces()[i];
  helpJumped = true;
  helpShow();
  topic.open = true;
  el.scrollIntoView({ block: title ? "start" : "center", behavior: "instant" });
  el.classList.add("help-found");   // lights up twice, so you see where you landed
  el.addEventListener("animationend", () => el.classList.remove("help-found"), { once: true });
}

// One step back: opened line → results → the whole help. false = already there.
const helpCanGoBack = () => !$("#page-help").hidden && (helpJumped || helpQuery !== "");
function helpBack() {
  if (!helpCanGoBack()) return false;
  if (helpJumped) helpJumped = false;
  else helpHome();
  helpShow();
  scrollTo({ top: 0 });
  return true;
}

function helpHome() {
  helpQuery = "";
  helpJumped = false;
  if (!$("#help-q")) return;
  $("#help-q").value = "";
  helpShow();
}

document.addEventListener("input", (e) => {
  if (e.target.id !== "help-q") return;
  helpQuery = e.target.value;
  helpJumped = false;
  helpShow();
});
