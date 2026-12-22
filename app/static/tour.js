// Kwesto – the interface: the tour for new players. The first visit of a page points at its most
// important parts, one at a time: the rest of the page dims, a gold frame marks the part, a bubble
// explains it ("coach marks"). The pages whose tour was seen are saved in the account (pref "tour",
// TOUR in prefs.py on the server); "skip" ends all of them. Help can start them again.

// Per page, in order. at: what to point at (CSS selector); a step whose part is not on the page
// (e.g. no projects yet) is left out. before: runs first (opens the settings group it shows).
// practice: the step offers the practice fight (battle.js). Texts: tour.<key> and tour.<key>_title.
const TOURS = {
  quests: [
    // The first boss of a new game stays a day longer (the trial day), so the number comes from the boss.
    { at: "#page-quests .boss-card", key: "quests_boss",
      params: () => ({ days: S.boss ? Math.round((new Date(S.boss.end_day) - new Date(S.boss.start_day)) / 864e5) + 1 : S.limits.boss_days }) },
    { at: '#page-quests [data-action="new"]', key: "quests_new" },
    { at: '#page-quests [data-tour="lists"]', key: "quests_lists" },
    { at: "#header", key: "quests_header" },
    { at: "#tabs", key: "quests_tabs" },
    { key: () => (S.trial_today ? "quests_trial" : "quests_battle"), practice: true },
  ],
  hero: [
    { at: "#page-hero .hero-card", key: "hero_hero" },
    { at: '#page-hero [data-tour="pet"]', key: () => (S.pet ? "hero_pet" : "hero_egg") },
    { at: '#page-hero [data-tour="bag"]', key: "hero_bag" },
  ],
  shop: [
    { at: '#page-shop [data-tour="rewards"]', key: "shop_rewards" },
    { at: '#page-shop [data-tour="merchant"]', key: "shop_merchant" },
  ],
  chronicle: [
    { at: '#page-chronicle [data-tour="chronicle"]', key: "chronicle_chronicle" },
    { at: '#page-chronicle [data-tour="archive"]', key: "chronicle_archive" },
  ],
  stats: [
    { at: '#page-stats [data-tour="activity"]', key: "stats_activity" },
    { at: '#page-stats [data-tour="numbers"]', key: "stats_numbers" },
  ],
  settings: [
    { at: "#page-settings .settings-menu", key: "settings_menu", before: () => settingsHome() },
    { at: '#page-settings [data-group="game"] .set-card', key: "settings_game", before: () => openSettingsGroup("game") },
  ],
};
let tour = null;   // the running tour: { page, steps, i }

// A part can stand on the page twice, once for wide and once for narrow windows: the one you see counts.
const tourTarget = (at) => at && [...document.querySelectorAll(at)].find(onPage);
const onPage = (el) => el && el.getClientRects().length > 0;   // on the page and not hidden

// Called by openTab() (core.js) for every page that opens. The statistics page draws only after its
// data came: its tour waits for that (drawStats calls this again). A jump link (app.js) opens its page
// without a tour and ends a running one: what it opens (battle, form) must not end up below a tour.
function maybeTour(page) {
  const seen = prefs.tour;
  if (tour || !TOURS[page] || !Array.isArray(seen) || seen.includes("skip") || seen.includes(page)) return;
  if (!$("#battle").hidden || $("#page-" + page).hidden) return;
  // A popup first (e.g. the news): the tour comes when it closes.
  const open = document.querySelector("dialog[open]");
  if (open) return open.addEventListener("close", () => maybeTour(page), { once: true });
  const steps = TOURS[page].filter((s) => !s.at || s.before || tourTarget(s.at));
  if (!steps.length) return;
  tour = { page, steps, i: 0 };
  // A real <dialog>, opened as a modal: the browser keeps keyboard focus and screen readers inside it,
  // Escape closes it, and Android's back finds it like every other popup (kwestoBack in app.js; the app
  // watches for open dialogs). Closed that way, this page's tour counts as seen.
  document.body.insertAdjacentHTML("beforeend", `<dialog id="tour" aria-labelledby="tour-title">
    <div class="tour-spot"></div><div class="tour-bubble"></div></dialog>`);
  $("#tour").addEventListener("close", () => { if (tour) tourEnd(); });
  $("#tour").showModal();
  tourStep();
}

