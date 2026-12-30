// Kwesto – the interface: hero (inventory, badges), shop, chronicle and archive.

function drawHero() {
  const p = S.player;
  const stacks = bagStacks();
  const shown = stacks.filter((s) => prefs.bag === "all" || bagGroup(s.item) === prefs.bag);
  const item = shown.find((s) => s.key === selectedItem);   // one chosen in another tab stays hidden here
  $("#page-hero").innerHTML = `
    <div class="card hero-card">
      <!-- The stage: a big hero. Later, worn items and looks can be stacked on top of it here. -->
      <div class="hero-stage">${sprite("hero", 8)}</div>
      <div>
        <h2>${t("hero.title", { level: p.level })}</h2>
        <p>${esc(t("hero.stats", { attack: p.attack, protection: p.protection, best: p.best_streak }))}</p>
      </div>
    </div>
    ${petCard(S.pet)}
    ${badgeCard(S.achievements)}
    <div class="card wide" data-tour="bag">
      <h2>${t("inventory.title")}</h2>
      <div class="choice small bag-tabs">${BAG_TABS.map((b) => `<label><input type="radio" name="bag" value="${b}" data-pref="bag"
        ${prefs.bag === b ? "checked" : ""}><span>${t("inventory." + b)}</span></label>`).join("")}</div>
      ${shown.length ? `<div class="grid bag">${shown.map(itemSlot).join("")}</div>` : `<p class="muted">${t("inventory.empty")}</p>`}
      ${item ? itemInfo(item) : shown.length ? `<p class="muted">${t("inventory.tap")}</p>` : ""}
    </div>`;
}

// The pet's card: its numbers, built like the hero's. Before the first win there is only a pale paw: the egg
// isn't there until a boss drops it. The pet itself stands on the quest page (stage.js).
function petCard(p) {
  if (!p) return `<div class="card hero-card"><div class="hero-stage">${S.egg ? sprite("egg", 5, "egg-pic") : sprite("paw", 8, "paw")}</div>
      <div><h2>${t("pet.title")}</h2><p class="muted">${t("pet.egg_hint")}</p></div></div>`;
  return `<div class="card hero-card">
      <div class="hero-stage pet-pic" data-action="pet-tap">${sprite(...petLook(p, 4))}</div>
      <div>
        <h2>${esc(t("pet.level", { name: petName(p), level: p.level }))}
          <button class="pet-rename" data-action="pet-name" title="${esc(t("pet.rename"))}" aria-label="${esc(t("pet.rename"))}">${icon("edit")}</button></h2>
        <p>${esc(t("pet.stats", { bite: p.bite, care: p.care }))}</p>
        ${p.talent ? `<p class="talent"><b>${esc(t("talent." + p.talent.key))}</b> ${esc(t(`talent.${p.talent.key}_does`, { n: p.talent.n }))}</p>` : ""}
        ${p.mood === "lonely" ? `<p class="sad">${esc(t("pet.lonely"))}</p>`
          : p.mood === "overjoyed" ? `<p>${esc(t("pet.overjoyed", { date: fmtDate(p.until) }))}</p>`
          : p.sad ? `<p class="sad">${esc(t("pet.sad_until", { date: fmtDate(p.sad_until) }))}</p>` : ""}
        ${meter(p.xp, p.xp_needed, "xp", "XP")}
        ${friendRow(p.friendship)}
      </div>
    </div>`;
}

// The friendship: its level, and the row of hearts for the next one (none with a state from before v0.14).
const friendRow = (f) => !f ? "" : `<p class="friends"><b>${esc(t("pet.friendship", { level: f.level }))}</b>
    <span class="heart-row" role="img" aria-label="${esc(t("pet.hearts", { n: f.hearts, of: f.of }))}">${
    Array.from({ length: f.of }, (_, i) => sprite("heart", 2, i < f.hearts ? "" : "no")).join("")}</span></p>`;

