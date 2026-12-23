// Kwesto – the interface: comparing words, for the searches in the settings (settings-page.js) and in the
// help (help.js). All in the browser: nothing typed there is sent anywhere.

// Lower case, without accents, "ü" as "ue": typing either way finds both.
const FOLD = { ä: "ae", ö: "oe", ü: "ue", ß: "ss" };
const foldText = (text) => [...text.toLowerCase().normalize("NFC")].map((c) => FOLD[c] ?? c.normalize("NFD").replace(/\p{M}/gu, "")).join("");
const textWords = (text) => foldText(text).split(/[^\p{L}\p{N}]+/u).filter(Boolean);

// One typo: a letter wrong, missing, too many, or two swapped. `word` may go on after what was typed.
function oneTypo(typed, word) {
  let i = 0;
  while (i < typed.length && typed[i] === word[i]) i++;
  const rest = (from, to) => word.startsWith(typed.slice(from), to);
  return rest(i + 1, i + 1) || rest(i, i + 1) || rest(i + 1, i)
    || (typed[i] === word[i + 1] && typed[i + 1] === word[i] && rest(i + 2, i + 2));
}
// One or two letters stand in the middle of nearly every name: they only count at the start of a word.
const inside = (typed) => typed.length > 2;
const TYPO_MIN = 5;   // letters: in shorter words one other letter is mostly another word

// A text as HTML with the typed letters marked.
function markLetters(text, typed) {
  const letters = [...text];
  const folded = letters.map(foldText), all = folded.join("");
  const on = letters.map(() => false);
  for (const q of typed) {
    const start = all.search(new RegExp(`(?<![\\p{L}\\p{N}])${q}`, "u"));   // rather the start of a word; q is only letters and digits
    const at = start >= 0 || !inside(q) ? start : all.indexOf(q);
    if (at < 0) continue;
    let pos = 0;   // "ü" is two letters in the folded text: count along
    folded.forEach((f, i) => {
      if (pos < at + q.length && pos + f.length > at) on[i] = true;
      pos += f.length;
    });
  }
  return letters.map((c, i) => (on[i] ? `<mark>${esc(c)}</mark>` : esc(c))).join("").replaceAll("</mark><mark>", "");
}
