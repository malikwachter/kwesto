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

function helpLines(topic, params) {
  const lines = [];
  for (let n = 1; STRINGS.en[`help.${topic}.${n}`]; n++) lines.push(`<li>${esc(t(`help.${topic}.${n}`, params))}</li>`);
  return lines.join("");
}

function drawHelp() {
  if (!HELP) return;
  const params = helpParams(HELP);
  const open = new Set([...document.querySelectorAll("#page-help details[open]")].map((d) => d.dataset.topic));
  $("#page-help").innerHTML = `<div class="card help wide">
    <h2>${esc(t("tab.help"))}</h2>
    ${HELP_TOPICS.filter(([topic]) => topic !== "mood" || HELP.mood).map(([topic, picture]) => `
      <details data-topic="${topic}" ${open.has(topic) ? "open" : ""}>
        <summary>${icon(picture)} <span>${esc(t("help." + topic))}</span></summary>
        <ul>${helpLines(topic, params)}</ul>
      </details>`).join("")}
  </div>`;
}