// A tap on the pet: it hops and three hearts rise. A sad one only stirs a little, without hearts.
function petTap(el) {
  if (isCalm()) return;
  const sad = S.pet.sad;
  el.querySelectorAll(".love").forEach((h) => h.remove());
  restart(el.querySelector(":scope > .px"), sad ? "stir" : "hop");
  if (!sad) el.insertAdjacentHTML("beforeend", [0, 1, 2].map((i) => `<i class="love" style="--n:${i}">${sprite("heart", 2)}</i>`).join(""));
}

// Badges: only the earned ones, each in the color of its highest step. What is still missing stays
// hidden; the server only says how many there are, so the bar shows "12/35".
function badgeCard(list) {
  if (!list) return "";   // a state from before badges (the page may be newer than the server for a moment)
  const chosen = list.earned.find((b) => b.key === selectedBadge);
  return `<div class="card wide">
      <h2>${t("badges.title")}</h2>
      ${bar(list.earned.length, list.total, "", t("badges.progress", { n: list.earned.length, total: list.total }))}
      ${list.earned.length ? `<div class="seals">${list.earned.map((b) => `
        <div class="slot ${b.key === selectedBadge ? "chosen" : ""}" data-action="select-badge" data-id="${b.key}" role="button" tabindex="0">
          ${seal(b.key, b.tier, 4)}<span>${esc(t("badge." + b.key, { step: b.step }))}</span>
        </div>`).join("")}</div>` : ""}
      ${chosen ? `<div class="item-info"><strong>${esc(t("badge." + chosen.key, { step: chosen.step }))}</strong>
          <p>${t("badges.earned_on", { date: fmtDate(chosen.day) })}${chosen.next === null ? ""
            : "<br>" + esc(t("badges.next", { badge: chosen.key, step: chosen.next }))}</p>
          ${APP?.share_badge === true ? `<button class="btn small" data-action="share-badge">${t("badges.share")}</button>` : ""}</div>`
        : list.earned.length ? `<p class="muted">${t("badges.tap")}</p>` : ""}
    </div>`;
}

// The bag's tabs (PREFS in prefs.py "bag"): all, or one group.
const BAG_TABS = ["all", "gear", "use", "decor"];
const BAG_ORDER = { gear: 0, use: 1, decor: 2 };

function bagGroup(key) {
  const type = itemDef(key).type;
  return type === "consumable" ? "use" : type === "decor" ? "decor" : "gear";
}

// The same items as one tile: every worn piece on its own (it has its own durability and
// its own button to take it off), the rest of a kind together with its count. Worn first, then
// gear, consumables and decor. Inside a stack the best piece comes first: equipping takes it,
// selling takes the most worn one (game/shop.py sell).
function bagStacks() {
  const worn = [], spare = {};
  for (const i of S.inventory) {
    if (i.equipped) worn.push({ key: "w" + i.id, item: i.item, pieces: [i], worn: true });
    else (spare[i.item] ||= { key: "s" + i.item, item: i.item, pieces: [], worn: false }).pieces.push(i);
  }
  const rest = Object.values(spare).sort((a, b) => BAG_ORDER[bagGroup(a.item)] - BAG_ORDER[bagGroup(b.item)]
    || itemName(a.item).localeCompare(itemName(b.item)));
  for (const s of rest) s.pieces.sort((a, b) => b.durability - a.durability || a.id - b.id);
  return [...worn, ...rest];
}

function itemSlot(s) {
  const i = s.pieces[0], info = itemDef(i.item);
  const broken = info.type === "armor" && i.durability === 0;
  return `<div class="slot ${info.rarity} ${s.worn ? "equipped" : ""} ${broken ? "broken" : ""}" data-action="select-item" data-id="${s.key}" role="button" tabindex="0">
    ${s.pieces.length > 1 ? `<span class="stack">×${s.pieces.length}</span>` : ""}
    ${sprite(info.image, 4, broken ? "dim" : "")}<span>${esc(itemName(i.item))}</span>
    ${info.type === "armor" ? `<div class="durability ${i.durability < 30 ? "low" : ""}"><i style="width:${i.durability}%"></i></div>` : ""}
  </div>`;
}

