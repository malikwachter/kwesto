// Kwesto – the interface: what only the admin sees of the server itself. ⚙ "Server" with the nightly copy of the database
// (S.server, from snapshots.report) and the outage days (GET /api/outages), and the banner on every page while a copy
// fails or the database is damaged.

// ------------------------------------------------------------------ The nightly copy
// The thin line under the header, like a waiting traveller's. It goes by itself once a copy works again.
function drawServerBanner() {
  const s = S.server, box = $("#server-banner");
  box.hidden = !s || !(s.damaged || s.failed);
  if (box.hidden) return;
  const text = s.damaged ? t("server.damaged") : s.copy ? t("server.no_copy", { day: s.copy }) : t("server.no_copy_yet");
  box.innerHTML = `<button class="enc-banner" data-action="server-banner"><span class="bang">${icon("bang", 3)}</span>
    <span class="pic">${sprite("disk", 2)}</span><span>${esc(text)}</span><span class="go">${t("server.look")} ›</span></button>`;
}

function drawServer() {
  const { copy, failed, damaged } = S.server, bad = damaged || failed;
  const when = !copy ? t("settings.copy_none") : t(!bad && copy === S.now.slice(0, 10) ? "settings.copy_today" : "settings.copy_last", { day: copy });
  const guide = sourceUrl ? ` <a href="${esc(sourceUrl)}#updating-and-backup" target="_blank" rel="noopener">${t("settings.copy_guide")}</a>` : "";
  const why = damaged ? t("settings.copy_damaged") + guide : failed ? t("settings.copy_failed_" + failed) : "";
  return `<div class="set-line" data-line="server_copy"><div class="copy-bay" data-action="copy-scene" aria-hidden="true">${copyFrames().at(-1)[1]}</div>
    <div class="set-row"><span class="set-name">${t("settings.copy")}</span><span class="set-state">${esc(when)}</span></div>
    ${why ? `<p class="set-note bad">${why}</p>` : ""}</div>${drawOutages()}`;
}

// The scene above it, once when the topic opens: tonight's disk drops into its box, slides off the full one, or breaks.
const COPY_LAMP = { off: "#3a3f52", ok: "#2fbf71", bad: "#e5484d" };
let copyTimer = 0;
function copyFrames() {
  const at = (left, bottom, name, colors = null) => `<span style="left:${left}px;bottom:${bottom}px">${sprite(name, 3, "", colors)}</span>`;
  const disk = (left, bottom) => at(left, bottom, "disk");
  const box = (lamp, disks) => at(86, 36, "disk_box_back") + disks + at(86, 10, "disk_box", { L: COPY_LAMP[lamp] });   // the disks between its edges
  const room = (frames) => frames.map(([ms, html]) => [ms, `<i></i><div>${html}</div>`]);
  if (S.server.damaged) {
    const halves = (gap) => at(98 - gap, 10, "disk_left") + at(107 + gap, 10, "disk_right");
    return room([[500, disk(98, 10)], [120, disk(101, 10)], [120, disk(95, 10)], [120, disk(101, 10)], [160, disk(98, 10)], [130, halves(3)], [0, halves(9)]]);
  }
  if (S.server.failed) {
    const full = disk(92, 18) + disk(104, 14), falls = (lamp, ms, left, bottom) => [ms, box(lamp, full + disk(left, bottom))];
    return room([falls("off", 250, 98, 66), falls("off", 110, 98, 54), falls("off", 160, 100, 48), falls("bad", 110, 122, 54), falls("bad", 110, 146, 40),
      falls("bad", 110, 156, 18), falls("bad", 0, 158, 10)]);
  }
  if (!S.server.copy) return room([[0, box("off", "")]]);   // a new server before its first night
  return room([[250, 62], [110, 50], [110, 36], [110, 20], [160, 8]].map(([ms, bottom]) => [ms, box("off", disk(98, bottom))]).concat([[0, box("ok", disk(98, 13))]]));
}

function playCopyScene(frames = copyFrames()) {
  clearTimeout(copyTimer);
  const bay = $("#page-settings .copy-bay");
  if (!bay) return;
  if (isCalm()) frames = frames.slice(-1);
  bay.innerHTML = frames[0][1];
  if (frames.length > 1) copyTimer = setTimeout(() => playCopyScene(frames.slice(1)), frames[0][0]);
}
const endCopyScene = () => playCopyScene(copyFrames().slice(-1));   // a tap: straight to the end

// Logged out (showLogin): the next account may be no admin.
function serverDrop() {
  clearTimeout(copyTimer);
  outageView = null;
  outagePicked.clear();
}

// ------------------------------------------------------------------ Outage days
let outageView = null;   // the answer of /api/outages and its day: fetched once (load in core.js), again on a new day or after a change
const outagePicked = new Set();

function drawOutages() {
  const v = outageView;
  if (!v) return "";
  return setLine("outage_protect", t("settings.outage_protect"), setSwitch("data-outage-protect", v.protect), t("settings.outage_protect_hint"))
    + setPage("outage_mark", t("settings.outage_mark"), `<p class="muted">${t("settings.outage_mark_hint")}</p>
      <div class="outage-tiles">${[...v.days].reverse().map(outageTile).join("")}</div>
      <button type="button" class="btn" data-action="outage-mark" ${outagePicked.size ? "" : "disabled"}>${outageButton()}</button>`);
}

// One day: its lamp is green (the server ran), striped (an outage day already) or gold (chosen). A day that can't
// become one for any account, because everybody played or paused, only shows its state.
function outageTile(d) {
  const on = outagePicked.has(d.day), state = on ? "picked" : d.outage ? "out" : "ran";
  return `<button type="button" class="outage-tile ${state}" data-action="outage-day" data-id="${d.day}" aria-pressed="${on}" ${d.open ? "" : "disabled"}>
    <b>${esc(weekdayName((new Date(d.day + "T12:00").getDay() + 6) % 7 + 1))}</b>${fmtDate(d.day)}<i></i><small>${t("settings.outage_" + state)}</small></button>`;
}
const outageButton = () => !outagePicked.size ? t("confirm.outage_ok") : t(outagePicked.size === 1 ? "settings.outage_add_one" : "settings.outage_add", { n: outagePicked.size });

function pickOutageDay(el) {
  const day = el.dataset.id;
  if (!outagePicked.delete(day)) outagePicked.add(day);
  el.outerHTML = outageTile(outageView.days.find((d) => d.day === day));
  const button = $('[data-action="outage-mark"]');
  button.disabled = !outagePicked.size;
  button.textContent = outageButton();
  $(`.outage-tile[data-id="${day}"]`).focus();   // the keyboard stays where it was
}

async function markOutageDays() {
  const days = [...outagePicked].sort();
  if (!await ask(t("confirm.outage_mark", { days: days.map(fmtDate).join(", ") }), { title: t("confirm.outage_title"), ok: t("confirm.outage_ok") })) return;
  outageView = null;   // load() fetches it again
  const r = await run("/api/outages/mark", { days });
  if (!r) return;
  outagePicked.clear();
  drawSettings();
  toast(t(r.accounts === 1 ? "settings.outage_done_one" : "settings.outage_done", { n: r.accounts }));
}

async function protectOutages(on) {
  outageView = null;
  if (!await run("/api/outages/protect", { on })) load();   // refused: the old state again
}
