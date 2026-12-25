// Kwesto – a small Markdown reader for quest notes, and the toolbar that writes it.
// No package on purpose (no build step, nothing foreign to trust). It knows what a note needs:
// # headings (1–3), **bold**, *italic*, ~~struck~~, `code`, ``` code blocks, [links](https://…),
// bare https:// links, [[#12]] for a quest (note-links.js), - lists, 1. lists, - [ ] tasks, > quotes, | tables | and --- lines.
//
// Safety: every piece of the note goes through esc() (core.js) before a tag is put around it,
// so a note can never bring its own HTML. Links only open http(s) addresses: a "javascript:"
// link would run code when clicked.

const MD_LINK = /(\[\[#\d{1,18}\]\]|\[[^\]\n]+\]\(https?:\/\/[^\s)]+\)|https?:\/\/[^\s<>"']+)/;
let mdTargets = {};   // where the [[#12]] of the note being read lead (from the server)

// One line's text: `code` first, because nothing inside it counts as Markdown.
// split() with a group (…) keeps what it split at: the code pieces are every second one.
function mdInline(text) {
  return text.split(/(`[^`]+`)/).map((part, i) =>
    i % 2 ? `<code>${esc(part.slice(1, -1))}</code>` : mdLinks(part)).join("");
}

function mdLinks(text) {
  return text.split(MD_LINK).map((part, i) => {
    if (i % 2 === 0) return mdEmphasis(esc(part));
    if (part.startsWith("[[#")) return noteLink(part.slice(3, -2), mdTargets);
    const named = part.match(/^\[(.+)\]\((.+)\)$/);
    if (named) return mdAnchor(named[2], mdEmphasis(esc(named[1])));
    // A bare link: a dot or bracket at the end usually ends the sentence, not the link.
    const url = part.replace(/[.,;:!?)\]]+$/, "");
    return mdAnchor(url, esc(url)) + esc(part.slice(url.length));
  }).join("");
}

const mdAnchor = (url, label) => `<a href="${esc(url)}" target="_blank" rel="noopener noreferrer">${label}</a>`;

// Works on text that is already escaped: esc() leaves * _ ~ alone. Bold before italic,
// otherwise "**x**" would become two empty italics. _x_ only between spaces, so snake_case stays.
function mdEmphasis(html) {
  return html
    .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
    .replace(/~~(.+?)~~/g, "<del>$1</del>")
    .replace(/\*(.+?)\*/g, "<em>$1</em>")
    .replace(/(^|\s)_(.+?)_(?=\s|$)/g, "$1<em>$2</em>");
}

// The whole note, line by line. Lines of the same kind in a row (a list, a quote, a paragraph)
// are collected in `block` and written out together when something else starts.
function markdown(text, links = {}) {
  mdTargets = links;
  const out = [];
  let block = null;   // { tag, lines }: the open list, quote or paragraph
  let code = null;    // the lines of an open ``` block
  const flush = () => {
    if (!block) return;
    if (block.tag === "table") out.push(mdTable(block.lines));
    else {
      const inner = block.tag === "ul" || block.tag === "ol" ? block.lines.join("") : block.lines.join("<br>");
      out.push(`<${block.tag}>${inner}</${block.tag}>`);
    }
    block = null;
  };
  const add = (tag, html) => {
    if (block?.tag !== tag) { flush(); block = { tag, lines: [] }; }
    block.lines.push(html);
  };
  for (const line of text.split("\n")) {
    if (code) {
      if (line.startsWith("```")) { out.push(`<pre><code>${esc(code.join("\n"))}</code></pre>`); code = null; }
      else code.push(line);
      continue;
    }
    let m;
    if (line.startsWith("```")) { flush(); code = []; }
    else if ((m = line.match(/^(#{1,3})\s+(.*)/))) { flush(); out.push(`<h${m[1].length}>${mdInline(m[2])}</h${m[1].length}>`); }
    else if (/^\s*(-{3,}|\*{3,})\s*$/.test(line)) { flush(); out.push("<hr>"); }
    else if ((m = line.match(/^>\s?(.*)/))) add("blockquote", mdInline(m[1]));
    else if ((m = line.match(/^\s*[-*+]\s+\[([ xX])\]\s+(.*)/))) {
      add("ul", `<li class="task">${icon(m[1] === " " ? "checkbox" : "checkbox_done")} ${mdInline(m[2])}</li>`);
    }
    else if ((m = line.match(/^\s*[-*+]\s+(.*)/))) add("ul", `<li>${mdInline(m[1])}</li>`);
    else if ((m = line.match(/^\s*\d+[.)]\s+(.*)/))) add("ol", `<li>${mdInline(m[1])}</li>`);
    else if (/^\s*\|/.test(line)) add("table", line.trim());   // the raw rows: mdTable reads them at the end
    else if (line.trim()) add("p", mdInline(line));
    else flush();   // an empty line ends the block
  }
  if (code) out.push(`<pre><code>${esc(code.join("\n"))}</code></pre>`);   // a ``` block nobody closed
  flush();
  return out.join("");
}

// A table: rows like "| a | b |". A second row of only - | : (like "|---|---|") makes the first
// one the header. The outer box scrolls sideways, so a wide table doesn't break the popup.
function mdTable(rows) {
  const cells = (row) => row.replace(/^\||\|$/g, "").split("|").map((c) => mdInline(c.trim()));
  const head = rows.length > 1 && /^[\s|:-]+$/.test(rows[1]) && rows[1].includes("-");
  const tr = (row, tag) => `<tr>${cells(row).map((c) => `<${tag}>${c}</${tag}>`).join("")}</tr>`;
  const body = (head ? rows.slice(2) : rows).map((r) => tr(r, "td")).join("");
  return `<div class="md-table"><table>${head ? `<thead>${tr(rows[0], "th")}</thead>` : ""}<tbody>${body}</tbody></table></div>`;
}

// ------------------------------------------------------------------ Toolbar
// Around the selection: [before, after]. At the start of every selected line: a string.
const MD_WRAP = { bold: ["**", "**"], italic: ["*", "*"], strike: ["~~", "~~"], code: ["`", "`"] };
const MD_LINE = { h1: "# ", h2: "## ", h3: "### ", list: "- ", numbered: "1. ", task: "- [ ] ", quote: "> " };
// Any of these at a line's start is replaced, so "list" turns a heading into a list item.
const MD_LINE_START = /^(#{1,3} |- \[[ xX]\] |[-*+] |\d+[.)] |> )/;

function mdTool(field, kind) {
  const { selectionStart: a, selectionEnd: b, value } = field;
  const selected = value.slice(a, b);
  field.focus();   // the click on the button took the focus away
  if (MD_WRAP[kind]) {
    const [before, after] = MD_WRAP[kind];
    field.setRangeText(before + selected + after, a, b);
    field.setSelectionRange(a + before.length, b + before.length);   // the text stays selected
  } else if (kind === "link") {
    // [text](https://) with "https://" selected: type the address right away
    const label = selected || t("md.link_text");
    field.setRangeText(`[${label}](https://)`, a, b);
    field.setSelectionRange(a + label.length + 3, a + label.length + 11);
  } else if (kind === "rule" || kind === "table") {   // on a line of its own
    const block = kind === "rule" ? "---\n"
      : `| ${t("md.column", { n: 1 })} | ${t("md.column", { n: 2 })} |\n|---|---|\n|  |  |\n`;
    field.setRangeText(`${a && value[a - 1] !== "\n" ? "\n" : ""}${block}`, a, b, "end");
  } else if (MD_LINE[kind]) {
    // Whole lines: from the start of the first selected one to the end of the last
    const start = a ? value.lastIndexOf("\n", a - 1) + 1 : 0;
    const end = value.indexOf("\n", b) === -1 ? value.length : value.indexOf("\n", b);
    const lines = value.slice(start, end).split("\n");
    // All lines have it already: take it away (a second click undoes the first)
    const prefix = (n) => kind === "numbered" ? `${n + 1}. ` : MD_LINE[kind];
    const all = lines.every((l, n) => l.startsWith(prefix(n)));
    const changed = lines.map((l, n) => all ? l.slice(prefix(n).length) : prefix(n) + l.replace(MD_LINE_START, ""));
    field.setRangeText(changed.join("\n"), start, end, "select");   // stays selected: a second click undoes it
  }
}
