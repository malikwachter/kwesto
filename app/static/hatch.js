// Kwesto – the interface: the first pet hatches. The first boss you beat drops an egg; back on the page, after
// the border's play (stage.js), it lies in a popup. Three taps: it wobbles, it cracks, the pet hops out. Only
// then the pet stands on the quest page. The server knows whether the egg was opened ("met"), so this comes
// once, on whichever device you look first. Until then S.egg holds the pet and S.pet is empty (load in core.js).

const EGG_PICTURES = ["egg", "egg_crack", "egg_open"];   // after 0, 1 and 2 taps
let eggTaps = 0;

// Opens as soon as nothing else is going on: called after every load and at the end of the stage's play.
function openEgg() {
  if (S && !S.egg && $("#hatch").open) $("#hatch").close();   // opened on another device meanwhile
  if (!S?.egg || stagePlay || document.hidden || !$("#battle").hidden || $("dialog[open]")) return;
  eggTaps = 0;
  $("#hatch-name").value = "";
  drawEgg();
  $("#hatch").showModal();
  $("#hatch-egg").focus();
}

function drawEgg() {
  const { species } = S.egg, out = eggTaps >= EGG_PICTURES.length;
  $("#hatch-name").hidden = $("#hatch-ok").hidden = !out;
  $("#hatch-title").textContent = out ? t("hatch.hello", { species }) : t("hatch.title");
  $("#hatch-text").textContent = t(out ? "hatch.done" : "hatch.tap");
  $("#hatch-egg").setAttribute("aria-label", out ? t("pet." + species) : t("hatch.tap"));
  $("#hatch-egg").innerHTML = out
    ? sprite("shell_low", 5, "shell-low") + sprite("shell_top", 5, "shell-top") + sprite(petPicture(S.egg, "_joy"), 5, "hatchling")
      + [0, 1, 2].map((i) => `<i class="love" style="--n:${i}">${sprite("heart", 3)}</i>`).join("")
    : sprite(EGG_PICTURES[eggTaps], 5, eggTaps ? "wobble" : "waits");
}

function tapEgg() {
  if (!S?.egg) return;
  if (eggTaps >= EGG_PICTURES.length) {   // out already: it hops, like everywhere
    if (!isCalm()) restart($("#hatch-egg .hatchling"), "hop");
    return;
  }
  eggTaps++;
  drawEgg();
}

// "Let's go!", Esc or Android's back: they have met. A pet without a name goes by its species.
$("#hatch").addEventListener("close", () => {
  if (S?.egg) run("/api/pet/meet", { name: eggTaps >= EGG_PICTURES.length ? $("#hatch-name").value : "" });
});