function itemInfo(s) {
  const i = s.pieces[0], info = itemDef(i.item), type = info.type;
  const all = S.inventory.filter((x) => x.item === i.item);
  const worn = all.filter((x) => x.equipped).length;
  const buttons = [];
  if (["weapon", "armor", "pet_gear"].includes(type) || info.effect === "joker") {
    buttons.push(`<button class="btn small" data-action="equip" data-id="${i.id}">${t(s.worn ? "item.unequip" : "item.equip")}</button>`);
  }
  // These work by themselves, in battle or (the hourglass) in a project's edit form
  if (type === "consumable" && !["joker", "half", "jester", "deadline"].includes(info.effect)) {
    buttons.push(`<button class="btn small" data-action="use" data-id="${i.id}">${t("item.use")}</button>`);
  }
  if (!s.worn) {   // a worn piece is never sold: take it off first
    // "All but 1" keeps one for the collection: a worn one, else the best spare. Only shown when it
    // sells more than "Sell 1" does.
    const rest = s.pieces.length - (worn ? 0 : 1);
    buttons.push(`<button class="btn small gold" data-action="sell" data-id="${i.item}">${esc(t("item.sell_one", { gold: info.sell }))}</button>`);
    if (rest > 1) buttons.push(`<button class="btn small grey" data-action="sell-rest" data-id="${i.item}">${esc(t("item.sell_rest", { gold: info.sell * rest }))}</button>`);
  }
  const count = all.length > 1 ? " · " + esc(t(worn ? "inventory.count_worn" : "inventory.count", { n: all.length, worn })) : "";
  return `<div class="item-info"><strong>${esc(itemName(i.item))}</strong> <span class="muted">${t("rarity." + info.rarity)}${count}</span>
    <p>${esc(itemText(i.item, info))}${type === "armor" ? " " + t("item.durability", { durability: i.durability }) : ""}</p>
    <div class="buttons">${buttons.join("")}</div></div>`;
}

// The wait the server worked out for a reward (game.estimate) as words: "≈ 5 days", "≈ 3 weeks".
// Empty when the gold is there already or too few days are known yet.
function waitText(w) {
  if (w.never) return t("shop.wait_never");
  if (!w.days) return "";
  const d = w.days;
  const text = d <= 1 ? t("shop.wait_day")
    : d < 14 ? t("shop.wait_days", { n: d })
    : d < 60 ? t("shop.wait_weeks", { n: Math.round(d / 7) })
    : t("shop.wait_months", { n: Math.round(d / 30) });
  return w.rough ? t("shop.wait_rough", { wait: text }) : text;
}

// The same for a price still being typed, from the savings rate: "≈ 5 days of saving" under the form.
function drawPriceWait() {
  const f = $("#reward-form"), out = $("#reward-wait");
  const price = Number(f.price.value), { rate, rough } = S.savings;
  let text = "";
  if (price > S.player.gold && rate !== null) {
    text = waitText(rate > 0 ? { days: Math.ceil((price - S.player.gold) / rate), rough } : { never: true });
  }
  out.textContent = text && t("shop.saving", { wait: text });
}

function drawGoal() {
  const g = S.rewards.find((r) => r.goal);
  if (!g) return "";
  const wait = waitText(g.wait);
  return `<div class="goal-card">${icon("target", 3)}
      <div><strong>${esc(g.title)}</strong><small class="muted">${t("shop.goal")}${wait ? " · " + esc(wait) : ""}</small></div>
      <div class="bar gold"><i style="width:${Math.max(0, Math.min(100, S.player.gold / g.price * 100))}%"></i></div>
      <small class="muted">${S.player.gold} / ${g.price}</small>
      <small class="muted">${S.savings.rate > 0 ? t("shop.goal_rate", { n: Math.round(S.savings.rate) }) : ""}</small>
    </div>`;
}

