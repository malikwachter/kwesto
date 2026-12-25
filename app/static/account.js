// Kwesto – the interface: the account's entry (☰ menu on a phone, bottom of the sidebar on the desktop),
// the popup behind it with "log out", and the picture of an account.

// ------------------------------------------------------------------ The picture (an "identicon")
// A pattern of 7 × 7 blocks worked out from the name: the same name always gives the same picture, so
// nothing has to be stored or sent anywhere. Only the left half is worked out, the right half mirrors it:
// that is what makes it look like a figure. The colors come from the color scheme.
const IDENTICON_SIZE = 7;
const IDENTICON_COLORS = ["--gold", "--green", "--red", "--blue"];

// Numbers between 0 and 1 that look random but are always the same for the same text: the text is mixed
// into one number (a "hash", FNV-1a), and that number is stirred again for each next one (mulberry32).
function seededNumbers(text) {
  let state = 2166136261;
  for (const c of text) state = Math.imul(state ^ c.codePointAt(0), 16777619) >>> 0;
  return () => {
    state = (state + 0x6D2B79F5) >>> 0;
    let n = Math.imul(state ^ state >>> 15, 1 | state);
    n = n + Math.imul(n ^ n >>> 7, 61 | n) ^ n;
    return ((n ^ n >>> 14) >>> 0) / 4294967296;
  };
}

// {color, blocks: [[x, y], …]} with only the left half and the middle column
function identiconPattern(name) {
  const next = seededNumbers("H2" + name.toLowerCase());   // changing "H2" would change everybody's picture
  const color = IDENTICON_COLORS[Math.floor(next() * IDENTICON_COLORS.length)];
  const half = Math.ceil(IDENTICON_SIZE / 2), all = IDENTICON_SIZE * half;
  let blocks;
  do {   // too empty, too full or nothing in the last row: roll again (still the same for the same name)
    blocks = [];
    for (let y = 0; y < IDENTICON_SIZE; y++) for (let x = 0; x < half; x++) if (next() < .5) blocks.push([x, y]);
  } while (blocks.length < all * .38 || blocks.length > all * .8 || !blocks.some(([, y]) => y === IDENTICON_SIZE - 1));
  return { color, blocks };
}

// `block` = pixels per block: whole numbers only, or the blocks get uneven.
function identicon(name, block) {
  const { color, blocks } = identiconPattern(name), size = IDENTICON_SIZE * block;
  const rect = (x, y) => `<rect x="${x}" y="${y}" width="1" height="1"/>`;
  return `<svg class="identicon" width="${size}" height="${size}" viewBox="0 0 ${IDENTICON_SIZE} ${IDENTICON_SIZE}" fill="var(${color})" shape-rendering="crispEdges" aria-hidden="true">${
    blocks.map(([x, y]) => `<g>${rect(x, y)}${x < IDENTICON_SIZE - 1 - x ? rect(IDENTICON_SIZE - 1 - x, y) : ""}</g>`).join("")}</svg>`;
}

// ------------------------------------------------------------------ Entry and popup
function drawAccountEntry() {
  for (const id of ["#menu-account", "#side-account"]) {
    $(id).innerHTML = `${identicon(S.account.name, 4)}<b>${esc(S.account.name)}</b>`;
    $(id).title = t("settings.account");
  }
}

const IDENTICON_BUILD = 800, IDENTICON_STEPS = 15;
function openAccount() {
  const menu = $("#more-menu");
  if (menu.matches(":popover-open")) menu.hidePopover();
  // Several accounts live in the app: from the second one on, its switcher is one tap away (appCaps, about.js)
  const more = appCaps?.accounts?.count >= 2;
  $("#account-body").innerHTML = `
    <h2>${t("settings.account")}</h2>
    <div class="account-who">${identicon(S.account.name, 9)}
      <div><b>${esc(S.account.name)}</b><br><span class="muted">${t("role." + S.account.role)}</span></div></div>
    ${more ? `<button type="button" class="btn" data-action="switch-account">${t("account.switch")}</button>` : ""}
    <button type="button" class="btn${more ? " grey" : ""}" data-action="account-settings">${t("account.settings")}</button>
    <button type="button" class="btn grey" data-action="logout">${t("logout")}</button>
    <button class="btn grey">${t("close")}</button>`;
  $("#account-dialog").showModal();
  if (isCalm()) return;
  // The picture builds itself up: its mirrored pairs of blocks appear in random order, in visible steps
  document.querySelectorAll("#account-body .identicon g").forEach((pair) => {
    const at = Math.ceil(Math.random() * (IDENTICON_STEPS - 1)) / IDENTICON_STEPS;
    pair.animate([{ opacity: 0, easing: "step-end" }, { opacity: 1, offset: at }, { opacity: 1 }], IDENTICON_BUILD);
  });
}

function openAccountSettings() {
  $("#account-dialog").close();
  openTab("settings");
  openSettingsGroup("account");
}

$("#account-dialog").addEventListener("click", (e) => { if (e.target === e.currentTarget) e.currentTarget.close(); });   // tap beside it
