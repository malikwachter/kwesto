// Draws the README's small pictures (docs/img/) from the app's own pixel grids, so the hero there
// is always the hero of the game. Needs only Deno, the tool that also lints the scripts:
//
//   deno run --allow-read --allow-write tools/readme_images.js
//
// The screens of the app in docs/img/ (screen-*.png) are not made here: docs/development.md says how.

const here = (path) => new URL(path, import.meta.url);
const text = (name) => Deno.readTextFileSync(here("../app/static/" + name));

// sprites.js and creatures.js are scripts for the browser, not modules: run both as one function
// and hand out what they define. Nothing is drawn while they load, so no page is needed.
const { COLORS, SPRITES, SPRITE_COLORS } = new Function(
  text("sprites.js") + "\n" + text("creatures.js") + "\nreturn { COLORS, SPRITES, SPRITE_COLORS };")();

// Every file is twice as large as the README shows it, so it stays sharp on dense screens.
// file: [sprite, pixels per sprite pixel]. All feature pictures are equally high and stand on
// the same line, so the titles below them line up.
const FEATURE_HEIGHT = 156;
const FEATURES = {
  "feature-quests": ["clipboard", 8],
  "feature-battle": ["dragon", 6],
  "feature-pet": ["fox", 6],
  "feature-encounters": ["enc_trader", 6],
  "feature-yours": ["raid_fort", 6],
  "feature-small": ["egg", 8],
};
const NIGHT = "#1c0a0e", GOLD = "#ffc53d";   // Glut, the default scheme (themes.css)

const rgb = (hex) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));

// A picture as a plain list of bytes: red, green, blue, opacity for every pixel. All zero = see-through.
function canvas(width, height, color = null) {
  const pixels = new Uint8Array(width * height * 4);
  const c = { width, height, pixels };
  if (color) fill(c, 0, 0, width, height, color);
  return c;
}

function fill(c, left, top, width, height, color) {
  const [r, g, b] = rgb(color);
  for (let y = top; y < top + height; y++) {
    for (let x = left; x < left + width; x++) c.pixels.set([r, g, b, 255], (y * c.width + x) * 4);
  }
}

// The same rule as drawSprite() in sprites.js: a letter takes the picture's own color, else the shared one.
function paint(c, name, left, top, size) {
  const palette = { ...COLORS, ...SPRITE_COLORS[name] };
  SPRITES[name].forEach((row, y) => [...row].forEach((char, x) => {
    if (palette[char]) fill(c, left + x * size, top + y * size, size, size, palette[char]);
  }));
}

const widthOf = (name) => Math.max(...SPRITES[name].map((row) => row.length));

// ---------------------------------------------------------------------------------------------
// Writing a PNG file by hand: a header, the packed pixels, an end mark. Each part ("chunk") is
// its length, its name, its bytes and a checksum over name and bytes.
// ---------------------------------------------------------------------------------------------
const CRC_TABLE = Array.from({ length: 256 }, (_, n) => {
  for (let k = 0; k < 8; k++) n = n & 1 ? 0xedb88320 ^ (n >>> 1) : n >>> 1;
  return n >>> 0;
});

function chunk(kind, data) {
  const out = new Uint8Array(12 + data.length), view = new DataView(out.buffer);
  view.setUint32(0, data.length);
  out.set(new TextEncoder().encode(kind), 4);
  out.set(data, 8);
  let crc = 0xffffffff;
  for (const byte of out.subarray(4, 8 + data.length)) crc = CRC_TABLE[(crc ^ byte) & 255] ^ (crc >>> 8);
  view.setUint32(8 + data.length, (crc ^ 0xffffffff) >>> 0);
  return out;
}

async function save(file, c) {
  const row = c.width * 4 + 1;   // every row starts with one byte "how it is filtered": 0 = not at all
  const raw = new Uint8Array(row * c.height);
  for (let y = 0; y < c.height; y++) raw.set(c.pixels.subarray(y * c.width * 4, (y + 1) * c.width * 4), y * row + 1);
  const packed = new Uint8Array(await new Response(
    new Blob([raw]).stream().pipeThrough(new CompressionStream("deflate"))).arrayBuffer());
  const head = new Uint8Array(13), view = new DataView(head.buffer);
  view.setUint32(0, c.width);
  view.setUint32(4, c.height);
  head.set([8, 6, 0, 0, 0], 8);   // 8 bits per color, with opacity, the rest as usual
  const parts = [new Uint8Array([137, 80, 78, 71, 13, 10, 26, 10]), chunk("IHDR", head), chunk("IDAT", packed),
    chunk("IEND", new Uint8Array(0))];
  await Deno.writeFile(here("../docs/img/" + file + ".png"), new Uint8Array(await new Blob(parts).arrayBuffer()));
  console.log(`docs/img/${file}.png  ${c.width} x ${c.height}`);
}

await Deno.mkdir(here("../docs/img/"), { recursive: true });

// The hero on Glut's dark red in a golden frame, like the app's icon
const size = 8, frame = 10, side = 228;
const logo = canvas(side, side, GOLD);
fill(logo, frame, frame, side - 2 * frame, side - 2 * frame, NIGHT);
paint(logo, "hero", (side - widthOf("hero") * size) / 2, (side - SPRITES.hero.length * size) / 2, size);
await save("hero", logo);

for (const [file, [name, px]] of Object.entries(FEATURES)) {
  const c = canvas(widthOf(name) * px, FEATURE_HEIGHT);
  paint(c, name, 0, FEATURE_HEIGHT - SPRITES[name].length * px, px);
  await save(file, c);
}