function drawShop() {
  $("#page-shop").innerHTML = `
    <div class="card" data-tour="rewards">
      <h2>${t("shop.rewards")}</h2>
      ${drawGoal()}
      ${S.rewards.map((r) => `<div class="shop-row reward" data-action="reward-edit" data-id="${r.id}" title="${t("shop.reward_edit")}" tabindex="0">
          <button class="x goal-btn ${r.goal ? "on" : ""}" data-action="reward-goal" data-id="${r.id}" title="${plain(t("shop.goal_set"))}">${icon("target")}</button>
          <span class="title">${esc(r.title)}${waitText(r.wait) ? `<small class="muted">${esc(waitText(r.wait))}</small>` : ""}</span>
          ${r.note ? `<button class="mini" data-action="reward-note" data-id="${r.id}" title="${t("quest.note")}" aria-label="${t("quest.note")}">${icon("note")}</button>` : ""}
          <button class="btn small gold" data-action="reward-buy" data-id="${r.id}" ${S.player.gold < r.price ? "disabled" : ""}>${icon("coin")} ${r.price}</button></div>`).join("")
        || `<p class="muted">${t("shop.rewards_empty")}</p>`}
      <form id="reward-form" class="row" style="margin-top:.8rem">
        <input name="title" placeholder="${t("shop.reward_placeholder")}" required maxlength="60" style="flex:2 1 0">
        <input name="price" type="number" min="1" max="100000" placeholder="${t("shop.gold_placeholder")}" required style="flex:1 1 0">
        <button class="btn small wide-btn">${t("shop.reward_add")}</button>
      </form>
      <small class="muted" id="reward-wait"></small>
    </div>
    <div class="card" data-tour="merchant">
      <h2>${t("shop.merchant")}</h2>
      ${S.shop.map((w) => `<div class="shop-row">${sprite(w.image, 3)}<span class="title">${esc(itemName(w.key))}<br><span class="muted">${esc(itemText(w.key, w))}</span></span>
          <button class="btn small gold" data-action="shop-buy" data-id="${w.key}" ${S.player.gold < w.price ? "disabled" : ""}>${icon("coin")} ${w.price}</button></div>`).join("")}
      <p class="muted">${t("shop.not_for_sale")}</p>
    </div>`;
}

// ------------------------------------------------------------------ Chronicle and archive
// The archive has its own address (/api/archive): it grows with every done to-do, so it is only
// fetched while this page is open, one page at a time ("load more" fetches the next one).
// One list of all kinds, newest first, with a filter and a search (both done by the server, so
// old entries are found too). Notes and checklists come one at a time, when a project is tapped.
const ARCHIVE_SHOWS = ["all", "project", "todo", "daily", "habit", "idea"];
let AR = { show: "all", words: "", entries: null, next: null, trash: 0 };   // entries null = not loaded yet, trash = entries in the trash bin

// more = true: the next page is added below; otherwise the list starts again (new filter or search).
async function loadArchive(more = false) {
  const { show, words, next } = AR;
  const query = new URLSearchParams({ show });
  if (words) query.set("q", words);
  if (more && AR.next) query.set("before", AR.next);
  try {
    const page = await api("/api/archive?" + query);
    if (AR.show !== show || AR.words !== words) return;   // a newer filter or search was asked meanwhile
    if (more && AR.next !== next) return;   // "Load more" tapped twice: this page is there already
    AR.entries = more ? [...AR.entries, ...page.entries] : page.entries;
    AR.next = page.next;
    AR.trash = page.trash || 0;
    drawChronicle();
  } catch (e) { toast(e.message, "error"); }
}

