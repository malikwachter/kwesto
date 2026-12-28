// Draws the README's small pictures (docs/img/) from the app's own pixel grids, so the hero there
// is always the hero of the game. Needs only Deno, the tool that also lints the scripts:
//
//   deno run --allow-read --allow-write tools/readme_images.js
//
// With the folder of the website's screenshots (its tools/website/shots.sh makes them from the demo
// game) it also puts three of them together as docs/img/screens.png, the large picture of the README:
//
//   deno run --allow-read --allow-write tools/readme_images.js ../kwesto-website/website/img
//
// The Android app's README gets its pictures from here too, because the sprites live here. With the
// folder of the app's repository, only that README's pictures are made, in its docs/img/:
//
//   deno run --allow-read --allow-write tools/readme_images.js --app ../kwesto-android
//
// Its large picture needs three pictures of a phone (APP_SCREENS below), from the app's own folder
// of store screenshots or from a folder named after the app's. Without them it is left as it is.
//
//   deno run --allow-read --allow-write tools/readme_images.js --app ../kwesto-android FOLDER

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
// The app's README: its own six features. The snooze clock is 28 pixels high, so these are a bit higher.
const APP_FEATURE_HEIGHT = 168;
const APP_FEATURES = {
  "feature-widgets": ["axolotl", 6],
  "feature-reminders": ["snooze_clock", 6],
  "feature-offline": ["hourglass", 10],
  "feature-login": ["half_shield", 10],
  "feature-phone": ["wind_boots", 10],
  "feature-small": ["egg", 8],
};
const NIGHT = "#1c0a0e", GOLD = "#ffc53d", SHADOW = "#0a0305";   // Glut, the default scheme (themes.css)

// The large picture: the quest page on a full HD screen, and at its right two phones that cover its
// lower part and hang out below it. Every screen stands in a dark frame with a hard shadow to the
// lower right, like the cards of the app. All numbers are pixels of the picture.
const SCREENS = { desktop: "app-desktop-wide-en", left: "app-quests-en", right: "app-battle-en" };
const EDGE = 6, DROP = 12;      // the frame's width, and how far its shadow falls
const PHONE_WIDTH = 516;        // a phone, about a quarter as wide as the desktop
const PHONE_GAP = 30;           // between the two phones
const PHONE_TOP = 546;          // just below the buttons under the stage, so pet and boss stay visible

// The app's large picture: three phones side by side, in the same frames. The screenshots lie where
// app stores look for them, so they are named in the order the stores show them.
const APP_SHOTS = "fastlane/metadata/android/en-US/images/phoneScreenshots";
const APP_SCREENS = ["1-widgets", "2-game", "3-notifications"];
const APP_GAP = 36;             // between two phones

// Where save() writes. With --app it becomes the app's docs/img/.
let folder = import.meta.dirname + "/../docs/img/";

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

// Copies a picture into a larger one. Screenshots have no see-through parts, so the pixels just replace.
function paste(c, picture, left, top) {
  for (let y = 0; y < picture.height; y++) {
    c.pixels.set(picture.pixels.subarray(y * picture.width * 4, (y + 1) * picture.width * 4), ((top + y) * c.width + left) * 4);
  }
}

// A screen in its frame: first the shadow, then the frame over it, then the screen inside.
function place(c, screen, left, top) {
  const width = screen.width + 2 * EDGE, height = screen.height + 2 * EDGE;
  fill(c, left + DROP, top + DROP, width, height, SHADOW);
  fill(c, left, top, width, height, SHADOW);
  paste(c, screen, left + EDGE, top + EDGE);
}

// A smaller copy of a picture. Each new pixel is the average of the patch of old pixels it covers,
// counted by how much of each old pixel lies inside the patch: that keeps thin lines and small text.
function shrink(picture, width) {
  const step = picture.width / width;   // old pixels per new pixel, the same in both directions
  const out = canvas(width, Math.round(picture.height / step));
  for (let y = 0; y < out.height; y++) {
    for (let x = 0; x < width; x++) {
      const sum = [0, 0, 0, 0];
      let weight = 0;
      for (let oy = Math.floor(y * step); oy < Math.min(picture.height, (y + 1) * step); oy++) {
        const rows = Math.min(oy + 1, (y + 1) * step) - Math.max(oy, y * step);
        for (let ox = Math.floor(x * step); ox < Math.min(picture.width, (x + 1) * step); ox++) {
          const share = rows * (Math.min(ox + 1, (x + 1) * step) - Math.max(ox, x * step));
          const at = (oy * picture.width + ox) * 4;
          for (let k = 0; k < 4; k++) sum[k] += picture.pixels[at + k] * share;
          weight += share;
        }
      }
      out.pixels.set(sum.map((value) => Math.round(value / weight)), (y * width + x) * 4);
    }
  }
  return out;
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
  await Deno.writeFile(folder + file + ".png", new Uint8Array(await new Blob(parts).arrayBuffer()));
  console.log(`${app ? app + "/" : ""}docs/img/${file}.png  ${c.width} x ${c.height}`);
}

