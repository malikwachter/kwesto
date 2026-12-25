// Loaded in <head>, before the page is drawn: sets colors and text size from this browser's copy
// of the settings (localStorage "kw-prefs"), so the page never flashes in the dark default first.
// It has to be its own file: the Content-Security-Policy forbids scripts written inside the HTML.
// core.js calls applyLook() again once the account has sent its settings.
const FONT_SIZES = ["small", "normal", "large"];
const THEMES = ["glut", "dark", "light", "contrast", "forest", "ocean", "rubin", "verlies", "arcade", "handheld", "siegel", "kohle", "auto"];   // glut = default, lava is gone
const deviceLight = matchMedia("(prefers-color-scheme: light)");   // the device's own light/dark setting

// The four tones of a scheme that allows no others (--px-tones in themes.css), else "". Every picture asks for them, and
// asking makes the browser work out the whole page's styles: so only once, until the scheme or the own CSS changes.
let toneText = null;
const pxTones = () => toneText ??= getComputedStyle(document.documentElement).getPropertyValue("--px-tones").trim();

// The CSS does the work: html[data-font] sets the text size, html.calm switches animations off,
// html.rail folds the desktop sidebar into icons, html[data-theme] picks the color scheme.
function applyLook(p) {
  const root = document.documentElement;
  toneText = null;
  root.dataset.font = FONT_SIZES.includes(p.font) ? p.font : "normal";
  root.classList.toggle("calm", p.calm === true);
  root.classList.toggle("rail", p.rail === true);
  let theme = THEMES.includes(p.theme) ? p.theme : "glut";
  if (theme === "auto") theme = deviceLight.matches ? "light" : "glut";   // dark side: the default, Glut
  root.dataset.theme = theme;
  // The Handheld case is for the desktop page only: inside the Android app the screen is all there is.
  // The app names itself in the User-Agent; kwestoApp is missing on old WebViews, so it alone isn't enough.
  root.classList.toggle("in-app", !!globalThis.kwestoApp || navigator.userAgent.includes("KwestoAndroid/"));
  // The phone's status bar takes the page's background color.
  document.querySelector('meta[name="theme-color"]').content = getComputedStyle(root).getPropertyValue("--night").trim();
}

// The player's own CSS (⚙ Display). A <style> after style.css and themes.css, so its rules win over ours.
// textContent takes the text as plain text: even "</style><script>" stays harmless CSS.
// Emergency exit: CSS like body{display:none} hides the settings too, so opening the app
// with #nocss at the end of the address skips it.
const CSS_STORAGE = "kw-css";   // this browser's copy, key in localStorage
const ownStyle = document.createElement("style");
document.head.append(ownStyle);
let ownCss = { text: "", on: true };

function applyOwnCss(text = ownCss.text, on = ownCss.on) {
  ownCss = { text, on };
  toneText = null;
  ownStyle.textContent = on && location.hash !== "#nocss" ? text : "";
}
addEventListener("hashchange", () => applyOwnCss());   // typing #nocss into the address bar works without reloading

try {
  const p = JSON.parse(localStorage.getItem("kw-prefs")) || {};
  applyLook(p);
  applyOwnCss(localStorage.getItem(CSS_STORAGE) || "", p.css !== false);
} catch { /* blocked or broken: CSS defaults */ }
