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
  // A project's raid boss: a living fortress, stormed task by task (only a picture, see raid_hp in game/projects.py)
  raid_fort: [
    ".kkk..kkkk..kkk.", ".knk..knnk..knk.", ".knkkkknnkkkknk.", ".knnnnnnnnnnnnk.",
    ".knNnnnnnnnnNnk.", ".knnkkknnkkknnk.", ".knnkyknnkyknnk.", ".knnnnnnnnnnnnk.",
    ".knnkwkwwkwknnk.", ".knnkkkkkkkknnk.", ".knnnnnnnnnnnnk.", ".kNnnnnnnnnnnNk.",
    ".kNNnnnnnnnnNNk.", "kkNNNNNNNNNNNNkk", "kkkkkkkkkkkkkkkk",
  ],
  // Symbol rows instead of bars (⚙ Display → Bars): a heart per 10 % life, a gem per 10 % XP.
  // Same size and build: k = edge, w = shine, r = fill. core.js colors them like the scheme.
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

// ------------------------------------------------------------------ Badges (wax seals)
// A seal is put together from a frame and a 5×5 symbol pressed into its middle (x = 4, y = 4).
// "1" = the wax, "2" = its dark tone: shade, ribbons and the symbol. Both colors come from the
// tier, so one frame serves all seven colors.
const SEAL = [
  "...k.kkk.k...", "..k1k111k1k..", ".k111111111k.", "k11111111112k", ".k111111112k.", "k11111111112k",
  ".k111111112k.", "k11111111112k", ".k111111112k.", "k11111111112k", ".k2k22222k2k.", "..k.kkkkk.k..",
];
const SEAL_CROWN = ["....k.k.k....", "...kykykyk...", "...kyyyyyk..."];   // amethyst, the last step
const SEAL_RIBBONS = ["...k2k.k2k...", "..k22k.k22k..", "..k2k...k2k..", "..kk.....kk.."];   // ruby and up
// Wax and dark tone per tier (game.achievement_tier): bronze, silver, gold, ruby, sapphire,
// amethyst, emerald (single badges). Bronze and emerald get a darker shade than their usual
// letters (n, G): in four tones (handheld) both would fall on the same tone and the symbol vanish.
const BADGE_TIERS = [
  ["#f08a3c", "#5a3a24"], ["#e8e8f0", "#9aa3b5"], ["#f5c542", "#b8892a"], ["#e2492f", "#9c2a1a"],
  ["#4a7fb5", "#2c4f7c"], ["#b9a3e3", "#7a5fb0"], ["#2fbf71", "#12623a"],
];
// One symbol per badge (keys as in ACHIEVEMENTS in app/items.py), "x" = pressed in.
const BADGE_SYMBOLS = {
  bosses: [".xxx.", "xxxxx", "x.x.x", "xxxxx", ".x.x."],          // skull
  streak: ["..x..", ".xx.x", ".xxxx", "xx.xx", ".xxx."],          // flame
  level: ["..x..", "xxxxx", ".xxx.", ".x.x.", "x...x"],           // star
  on_time: [".xxx.", "x...x", "x.x.x", "x...x", ".xxx."],         // target
  on_time_row: [".xxx.", "x.x.x", "x.xxx", "x...x", ".xxx."],     // clock
  keep_going: ["x.x..", ".x.x.", "..x.x", ".x.x.", "x.x.."],      // double arrow
  week_goals: [".x.x.", "xxxxx", "x...x", "x.x.x", "xxxxx"],      // calendar
  unbreakable: ["xx.xx", "xxxxx", "xxxxx", ".xxx.", "..x.."],     // heart
  companion: [".x.x.", "x...x", ".xxx.", "xxxxx", ".xxx."],       // paw
  collector: [".xxx.", "x...x", "xx.xx", "x...x", "xxxxx"],       // chest
  monsters: [".....", ".xxx.", "xx.xx", ".xxx.", "....."],        // eye
  big_project: ["..x..", ".x.x.", ".xxx.", "xxxxx", "xxxxx"],     // mountain
  perfect_week: ["....x", "...xx", "x.xx.", "xxx..", ".x..."],    // tick
  anniversary: ["..x..", ".....", ".xxx.", ".xxx.", "xxxxx"],     // candle
  first_pet: ["..x..", ".xxx.", "xx.xx", "xxxxx", ".xxx."],       // egg
  first_project: ["xxxxx", "xxxx.", "x....", "x....", "x...."],   // flag
  first_win: ["....x", "...x.", "x.x..", ".x...", "x.x.."],       // sword
  rewarded: [".x.x.", "xxxxx", "xx.xx", "xx.xx", "xxxxx"],        // present
  namer: ["....x", "...xx", "..xx.", ".x...", "x...."],           // quill
  fully_equipped: ["xxxxx", "xx.xx", "x...x", ".x.x.", "..x.."],  // shield
  xray: [".....", "xx.xx", "xxxxx", "xx.xx", "....."],            // glasses
  close_call: ["xx.xx", "x.xxx", "xx.xx", ".x.x.", "..x.."],      // cracked heart
  saver: [".xxx.", "xx.xx", "xx.xx", "xx.xx", ".xxx."],           // coin
  stylish: ["...xx", "..xxx", ".xx..", "xx...", "x...."],         // brush
  comeback: ["..x..", ".xxx.", "x.x.x", "..x..", "..x.."],        // arrow up
  bullseye: ["xxxxx", "x...x", "x.x.x", "x...x", "xxxxx"],        // square target
  undecided: [".xxx.", "x...x", "..xx.", ".....", "..x.."],       // question mark
  identity_crisis: ["xxxxx", "x.x.x", "xxxxx", "xx.xx", ".xxx."], // mask
  regular: [".x.x.", "xxxxx", "x.x.x", "x.x.x", ".xxx."],         // basket
  back_from_holiday: ["x.x.x", ".xxx.", "xxxxx", ".xxx.", "x.x.x"],   // sun
  final_whistle: ["xxxxx", ".x.x.", "..x..", ".xxx.", "xxxxx"],   // hourglass
  got_up: ["..x..", ".xxx.", "..x..", ".x.x.", "x...x"],          // standing figure
  weekend_warrior: ["x...x", ".x.x.", "..x..", ".x.x.", "x...x"], // crossed blades
  pet_birthday: ["..x..", "..x..", "xxxxx", "x...x", "xxxxx"],    // cake
  archivist: ["xx.xx", "x.x.x", "x.x.x", "xxxxx", "....."],       // book
};