// Reading a PNG file is the same backwards: collect the packed pixels of all IDAT chunks, unpack
// them, then undo each row's filter. A filter stores a byte as its difference to a guess made from
// the bytes left of it, above it, or both; adding the guess again gives the byte back.
async function load(path) {
  const bytes = await Deno.readFile(path), view = new DataView(bytes.buffer);
  const packed = [];
  let width = 0, height = 0, channels = 0;
  for (let at = 8; at < bytes.length;) {
    const length = view.getUint32(at), kind = new TextDecoder().decode(bytes.subarray(at + 4, at + 8));
    const data = bytes.subarray(at + 8, at + 8 + length);
    if (kind === "IHDR") {
      width = view.getUint32(at + 8);
      height = view.getUint32(at + 12);
      const [depth, type, , , interlaced] = data.subarray(8);
      if (depth !== 8 || ![2, 6].includes(type) || interlaced) throw new Error(path + ": only plain 8-bit color PNG files can be read");
      channels = type === 6 ? 4 : 3;   // with or without opacity
    }
    if (kind === "IDAT") packed.push(data);
    at += 12 + length;
  }
  const raw = new Uint8Array(await new Response(
    new Blob(packed).stream().pipeThrough(new DecompressionStream("deflate"))).arrayBuffer());
  const c = canvas(width, height), row = width * channels;
  let above = new Uint8Array(row);
  for (let y = 0; y < height; y++) {
    const filter = raw[y * (row + 1)], line = raw.subarray(y * (row + 1) + 1, (y + 1) * (row + 1));
    for (let i = 0; i < row; i++) {
      const left = i >= channels ? line[i - channels] : 0, up = above[i], corner = i >= channels ? above[i - channels] : 0;
      let guess = 0;
      if (filter === 1) guess = left;
      else if (filter === 2) guess = up;
      else if (filter === 3) guess = (left + up) >> 1;
      else if (filter === 4) {   // "Paeth": whichever of the three neighbours is nearest to left + up - corner
        const p = left + up - corner, toLeft = Math.abs(p - left), toUp = Math.abs(p - up), toCorner = Math.abs(p - corner);
        guess = toLeft <= toUp && toLeft <= toCorner ? left : toUp <= toCorner ? up : corner;
      }
      line[i] = (line[i] + guess) & 255;
    }
    for (let x = 0; x < width; x++) {
      const at = x * channels;
      c.pixels.set([line[at], line[at + 1], line[at + 2], channels === 4 ? line[at + 3] : 255], (y * width + x) * 4);
    }
    above = line;
  }
  return c;
}

// All feature pictures of one README: equally high, each sprite standing on the lower edge
async function features(list, height) {
  for (const [file, [name, px]] of Object.entries(list)) {
    const c = canvas(widthOf(name) * px, height);
    paint(c, name, 0, height - SPRITES[name].length * px, px);
    await save(file, c);
  }
}

const app = Deno.args[0] === "--app" ? Deno.args[1] : null;
if (Deno.args[0] === "--app" && !app) throw new Error("--app needs the folder of the app's repository");
if (app) folder = app.replace(/\/+$/, "") + "/docs/img/";
await Deno.mkdir(folder, { recursive: true });

if (app) {
  await features(APP_FEATURES, APP_FEATURE_HEIGHT);
  const from = Deno.args[2] || `${app}/${APP_SHOTS}`;
  const files = APP_SCREENS.map((name) => `${from}/${name}.png`);
  const missing = files.filter((file) => { try { Deno.statSync(file); return false; } catch { return true; } });
  if (missing.length) {
    console.log("screens.png left as it is, these pictures are missing:\n  " + missing.join("\n  "));
  } else {
    const phones = (await Promise.all(files.map(load))).map((shot) => shrink(shot, PHONE_WIDTH));
    const framed = PHONE_WIDTH + 2 * EDGE;
    const picture = canvas(phones.length * framed + (phones.length - 1) * APP_GAP + DROP,
      Math.max(...phones.map((phone) => phone.height)) + 2 * EDGE + DROP);
    phones.forEach((phone, i) => place(picture, phone, i * (framed + APP_GAP), 0));
    await save("screens", picture);
  }
} else {
  // The hero on Glut's dark red in a golden frame, like the app's icon
  const size = 8, frame = 10, side = 228;
  const logo = canvas(side, side, GOLD);
  fill(logo, frame, frame, side - 2 * frame, side - 2 * frame, NIGHT);
  paint(logo, "hero", (side - widthOf("hero") * size) / 2, (side - SPRITES.hero.length * size) / 2, size);
  await save("hero", logo);

  await features(FEATURES, FEATURE_HEIGHT);

  // The large picture, if the folder with the screenshots was given
  const shots = Deno.args[0];
  if (shots) {
    const [desktop, left, right] = await Promise.all(Object.values(SCREENS).map((name) => load(`${shots}/${name}.png`)));
    const phones = [shrink(left, PHONE_WIDTH), shrink(right, PHONE_WIDTH)];
    const framed = PHONE_WIDTH + 2 * EDGE, lastLeft = desktop.width + 2 * EDGE - framed;   // flush with the desktop's right edge
    const picture = canvas(desktop.width + 2 * EDGE + DROP,
      Math.max(desktop.height, PHONE_TOP + phones[0].height) + 2 * EDGE + DROP);
    place(picture, desktop, 0, 0);
    place(picture, phones[0], lastLeft - PHONE_GAP - framed, PHONE_TOP);
    place(picture, phones[1], lastLeft, PHONE_TOP);
    await save("screens", picture);
  }
}
