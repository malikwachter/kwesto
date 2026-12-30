// Kwesto – the interface: swiping in the Android app. Sideways goes to the next page of the tab bar (quests, hero,
// shop), pulling a window down by its title closes it. Quests themselves are not swiped: a tick must not slip in.
// Only in the app: in a browser a sideways swipe already means back and forward.

const SWIPE_PAGES = ["quests", "hero", "shop"];
const SWIPE_EDGE = 28;      // px at the left and right that stay free: there Android's own "back" begins
const SWIPE_START = 12;     // px until it is clear where the finger wants to go
const SWIPE_FAR = 70;       // px sideways for the next page
const PULL_FAR = 90;        // px down for closing
const SWIPE_MS = 700;       // slower is no swipe: someone rests the finger or looks around
const ASKING = "#ask, #unsaved, #project-ideas, #hatch, #tour";   // these want an answer, they are not pulled away

// The window that a touch here would pull, null = none. Only its title: below it the finger scrolls.
function pulledWindow(target) {
  const card = target.closest("dialog[open] > .card"), box = card?.parentElement;
  if (!box || box.matches(ASKING) || target.closest("button, a, input, select, textarea")) return null;
  return card.firstElementChild.contains(target) ? { box, card } : null;
}

// May a sideways swipe that begins here change the page?
function pageSwipes(target, x) {
  if (x < SWIPE_EDGE || x > innerWidth - SWIPE_EDGE || picking || !$("#battle").hidden || $("#app").hidden) return false;
  if ($("dialog[open], :popover-open") || !target.closest("main") || target.closest("input, select, textarea, [data-grip]")) return false;
  for (let el = target; el && el !== document.body; el = el.parentElement) {   // a row that scrolls sideways by itself
    if (el.scrollWidth > el.clientWidth && /auto|scroll/.test(getComputedStyle(el).overflowX)) return false;
  }
  return true;
}

// Like a tap on the neighbour's tab: that asks about unsaved text, closes what is open and draws the page.
function swipePage(by) {
  const at = SWIPE_PAGES.indexOf($("#tabs button.active")?.dataset.page), next = at < 0 ? null : SWIPE_PAGES[at + by];
  if (next) $(`#tabs button[data-page="${next}"]`).click();
}

// Like the back button: a window may refuse it ("cancel"), and typed text asks first.
async function pullClosed(box) {
  if (!(await leaveDrafts($("#tabs button.active")?.dataset.page)) || !box.open) return;
  if (box.dispatchEvent(new Event("cancel", { cancelable: true }))) box.close();
}

function startSwipes() {
  document.documentElement.classList.add("swipes");   // style.css: the handle on the windows
  let swipe = null;   // { x, y, at, pulled, way: null | "side" | "down" }
  const end = () => {
    if (swipe?.pulled) swipe.pulled.card.style.transform = "";
    swipe = null;
  };
  document.addEventListener("touchstart", (e) => {
    end();
    if (e.touches.length !== 1 || !(e.target instanceof Element)) return;   // a second finger: zooming
    const { clientX: x, clientY: y } = e.touches[0], pulled = pulledWindow(e.target);
    if (pulled || pageSwipes(e.target, x)) swipe = { x, y, at: e.timeStamp, pulled, way: null };
  }, { passive: true });
  document.addEventListener("touchmove", (e) => {
    if (!swipe) return;
    const dx = e.touches[0].clientX - swipe.x, dy = e.touches[0].clientY - swipe.y;
    if (!swipe.way) {
      if (Math.hypot(dx, dy) < SWIPE_START) return;
      swipe.way = Math.abs(dx) > 1.5 * Math.abs(dy) ? "side" : dy > 0 ? "down" : "up";
      if (swipe.way !== (swipe.pulled ? "down" : "side")) return end();   // scrolling, or across a window
    }
    // The window comes along in steps of whole blocks, like everything that moves here
    if (swipe.pulled) swipe.pulled.card.style.transform = `translateY(${slideSnap(Math.max(0, dy))}px)`;
  }, { passive: true });
  document.addEventListener("touchend", (e) => {
    if (!swipe?.way) return end();
    const { x, y, at, pulled } = swipe, to = e.changedTouches[0];
    end();
    if (pulled) {
      if (to.clientY - y >= PULL_FAR) pullClosed(pulled.box);
    } else if (Math.abs(to.clientX - x) >= SWIPE_FAR && e.timeStamp - at < SWIPE_MS) swipePage(to.clientX < x ? 1 : -1);
  });
  document.addEventListener("touchcancel", end);   // the browser scrolls, or Android took the finger over
}
if (APP) startSwipes();