// A badge as an <img>. tier: 0–6 as above. even = true: always the room for crown and ribbons,
// so seals side by side line up (the profile); without it the picture is only as big as needed.
function seal(key, tier, size = 3, cssClass = "", even = false) {
  const name = `seal:${key}:${tier}:${even ? 1 : 0}`;
  if (!SPRITES[name]) {   // put together once, then it is a sprite like the others
    const grid = SEAL.map((row) => [...row]);
    (BADGE_SYMBOLS[key] || []).forEach((row, y) => {
      [...row].forEach((char, x) => { if (char === "x") grid[4 + y][4 + x] = "2"; });
    });
    const fancy = tier >= 3 && tier <= 5;   // ruby and up: ribbons and a white shine, to be told apart in four tones too
    if (fancy) grid[2][3] = grid[3][2] = "w";
    const blank = ".".repeat(SEAL[0].length);
    const top = tier === 5 ? SEAL_CROWN : even ? [blank, blank, blank] : [];
    const bottom = fancy ? SEAL_RIBBONS : even ? [blank, blank, blank, blank] : [];
    SPRITES[name] = [...top, ...grid.map((row) => row.join("")), ...bottom];
  }
  const [wax, shade] = BADGE_TIERS[tier] || BADGE_TIERS[0];
  return sprite(name, size, cssClass, { 1: wax, 2: shade });
}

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
