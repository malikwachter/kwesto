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
// "settings:<group>:<title key>": that group of ⚙, scrolled to the card with that title.
const HELP_JUMP_ICONS = { settings: "gear", shop: "coin", hero: "shield", stats: "sort", chronicle: "book", new: "pencil" };

function helpLink(label, to) {
  return `<button class="help-go" data-action="help-go" data-kind="${esc(to)}">${icon(HELP_JUMP_ICONS[to.split(":")[0]] || "right")}${esc(label)}</button>`;
}

function helpGo(to) {
  const [page, group, title] = to.split(":");
  if (page === "new") return openQuestForm(null);
  openTab(page);
  if (!group) return;
  openSettingsGroup(group);
  const want = plain(t(title));
  const head = [...document.querySelectorAll(`#page-settings [data-group="${group}"] .card > h2`)]
    .find((h) => h.textContent.trim().startsWith(want));
  head?.closest(".card").scrollIntoView({ block: "start" });   // on a phone all groups follow each other
}

function drawHelp() {
  if (!HELP) return;
  const params = helpParams(HELP);
  const open = new Set([...document.querySelectorAll("#page-help details[open]")].map((d) => d.dataset.topic));
  $("#page-help").innerHTML = `<div class="card help wide">
    <h2>${esc(t("tab.help"))}</h2>
    <div class="row"><button class="btn small" data-action="tour-again">${t("tour.again")}</button>
      <button class="btn small" data-action="practice">${t("tour.practice")}</button></div>
    ${HELP_TOPICS.filter(([topic]) => topic !== "mood" || HELP.mood).map(([topic, picture]) => `
      <details data-topic="${topic}" ${open.has(topic) ? "open" : ""}>
        <summary>${icon(picture)} <span>${esc(t("help." + topic))}</span></summary>
        <ul>${helpLines(topic, params)}</ul>
      </details>`).join("")}
  </div>`;
}
