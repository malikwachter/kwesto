"""The names in the page that the Android app relies on. Run with:  python3 -m unittest discover tests

The app (repo kwesto-android) shows this page in a WebView: it calls functions of the page, watches elements and
listens for messages. Its own device tests run against a small stand-in page that copies these names by hand
(app/src/androidTest/kotlin/de/kwesto/PracticeServer.kt there), so they stay green when the real page changes.
These tests notice instead. One is red? Then the app breaks, also the versions already on people's phones: keep the
old name, or add the new one next to it and change the app and its stand-in page too.
"""
import re
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parent.parent / "app"
STATIC = APP / "static"


def read(name):
    return (STATIC / name).read_text(encoding="utf-8")


class TestAppContract(unittest.TestCase):
    def setUp(self):
        self.scripts = "\n".join(f.read_text(encoding="utf-8") for f in sorted(STATIC.glob("*.js")) if f.name != "sw.js")
        self.html = read("index.html")

    def has(self, text, pattern, what=""):
        """Like assertRegex, but without printing whole files when it fails."""
        self.assertTrue(re.search(pattern, text), f"{what} not found: {pattern}")

    def holds(self, text, part):
        self.assertTrue(part in text, f"not found: {part}")

    def test_functions_the_app_calls(self):
        for name in ("kwestoBack",               # Android's back: closes the topmost thing, true if it did something
                     "kwestoPet",                # species, age and mood of the pet, for pull to refresh
                     "kwestoCanGoBack",          # is there a step back in the settings or the help?
                     "kwestoAppCapabilities",    # the app's answer for ⚙ → App
                     "kwestoQueueDone",          # an offline tick was sent or refused
                     "kwestoQueueWaiting"):      # the offline ticks still waiting, after each page load
            self.has(self.scripts, rf"globalThis\.{name} = \(", name)

    def test_jumps(self):
        """/#go=…: shortcuts, sharing, the tile, notifications and widgets open a part of the page."""
        self.holds(self.scripts, "globalThis.kwestoJumps = JUMPS;")
        jumps = re.search(r"const JUMPS = \[(.*?)\]", self.scripts)[1]
        for name in ("new", "today", "battle", "close", "hero", "shop", "encounter", "idea"):
            self.holds(jumps, f'"{name}"')
        self.holds(self.scripts, 'location.hash.startsWith("#go=")')
        self.has(self.scripts, r'addEventListener\("hashchange", \(\) => jump\(')   # the app sets it in the open page

    def test_what_the_app_puts_into_the_page(self):
        self.holds(self.scripts, "globalThis.kwestoApp ")
        for name in ("version", "news", "changes", "vibrate", "reminders", "share_badge", "offline_queue"):
            self.has(self.scripts, rf"\bAPP\??\.{name}\b", name)
        self.holds(self.scripts, 'remind_promote: "promote"')   # read by its name from this list (settings.js)
        self.holds(self.scripts, "globalThis.KwestoApp?.postMessage(JSON.stringify(")   # capital K: the way to the app
        self.holds(self.scripts, 'navigator.userAgent.includes("KwestoAndroid/")')

    def test_messages_to_the_app(self):
        for kind, fields in {"app-news-seen": (), "app-about": (), "app-accounts": (), "app-notifications": (), "capabilities": (),
                             "keep-awake": ("on",), "app-permission": ("which",), "app-widget": ("key",), "app-backup": ("do",),
                             "app-lock": ("on", "after"), "app-icon": ("on",), "queue-check": ("id", "day"),
                             "share-badge": ("key", "step", "tier", "day")}.items():
            sent = " ".join(re.findall(rf'tellApp\(\{{ type: "{kind}"(.*?)\}}\)', self.scripts))
            self.holds(self.scripts, f'tellApp({{ type: "{kind}"')
            for field in fields:
                self.has(sent, rf"[ ,]{field}\b", f"{kind}: {field}")

    def test_widget_keys(self):
        for key in ("right_now", "hero", "boss", "habits", "habit", "pet"):   # the app names its widgets like this
            self.has(self.scripts, rf'const APP_WIDGETS = \[[^\]]*"{key}"', key)

    def test_what_the_app_watches(self):
        self.holds(read("settings-page.js"), 'document.dispatchEvent(new Event("kwestoback"))')   # a step in the settings
        self.holds(read("help.js"), 'document.dispatchEvent(new Event("kwestoback"))')            # … or in the help
        # Logged out and "a battle is open" show as the attribute "hidden", an open popup as dialog[open] or :popover-open
        self.has(self.html, r'<div id="login"[^>]* hidden>')
        self.has(self.html, r'<div id="battle"[^>]* hidden>')
        self.has(self.html, r'<div id="more-menu" popover>')
        self.holds(self.html, "<dialog ")
        self.holds(self.html, '<meta name="theme-color" content="')   # the color of Android's bars
        self.holds(read("theme.js"), "root.dataset.theme = theme;")    # the scheme, for the app's own windows

    def test_network_and_storage(self):
        self.holds(read("sw.js"), 'headers.set("X-Kwesto-Stored"')    # a stored answer is no sign of the server
        # Whose answer it is: page and service worker have the same rule, the server sets the header it goes by
        rule = [line for line in read("core.js").splitlines() if "X-Kwesto\")" in line or line.startswith(("  || !(response.status", "const noServer"))]
        self.assertEqual(len(rule), 3)
        self.holds(read("sw.js"), "\n".join(rule))
        self.holds(read("sw.js"), 'const API_CACHE = "kw-api";')      # emptied by the app after a login there
        server = (APP / "server.py").read_text(encoding="utf-8")
        for name in ("kw_session=", '"/api/logged-in"', '"/api/logout"'):
            self.holds(server, name)
        # The app saves an export by catching the click on a link with a blob address
        self.has(read("settings.js"), r"link\.href = URL\.createObjectURL\([\s\S]{0,120}link\.download = [\s\S]{0,40}link\.click\(\)")

    def test_the_form_above_the_keyboard(self):
        """Only the stand-in page copies this: the form's buttons stay at the bottom, a focused field stops above them."""
        self.has(read("style.css"), r"#quest-form \{ scroll-padding-bottom: ")
        self.has(read("style.css"), r"\.form-ok \{ position: sticky; bottom: ")
        self.holds(read("core.js"), 'field.scrollIntoView({ block: "nearest" })')


if __name__ == "__main__":
    unittest.main()
