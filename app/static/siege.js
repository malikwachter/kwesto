// Kwesto – the interface: a project's boss card. With a deadline its wall is HP bar and timeline in one
// (server: timeline and raid_hp in game/projects.py). Only a picture: the boss does no damage.
// One block per check (milestone or deadline), in it one brick per task due by then, as high as its stars.
// A done task leaves only the green floor, so what is still gold is the boss's HP. Red stripes: the time
// so far asks for this task already.

const BRICKS_JOINED = 25;   // more tasks than this: the bricks stand without gaps, the wall's outline stays
const BRICKS_MELTED = 60;   // … than this: a brick would be thinner than a pixel, one bar per part instead
const raidSeen = {};        // project id → HP last drawn, the boss flinches once when they went down
// deno-lint-ignore prefer-const
let siegePick = null;       // { project, day }: the check whose text shows instead of the next one's

// The project's tasks in the order the wall falls: done ones first.
const siegeTasks = (p) => S.quests.filter((q) => q.project_id === p.id && q.kind === "todo")
  .sort((a, b) => (b.done - a.done) || a.id - b.id);

// How many tasks belong to each check: up to its goal, never fewer than the one before, the last takes the rest.
// A missed one keeps only what was done by its day once a later check asks for no more than it did (the deadline moved
// back): what was missing is due there now. With nothing left it is no block but a thin red post.
function siegeParts(checks, total) {
  let before = 0;
  return checks.map((c, i) => {
    const again = c.result === "missed" && checks.slice(i + 1).some((later) => later.need <= c.need);
    const upTo = i === checks.length - 1 ? total : Math.min(total, Math.max(before, again ? c.need - c.missing : c.need));
    const part = [before, upTo];
    before = upTo;
    return part;
  });
}
const siegePosts = (checks, total) => siegeParts(checks, total).map(([from, to], k) => from === to && checks[k].result === "missed");
const SIEGE_POST = 11;      // a post and the gap next to it in pixels, as in quest-page.css

// Where today is on the wall, for CSS: every part is equally wide, whatever its days, only the posts are thin.
function siegeToday(line, next, posts) {
  if (next < 0) return "100%";
  const from = next ? line.checks[next - 1].day : line.start, to = line.checks[next].day;
  const days = (a, b) => (Date.parse(b) - Date.parse(a)) / 864e5;
  const share = Math.min(1, Math.max(0, days(from, S.today) / Math.max(1, days(from, to))));
  const thin = posts.filter(Boolean).length, passed = posts.slice(0, next).filter(Boolean).length;
  const at = (next - passed + share) / (posts.length - thin);
  return `calc(${at * 100}% + ${(passed - at * thin) * SIEGE_POST}px)`;
}

// The wall. thin: without texts, for the small boss card and the project's card in the list.
function siegeWall(p, thin) {
  const line = p.timeline, tasks = siegeTasks(p), total = tasks.length;
  const done = tasks.filter((q) => q.done).length;
  const next = p.done ? -1 : line.checks.findIndex((c) => c.result === "open");
  const late = line.plan === "behind";
  const melted = total > BRICKS_MELTED, look = melted ? "melted" : total > BRICKS_JOINED ? "joined" : "";
  const missing = (i) => i >= done && i < line.asked;
  const posts = siegePosts(line.checks, total);
  const blocks = siegeParts(line.checks, total).map(([from, to], k) => {
    let bricks;
    if (melted) {   // three stretches: cleared, missing, still standing
      const cleared = Math.min(to, Math.max(from, done)), asked = Math.min(to, Math.max(cleared, line.asked));
      bricks = [["on", cleared - from], ["miss", asked - cleared], ["", to - asked]]
        .filter(([, n]) => n).map(([name, n]) => `<i class="${name}" style="flex:${n}"></i>`).join("");
    } else {
      bricks = tasks.slice(from, to).map((q, j) => {
        const i = from + j;
        return `<i class="${i < done ? "on" : missing(i) ? "miss" : ""}${i === done - 1 ? " new" : ""}" data-w="${q.weight}"></i>`;
      }).join("");
    }
    const c = line.checks[k], name = `blk${k === next ? " next" : ""}${posts[k] ? " post" : ""}`;
    return thin ? `<div class="${name}">${bricks}</div>`
      : `<button type="button" class="${name}" data-action="siege-check" data-id="${p.id}/${c.day}" aria-label="${esc(plain(`${fmtDate(c.day)}: ${siegeResult(c, done)}`))}">${bricks}</button>`;
  }).join("");
  return `<div class="siege ${look}${thin ? " thin" : ""}${late ? " late" : ""}"${thin ? ` role="img" aria-label="${esc(plain(siegePlan(p) || t("project.tasks", p.tasks)))}"` : ""}>
    <div class="blocks">${blocks}</div>${p.done ? "" : `<div class="arrow" style="left:${siegeToday(line, next, posts)}">${icon("down")}</div>`}</div>`;
}

