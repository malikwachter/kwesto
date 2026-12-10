// Loaded in <head>, before the page is drawn: sets colors and text size from this browser's copy
// of the settings (localStorage "kw-prefs"), so the page never flashes in the dark default first.
// It has to be its own file: the Content-Security-Policy forbids scripts written inside the HTML.
// app.js calls applyLook() again once the account has sent its settings.
const FONT_SIZES = ["small", "normal", "large"];
const THEMES = ["dark", "light", "contrast", "forest", "lava", "ocean", "auto"];
const deviceLight = matchMedia("(prefers-color-scheme: light)");   // the device's own light/dark setting

// The CSS does the work: html[data-font] sets the text size, html.calm switches animations off,
// html.rail folds the desktop sidebar into icons, html[data-theme] picks the color scheme.
function applyLook(p) {
  const root = document.documentElement;
  root.dataset.font = FONT_SIZES.includes(p.font) ? p.font : "normal";
  root.classList.toggle("calm", p.calm === true);
  root.classList.toggle("rail", p.rail === true);
  let theme = THEMES.includes(p.theme) ? p.theme : "dark";
  if (theme === "auto") theme = deviceLight.matches ? "light" : "dark";
  root.dataset.theme = theme;
  // The phone's status bar takes the page's background color.
  document.querySelector('meta[name="theme-color"]').content = getComputedStyle(root).getPropertyValue("--night").trim();
}

try { applyLook(JSON.parse(localStorage.getItem("kw-prefs")) || {}); } catch { /* blocked or broken: CSS defaults */ }