function drawChronicle() {
  // draw() runs after every action: keep what is being typed in the search field and its focus.
  const field = $("#archive-q");
  const typed = field ? field.value : AR.words;
  const focused = field && document.activeElement === field;
  // Chronicle on the left, the archive on the right (on a phone: one below the other).
  $("#page-chronicle").innerHTML = `
    <div class="card" data-tour="chronicle">
      <h2>${t("chronicle.title")}</h2>
      <ul class="chronicle">${S.events.map((e) => `<li><time>${fmtDate(e.time)} ${fmtTime(e.time)}</time>${
        e.params.tier === undefined ? "" : seal(e.params.badge, e.params.tier, 2, "seal-mini")}${encounterOfEvent(e)}${calendarOfEvent(e)}${esc(tm(e))}</li>`).join("")}</ul>
    </div>
    <div class="card" data-tour="archive">
      <h2>${t("archive.title")}</h2>
      <form id="archive-search" class="archive-search" role="search">
        <input id="archive-q" name="q" type="search" maxlength="100" autocomplete="off" placeholder="${t("search.placeholder")}" aria-label="${t("archive.search")}">
        <button type="submit" class="btn small" title="${t("archive.search")}" aria-label="${t("archive.search")}">${icon("search")}</button>
      </form>
      <div class="review-pick">${ARCHIVE_SHOWS.map((s) =>
        `<button type="button" class="${s === AR.show ? "active" : ""}" data-action="archive-show" data-id="${s}">${t("archive.show_" + s)}</button>`).join("")}</div>
      ${archiveList()}
      ${AR.entries ? `<button type="button" class="btn small grey trash-btn" data-action="trash-open">${icon("trash")} ${t("trash.open")}${AR.trash ? ` · ${AR.trash}` : ""}</button>` : ""}
    </div>`;
  const input = $("#archive-q");
  input.value = typed;   // set here, not in the HTML: then no typed text can ever become HTML
  if (focused) input.focus();
}

// The entries, "nothing found" or "load more" below the last one.
function archiveList() {
  if (!AR.entries) return "";
  if (!AR.entries.length) return `<p class="muted">${t(AR.words ? "search.nothing" : "archive.empty")}</p>`;
  return AR.entries.map((q) => archiveRow(q)).join("")
    + (AR.next ? `<button type="button" class="btn small grey archive-more" data-action="archive-more">${t("archive.more")}</button>` : "");
}

// A new filter or search: the list starts again at the newest entry.
function archiveFilter(show, words) {
  AR = { show, words, entries: AR.entries, next: null, trash: AR.trash };
  drawChronicle();
  loadArchive();
}

// A project's flag or an idea's bulb before the title
const entrySign = (q) => q.kind === "project" ? icon("finish") + " " : q.kind === "idea" ? icon("bulb") + " " : "";

// One entry: title and day, a small line below with everything worth knowing. A button: it opens
// the entry's popup (note, a project's tasks, "make a copy", "erase for good").
// label = false: a project's task in its popup, a plain row without kind (they are all to-dos).
function archiveRow(q, label = true) {
  const inner = `<span class="title">${entrySign(q)}${esc(q.title)}<br><small class="muted">${archiveDetails(q, true, label)}</small></span>
      <span>${q.counts ? `<small>${countsLabel(q)}</small>` : fmtDate(q.done_day || q.removed_day)}</span>`;
  return label
    ? `<button type="button" class="shop-row archive-row" data-action="archive-open" data-id="${q.id}">${inner}</button>`
    : `<div class="shop-row">${inner}</div>`;
}

