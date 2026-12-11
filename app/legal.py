"""The server's imprint and privacy notice.

Whoever runs a Kwesto server for others may have to show who they are and what happens with the
data (in Germany: "Impressum" and "Datenschutzerklärung"). The admin writes both in ⚙, in Markdown
(shown by static/markdown.js). They belong to the server, not to a player: they live in the table
"site" and no backup file holds them.

An empty text means "switched off": its link does not show. One text for all languages, the admin
writes it in the language the law asks for. A template is in docs/privacy-template.md.
"""
import game

KINDS = ("imprint", "privacy")   # also the order of the links on the pages
LEGAL_MAX = 20000                # longest text: a privacy notice is long, but not a book


def texts(db):
    """The texts that are filled in: {"imprint": "…"}. Missing key = switched off."""
    rows = db.execute(f"SELECT key, value FROM site WHERE key IN ({', '.join('?' * len(KINDS))})", KINDS)
    return {row["key"]: row["value"] for row in rows}


def shown(db):
    """Which links the pages show, in a fixed order: ["imprint", "privacy"]."""
    filled = texts(db)
    return [kind for kind in KINDS if kind in filled]


def save(db, data):
    """Stores both texts at once. A missing or empty one is deleted (= its link disappears).
    Both are checked before anything is written: a too long privacy notice must not leave
    the imprint changed and the rest not."""
    cleaned = {kind: game.clean_note(data.get(kind), LEGAL_MAX) for kind in KINDS}
    for kind, text in cleaned.items():
        if text:
            db.execute("INSERT INTO site (key, value) VALUES (?, ?) "
                       "ON CONFLICT (key) DO UPDATE SET value = excluded.value", (kind, text))
        else:
            db.execute("DELETE FROM site WHERE key = ?", (kind,))
    db.commit()
