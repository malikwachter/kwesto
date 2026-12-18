// Pixel images as text. Every letter is one pixel, the colors are in COLORS.
// "." is transparent. Your own monster? Just add a new grid here
// and enter its name as "image" for the boss in app/items.py.

const COLORS = {
  k: "#0e1024", w: "#e8e8f0", g: "#2fbf71", G: "#1e8a50", y: "#f5c542", Y: "#b8892a",
  r: "#e2492f", R: "#9c2a1a", b: "#4a7fb5", B: "#2c4f7c", s: "#f2c29b", n: "#8a5a3b",
  N: "#5a3a24", p: "#b9a3e3", P: "#7a5fb0", o: "#f08a3c", a: "#9aa3b5", A: "#5d6478",
};

const SPRITES = {
  hero: [
    "......kkkk......", "....kknnnnkk....", "...knnnnnnnnk...", "...knssssssnk...",
    "...kskssssksk...", "...kssssssssk...", "...kssrrrrssk...", "....kksssskk....",
    "...kbbbbbbbbk...", "..kbbbbyybbbbk..", "..ksbbbbbbbbsk..", "...kbbbbbbbbk...",
    "...kNNNkkNNNk...", "...kNNk..kNNk...", "..kkkkk..kkkkk..",
  ],
  slime: [
    "................", "......kkkk......", "....kkggggkk....", "...kggggggggk...",
    "..kggwkggwkggk..", "..kggwkggwkggk..", "..kggggggggggk..", ".kggggkkkkggggk.",
    ".kgggkrrrrkgggk.", ".kggggggggggggk.", "kGgggggggggggGGk", "kGGGGGGGGGGGGGGk",
    ".kkkkkkkkkkkkkk.",
  ],
  golem: [
    "....kkkkkkkk....", "...kaaaaaaaak...", "...kayaaaayak...", "...kaaaaaaaak...",
    "...kaAkkkkAak...", ".kkkaaaaaaaakkk.", "kaaakaabbaakaaak", "kaaakabbbbakaaak",
    "kaaakaabbaakaaak", "kAAkkaaaaaakkAAk", "....kaaaaaak....", "....kaak.kaak...",
    "...kAAAk.kAAAk..", "...kkkkk.kkkkk..",
  ],
  dragon: [
    "..k.........k...", "..kk.......kk...", "..krk.....krk...", "...krrrrrrrrk...",
    "...kryrrrryrk...", "...krrrrrrrrk...", "....krrrrrrk....", "..kkkrrrrrrkkk..",
    ".krrkrryyrrkrrk.", "krrrkryyyyrkrrrk", "kRRkkryyyyrkkRRk", "....krryyrrk....",
    "....krrrrrrkk...", "...krrk..krrk.kk", "...kkk....kkk...",
  ],
  hydra: [
    ".kk....kk....kk.", "kppk..kppk..kppk", "kpyk..kpyk..kpyk", ".kpk...kpk..kpk.",
    "..kpk..kpk.kpk..", "...kpkkkpkkpk...", "....kppppppk....", "...kppwpwpppk...",
    "..kpwpwpwpwppk..", "..kppppppppppk..", "..kPPPPPPPPPPk..", "...kPPk..kPPk...",
    "...kkkk..kkkk...",
  ],
  ghost: [
    ".....kkkkkk.....", "....kwwwwwwk....", "...kwwwwwwwwk...", "..kwwkkwwkkwwk..",
    "..kwwkkwwkkwwk..", "..kwwwwwwwwwwk..", "..kwwwwkkwwwwk..", "..kwwwkwwkwwwk..",
    "..kwwwwwwwwwwk..", "..kwwwwwwwwwwk..", "..kwwwwwwwwwwk..", "..kwwkwwwkwwwk..",
    "..kk.kk.kk.kkk..",
  ],
  // Pets
  fox: [
    "k..........k", "kok......kok", "koo......ook", "koookkkkoook", "kooooooooook",
    "kookooookook", ".kwwwkkwwwk.", "..kwwwwwwk..", "...kooook...", "..koooooook.",
    "..kooooookwk", "..kkkkkkkk..",
  ],
  owl: [
    "kk........kk", "knnkkkkkknnk", "knnnnnnnnnnk", "kwwwnnnnwwwk", "kwkwnnnnwkwk",
    "kwwwnyynwwwk", "knnnnyynnnnk", "knnssssssnnk", "knnssssssnnk", ".knnssssnnk.",
    "..kykkkkyk..", "..kkk..kkk..",
  ],
  baby_dragon: [
    "..k......k..", "..kgk..kgk..", "..kggkkggk..", ".kggggggggk.", ".kgkggggkgk.",
    ".kggggggggk.", "..kgggggggk.", "kgkkyyyykkgk", "kggkyyyykggk", ".k.kyyyyk.k.",
    "...kggggkkk.", "...kk..kk...",
  ],
  blob: [
    "............", "....kkkk....", "..kkbbbbkk..", ".kbbbbbbbbk.", ".kbwkbbwkbk.",
    ".kbbbbbbbbk.", "kbbbbkkbbbbk", "kbbbbbbbbbbk", "kBbbbbbbbbBk", "kBBBBBBBBBBk",
    ".kkkkkkkkkk.",
  ],
  egg: [
    "...kkkk...", "..kwwwwk..", ".kwwwwwwk.", ".kwgwwwgk.", "kwwwwwwwwk",
    "kwwgwwgwwk", "kwwwwwwwwk", ".kwwwwwwk.", "..kkkkkk..",
  ],
  // Items
  potion: [
    "...knnk...", "...kkkk...", "...kwwk...", "..kwrrwk..", ".krrrrrrk.",
    "krrwrrrrrk", "krwrrrrrrk", "krrrrrrrrk", ".krrrrrrk.", "..kkkkkk..",
  ],
  hammer: [
    ".kkkkkk...", "kaaaaaak..", "kaAAAAak..", "kkkknkk...", "...knk....",
    "...knk....", "...knk....", "...knk....", "...kkk....",
  ],
  half_shield: [
    "kkkkkkkkkk", "kbbbbaaaak", "kbbbbaaaak", "kbbbbaaaak", "kbbbbaaaak",
    ".kbbbaaak.", ".kbbbaaak.", "..kbbaak..", "...kbak...", "....kk....",
  ],
  jester: [
    "y..r..y", "yy.r.yy", "yyrrryy", ".kssk..", ".swsws.", ".sksks.", "..srs..", ".PyPyP.", "PPyPyPP",
  ],
  hourglass: [
    "NNNNNNNNNN", ".kwwwwwwk.", ".kwyyyywk.", "..kyyyyk..", "...kyyk...", "....yy....",
    "...kwyk...", "..kwwyyk..", ".kwyyyyyk.", ".kyyyyyyk.", "NNNNNNNNNN",
  ],
  glasses: [
    "..........", "kkkk..kkkk", "kbwbkkkbwb", "kbbbk.kbbb", "kkkk..kkkk", "..........",
  ],
  clipboard: [
    "...kkkk...", "kkkkyykkkk", "knnkkkknnk", "knwwwwwwnk", "knwgwAAwnk", "knwwwwwwnk",
    "knwgwAAwnk", "knwwwwwwnk", "knwAwAAwnk", "knwwwwwwnk", "knnnnnnnnk", "kkkkkkkkkk",
  ],
  joker: [
    "kkkkkkkk", "kwwwwwwk", "kwrwwwwk", "kwwyywwk", "kwyyyywk",
    "kwwyywwk", "kwwwwrwk", "kwwwwwwk", "kkkkkkkk",
  ],
  sword: [
    "........kk", ".......kwk", "......kwk.", ".....kwk..", "....kwk...",
    "k..kwk....", "kk.kk.....", ".kyk......", "kykkk.....", "kk........",
  ],
  helmet: [
    "..kkkkkk..", ".kaaaaaak.", "kaaaaaaaak", "kaawaaaaak", "kaakkkkaak",
    "kak....kak", "kak....kak", "kkk....kkk",
  ],
  armor: [
    "kk.kkkk.kk", "kakaaaakak", "kaaaaaaaak", ".kaaAAaak.", ".kaaaaaak.",
    ".kaaAAaak.", ".kaaaaaak.", ".kkkkkkkk.",
  ],
  boots: [
    "..kkkk....", "..knnk....", "..knnk....", "..knnk....", "..knnkkkk.",
    "..knnnnnnk", ".kNNNNNNNk", ".kkkkkkkkk",
  ],
  duck: [
    "..kkk.....", ".kyyyk....", ".kykyykk..", ".kyyyyook.", "..kyyk....",
    "kkyyyykkk.", "kyyyyyyyyk", "kyyyyyyyyk", ".kyyyyyyk.", "..kkkkkk..",
  ],
  plant: [
    "...k.k....", "..kgkgk...", "..kgggk...", "...kgk....", "..kkkkkk..",
    "..kooook..", "..kooook..", "...kook...", "...kkkk...",
  ],
  cat: [
    "k...k.....", "kk.kk.....", "kaaak.....", "kyayak....", "kaaaak.kk.",
    ".kaaaakak.", ".kaaaaak..", ".kaaaaak..", ".kkkkkk...",
  ],
  crown: [
    "k...k...k", "kk.kyk.kk", "kykyyykyk", "kyyyryyyk", "kyyyyyyyk", "kYYYYYYYk", "kkkkkkkkk",
  ],
  // A project's raid boss: a living fortress, stormed task by task (only a picture, see raid_hp in game.py)
  raid_fort: [
    ".kkk..kkkk..kkk.", ".knk..knnk..knk.", ".knkkkknnkkkknk.", ".knnnnnnnnnnnnk.",
    ".knNnnnnnnnnNnk.", ".knnkkknnkkknnk.", ".knnkyknnkyknnk.", ".knnnnnnnnnnnnk.",
    ".knnkwkwwkwknnk.", ".knnkkkkkkkknnk.", ".knnnnnnnnnnnnk.", ".kNnnnnnnnnnnNk.",
    ".kNNnnnnnnnnNNk.", "kkNNNNNNNNNNNNkk", "kkkkkkkkkkkkkkkk",
  ],
  // Symbol rows instead of bars (⚙ Display → Bars): a heart per 10 % life, a gem per 10 % XP.
  // Same size and build: k = edge, w = shine, r = fill. app.js colors them like the scheme.
  heart: [".kk.kk.", "kwrkrrk", "krrrrrk", ".krrrk.", "..krk..", "...k..."],
  gem: ["..kkk..", ".kwrrk.", "kwrrrrk", ".krrrk.", "..krk..", "...k..."],
  // Tab icons that are not items (the tabs use sword, helmet and potion as well)
  scroll: [
    ".kkkkkkkk.", "knnnnnnnnk", ".kwwwwwwk.", ".kwaaaawk.", ".kwwwwwwk.",
    ".kwaaawwk.", ".kwwwwwwk.", ".kwaaaawk.", "knnnnnnnnk", ".kkkkkkkk.",
  ],
  chart: [
    "........kkk", "........kgk", "....kkk.kgk", "....kyk.kgk", "kkk.kyk.kgk",
    "krk.kyk.kgk", "krk.kyk.kgk", "krk.kyk.kgk", "kkkkkkkkkkk",
  ],
  gear: [
    "....kkk....", ".kk.kak.kk.", ".kakaaakak.", "..kaaaaak..", "kkaakkkaakk", "kaaak.kaaak",
    "kkaakkkaakk", "..kaaaaak..", ".kakaaakak.", ".kk.kak.kk.", "....kkk....",
  ],
};