// The small line. A finished project: what finishing it brought. A to-do or unfinished project: weight, created, deadline and
// how many days before (or after) it, as the server counted them. A daily or habit:
// its rhythm or good/bad, weight, created, best streak and how often it was done or tapped.
// count = false: no "tasks: n" (in the project's popup its tasks are listed right below).
function archiveDetails(q, count = true, label = true) {
  if (q.kind === "idea") {
    return [q.project ? t("archive.idea_of", { project: esc(q.project) }) : t("kind.idea"), icon("star").repeat(q.weight),
      t("archive.created", { date: fmtDate(q.created_day) })].join(" · ");
  }
  if (q.kind === "daily" || q.kind === "habit") {
    return [
      q.kind === "daily" ? `${t("kind.daily")}: ${rhythmText(q.rhythm_parts)}` : t(q.bad ? "archive.bad_habit" : "kind.habit"),
      icon("star").repeat(q.weight),
      t("archive.created", { date: fmtDate(q.created_day) }),
      q.best_streak ? `${icon("trophy")} ${q.best_streak}${q.weeks ? " " + t("stats.weeks_unit") : ""}` : "",
      t(q.kind === "daily" ? "archive.done_days" : "archive.taps", { n: q.count }),
    ].filter(Boolean).join(" · ");
  }
  const parts = q.kind === "project" && q.done_day ? [
    q.xp === null ? "" : t("archive.bonus", { xp: q.xp, gold: q.gold }),   // null: no chronicle entry
    q.crit ? `${icon("crit")} ×${q.crit}` : "",
    q.late ? t("archive.late", { percent: q.late }) : "",
    t("archive.active_days", { n: q.active_days }),
    count ? t("archive.task_count", { n: q.tasks }) : "",
    count && q.ideas ? t("archive.idea_count", { n: q.ideas }) : "",
  ] : [
    label ? q.kind === "project" ? t("kind.project") : q.project ? t("archive.task_of", { project: esc(q.project) }) : t("kind.todo") : "",
    icon("star").repeat(q.weight),
    t("archive.created", { date: fmtDate(q.created_day) }),
    q.due ? t("archive.due", { date: fmtDate(q.due) }) : "",
    q.kind === "project" && count ? t("archive.task_count", { n: q.tasks }) : "",
    count && q.ideas ? t("archive.idea_count", { n: q.ideas }) : "",
    !q.done_day ? t("archive.not_done") : !q.due ? "" : q.early > 0 ? t("archive.early", { n: q.early })
      : q.early < 0 ? t("archive.overdue", { n: -q.early }) : t("archive.on_time"),
  ];
  return parts.filter(Boolean).join(" · ");
}

// One entry in a popup, read only: its note, a project also its tasks as plain rows (nothing to tick).
// Below: "make a copy" (not for projects, see game.opened), into the trash bin, or for an entry of the trash
// bin (trash.js) into the archive and "erase for good".
// archived = the entry, its full values from the server (for a copy) and where it is from.
let archived = null;
function openArchived(id, from = "archive") {
  const entry = (from === "trash" ? TR : AR).entries.find((q) => String(q.id) === id);   // "12", an idea "i12"
  if (entry) return openEntry(entry, from);
}
async function openEntry(entry, from) {
  const project = entry.kind === "project";
  let full;
  try { full = (await api(`/api/archive/${entry.id}`)).quest; } catch (e) { toast(e.message, "error"); return; }
  archived = { entry, full, from };
  const when = entry.counts ? countsLabel(entry) : !entry.done_day ? t("archive.removed", { date: fmtDate(entry.removed_day) })
    : project ? t("archive.done", { date: fmtDate(entry.done_day) }) : "";
  $("#archive-title").innerHTML = entrySign(entry) + esc(entry.title);
  $("#archive-body").innerHTML = `
    <p class="muted">${when ? when + " · " : ""}${archiveDetails(entry, !project)}</p>
    ${full.note ? `<div class="note-text">${markdown(full.note, full.links)}</div>` : ""}
    ${full.task_list?.length ? `<h3>${t("archive.tasks")}</h3>${full.task_list.map((q) => entry.done_day ? archiveRow(q, false) : taskRow(q)).join("")}` : ""}
    ${full.idea_list?.length ? `<h3>${t("idea.title")}</h3>${full.idea_list.map((i) =>
      `<div class="shop-row"><span class="title">${icon("bulb")} ${esc(i.title)}</span><span>${icon("star").repeat(i.weight)}</span></div>${
        i.note ? `<details class="look"><summary>${esc(t("quest.note"))}</summary><div class="note-text">${markdown(i.note, full.links)}</div></details>` : ""}`).join("")}` : ""}`;   // markdown() escapes every piece
  $("#archive-copy").hidden = project;
  $("#archive-text").hidden = !full.task_list?.length;
  $("#archive-trash").hidden = from === "trash";
  $("#archive-back").hidden = from !== "trash";
  $("#archive-purge").hidden = from !== "trash" || entry.counts;   // tonight's battle still needs its name
  drawArchiveSeries(entry, full);
  if (!$("#archive-dialog").open) $("#archive-dialog").showModal();
  $("#archive-scroll").scrollTop = 0;
}