function tourStep() {
  const { steps, i } = tour;
  const step = steps[i];
  step.before?.();
  const key = typeof step.key === "function" ? step.key() : step.key;
  const last = i === steps.length - 1;
  $("#tour .tour-bubble").innerHTML = `
    <span class="tour-count">${t("tour.count", { n: i + 1, of: steps.length })}</span>
    <strong id="tour-title">${esc(t(`tour.${key}_title`))}</strong>
    <p>${t("tour." + key, step.params?.() ?? {})}</p>
    <div class="tour-buttons">
      <button class="link" data-tour-do="skip">${t("tour.skip")}</button>
      <span>
        ${i ? `<button class="btn small grey" data-tour-do="back">${t("tour.back")}</button>` : ""}
        ${step.practice ? `<button class="btn small" data-tour-do="practice">${t("tour.practice")}</button>` : ""}
        <button class="btn small gold" data-tour-do="next">${t(last ? "tour.done" : "tour.next")}</button>
      </span>
    </div>`;
  const target = tourTarget(step.at);
  // instant: a smooth scroll would still run while the frame is placed
  if (onPage(target)) target.scrollIntoView({ block: "center", behavior: "instant" });
  tourPlace();
  $("#tour [data-tour-do=next]").focus();
}

// Frame and bubble follow the part (scrolling, turning the phone). Without a part: the whole page dims,
// the bubble sits in the middle.
function tourPlace() {
  if (!tour) return;
  const step = tour.steps[tour.i];
  const target = tourTarget(step.at);
  const spot = $("#tour .tour-spot"), bubble = $("#tour .tour-bubble");
  const W = innerWidth, H = innerHeight, gap = 14, w = Math.min(360, W - 24);
  bubble.style.width = w + "px";
  const h = bubble.offsetHeight;
  $("#tour").classList.toggle("plain", !onPage(target));
  if (!onPage(target)) {
    Object.assign(bubble.style, { left: (W - w) / 2 + "px", top: Math.max(12, (H - h) / 2) + "px" });
    bubble.dataset.arrow = "";
    return;
  }
  const r = target.getBoundingClientRect();
  Object.assign(spot.style, { left: r.left - 4 + "px", top: r.top - 4 + "px", width: r.width + 8 + "px", height: r.height + 8 + "px" });
  let left = Math.min(Math.max(12, r.left), W - w - 12), top, arrow;
  if (H - r.bottom > h + gap + 8) { top = r.bottom + gap; arrow = "up"; }
  else if (r.top > h + gap + 8) { top = r.top - h - gap; arrow = "down"; }
  else if (W - r.right > w + gap + 12) { left = r.right + gap; top = Math.min(Math.max(12, r.top + 12), H - h - 12); arrow = "left"; }
  else { top = H - h - 12; arrow = ""; }   // a part as big as the screen: the bubble over its bottom
  Object.assign(bubble.style, { left: left + "px", top: top + "px" });
  bubble.dataset.arrow = arrow;
  // The arrow points at the part's middle, as far as the bubble reaches
  bubble.style.setProperty("--arrow", Math.min(Math.max(16, r.left + Math.min(r.width, 80) / 2 - left), w - 28) + "px");
}

// seen: this page's tour was seen; skip: no more tours at all.
function tourEnd(skip = false) {
  const page = tour.page;
  tour = null;
  $("#tour").remove();
  savePref("tour", skip ? ["skip"] : [...prefs.tour.filter((p) => p !== page), page]);
}

// Logged out in the middle of a tour: it goes without being saved as seen (nobody is there to save for).
function tourDrop() {
  tour = null;
  $("#tour")?.remove();
}

document.addEventListener("click", (e) => {
  const el = e.target.closest("[data-tour-do]");
  if (!el || !tour) return;
  const what = el.dataset.tourDo;
  if (what === "skip") return tourEnd(true);
  if (what === "practice") { tourEnd(); return Battle.practice(); }
  if (what === "back") tour.i--;
  else if (tour.i === tour.steps.length - 1) return tourEnd();
  else tour.i++;
  tourStep();
});
addEventListener("resize", tourPlace);
addEventListener("scroll", tourPlace, { passive: true, capture: true });   // capture: also inner scroll boxes