const _spriteCache = {};

// Brightness of a color (0 = black, 1 = white), as people see it: green looks brighter than blue.
function luminance(hex) {
  const [r, g, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255)
    .map((c) => (c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4));
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

// A scheme can allow only four tones for all pictures (--px-tones in style.css, darkest first),
// like the screen of an old handheld console. Every color then takes a tone by its brightness;
// red stays the third tone, so hearts and wounds still stand out. Limits as in the Designkonzept.
// darker: every tone one step darker (class "dim": a sad pet, a defeated raid boss, broken armor).
// Elsewhere CSS greys those out with a filter, which would leave the four tones.
function toTones(palette, tones, darker = false) {
  const step = darker ? 1 : 0;
  const out = {};
  for (const [char, color] of Object.entries(palette)) {
    const L = /^#[0-9a-f]{6}$/i.test(color) ? luminance(color) : 1;
    out[char] = tones[Math.max(0, (L < 0.03 ? 0 : L < 0.12 ? 1 : L < 0.4 ? 2 : 3) - step)];
  }
  out.r = tones[2 - step];
  return out;
}

// Returns an <img> as HTML text. size = screen pixels per grid pixel.
// colors (optional) replaces the colors of some letters, e.g. { r: "#ff5a2e" }: the same picture
// in the colors of the scheme. Each color mix is drawn once and then kept like the others.
function sprite(name, size = 4, cssClass = "", colors = null) {
  const grid = SPRITES[name] || SPRITES.egg;
  const toneText = getComputedStyle(document.documentElement).getPropertyValue("--px-tones").trim();
  const tones = toneText.split(/\s+/);
  let palette = colors ? { ...COLORS, ...colors } : COLORS;
  // In four tones a "dim" picture is drawn darker instead of grey (style.css drops the filter there)
  const darker = tones.length === 4 && cssClass.split(" ").includes("dim");
  if (tones.length === 4) palette = toTones(palette, tones, darker);
  const cacheKey = name + "@" + size + (colors ? JSON.stringify(colors) : "") + toneText + (darker ? "-dim" : "");
  if (!_spriteCache[cacheKey]) {
    const width = Math.max(...grid.map((row) => row.length));
    const c = document.createElement("canvas");
    c.width = width * size;
    c.height = grid.length * size;
    const ctx = c.getContext("2d");
    grid.forEach((row, y) => {
      [...row].forEach((char, x) => {
        if (palette[char]) {
          ctx.fillStyle = palette[char];
          ctx.fillRect(x * size, y * size, size, size);
        }
      });
    });
    _spriteCache[cacheKey] = { src: c.toDataURL(), w: c.width, h: c.height };
  }
  const s = _spriteCache[cacheKey];
  return `<img class="px ${cssClass}" src="${s.src}" width="${s.w}" height="${s.h}" alt="">`;
}