// A task of a project that was not finished: was it done?
const taskRow = (q) => `<div class="shop-row"><span class="title">${icon(q.done_day ? "checkbox_done" : "checkbox")} ${esc(q.title)}</span><span>${icon("star").repeat(q.weight)}</span></div>`;

// From the archive into the trash bin or back. No question: it can be moved back.
async function moveArchived(to) {
  try { await api(`/api/${archived.from}/${archived.entry.id}/${to}`, {}); } catch (e) { toast(e.message, "error"); return; }
  toast(t(to === "trash" ? "trash.moved" : "archive.moved"));
  archivedGone();
}

// The open entry left its list: both lists again from the top.
function archivedGone() {
  $("#archive-dialog").close();
  if (archived.from === "trash") loadTrash();
  archiveFilter(AR.show, AR.words);
}

// A copy goes through the edit form like "duplicate" in the quest list: every rule of a new quest holds.
function copyArchived() {
  $("#archive-dialog").close();
  $("#trash-dialog").close();
  if (archived.entry.kind === "idea") openIdeaForm(null, null, archived.full);
  else startCopy(archived.full);
}

// Title, note and checklist are gone for good; the days it was done keep counting (game.erase).
async function purgeArchived() {
  if (!(await ask(t("archive.purge_ask", { title: archived.entry.title }), { level: "danger" }))) return;
  try {
    await api(`/api/trash/${archived.entry.id}/purge`, {});
  } catch (e) { toast(e.message, "error"); return; }
  await forgetErased();
  toast(t("archive.purged"));
  archivedGone();
}

// ------------------------------------------------------------------ Changing a reward: name, price, note
let rewardId = null;   // the reward in the window
function openReward(r) {
  const f = $("#reward-edit");
  rewardId = r.id;
  f.note.maxLength = S.limits.note_max;
  f.title.value = r.title;
  f.price.value = r.price;
  f.note.value = r.note || "";
  markSaved(f);
  $("#reward-dialog").showModal();
}
async function saveRewardEdit() {
  const f = $("#reward-edit");
  if (!f.reportValidity()) return false;
  const ok = await saveDraft(f, () => run(`/api/rewards/${rewardId}`, { title: f.title.value, price: Number(f.price.value), note: f.note.value }));
  if (ok) $("#reward-dialog").close();
  return ok;
}
$("#reward-edit").addEventListener("submit", (e) => { e.preventDefault(); saveRewardEdit(); });
async function deleteReward() {
  if (!(await ask(t("shop.reward_delete_ask", { title: byId(S.rewards, rewardId).title }), { level: "danger" }))) return;
  markSaved($("#reward-edit"));   // what was typed goes with it
  if (await run(`/api/rewards/${rewardId}/delete`)) $("#reward-dialog").close();
}

// A draft's save (see DRAFTS in core.js) returns true when the server took it: "save all" goes on only then.
function saveReward() {
  const f = $("#reward-form");
  if (!f.reportValidity()) return false;   // as above: "save all" doesn't go through the browser's check
  return saveDraft(f, () => run("/api/rewards", { title: f.title.value, price: Number(f.price.value) }));
}