const siegeResult = (c, done) => c.result === "missed" ? t("siege.missing", { n: c.missing })
  : c.result === "met" ? t("siege.met") : `${done}/${c.need}`;

// Below the big wall: start, the next milestone (or the one tapped) and the deadline.
function siegeText(p) {
  const { start, checks } = p.timeline, last = checks.length - 1, picked = siegePick?.project === p.id ? siegePick.day : null;
  let k = checks.findIndex((c) => c.day === picked);
  if (k < 0) k = checks.findIndex((c) => c.result === "open");
  const c = !p.done && (k !== last || picked) && checks[k];   // the deadline has its own text already
  const posts = siegePosts(checks, p.tasks.total), blocks = posts.filter((x) => !x).length;
  const at = k + 1 - posts.slice(0, k).filter(Boolean).length;   // the text stands below its block
  const side = at <= blocks / 3 ? "left" : at > blocks * 2 / 3 ? "right" : "";
  return `<div class="siege-text"><span>${esc(t("siege.start"))}<b>${fmtDate(start)}</b></span>
    <span class="mid ${side}">${c ? `<b>${fmtDate(c.day)}</b>${esc(siegeResult(c, p.tasks.done))}` : ""}</span>
    <span class="end">${esc(t("siege.deadline"))}<b>${fmtDate(p.deadline)}</b></span></div>`;
}

// "on track" or "3 day(s) behind" (nothing without a deadline, and none past it: "overdue since" says it)
const siegePlan = (p) => p.timeline?.plan && !p.overdue ? t(`siege.${p.timeline.plan}`, { days: p.timeline.behind_days }) : "";
const siegePlanTag = (p) => {
  const text = siegePlan(p);
  return text && ` · <span class="siege-plan ${p.timeline.plan}">${esc(text)}</span>`;
};

// Boss and wall side by side. Without a deadline a plain HP bar stands in the wall's place.
function raidBoss(p, thin = false) {
  const { hp, hp_max } = p.raid;
  const state = hp_max && !hp ? "defeated" : hp < (raidSeen[p.id] ?? hp) ? "hit" : "";
  raidSeen[p.id] = hp;
  const wall = p.timeline && p.tasks.total;   // a project without tasks shows a full boss: nothing is won yet
  const left = wall ? siegeWall(p, thin) + (thin ? "" : siegeText(p)) : hp_max ? bar(hp, hp_max, "raid", `HP ${hp}/${hp_max}`) : bar(1, 1, "raid");
  return `<div class="raid ${state}"><div class="field">${left}</div>
    <div class="foe">${sprite("raid_fort", thin ? 2 : 4, state === "defeated" ? "dim" : "")}${wall && !thin ? `<span>HP ${hp}/${hp_max}</span>` : ""}</div></div>`;
}

// The arrow on the boss card: small or whole, remembered in the account for all projects.
const raidArrow = () => `<button type="button" class="tool-btn" data-action="raid-open" aria-expanded="${prefs.raid_open}" title="${t(prefs.raid_open ? "siege.less" : "siege.more")}">${icon(prefs.raid_open ? "up" : "down")}</button>`;

// The small boss card: what matters at a glance. A tap opens the form like on the whole card.
function raidSmall(p) {
  const parts = [t("project.tasks", p.tasks), p.deadline ? dueText(p, p.deadline) : t("project.no_deadline")];
  const classes = ["quest", "project", "stacked", "raid-small", p.done && "done", p.overdue && "overdue", p.due_is_today && "due-today"].filter(Boolean).join(" ");
  return `<div class="${classes}" data-action="edit" data-id="${p.id}">
    <div class="raid-top"><div class="title">${esc(p.title)}</div>${raidArrow()}</div>${stamp(p)}
    ${raidBoss(p, true)}
    <div class="meta">${parts.map((x) => `<span>${esc(x)}</span>`).join(" · ")}${siegePlanTag(p)}</div>
  </div>`;
}
