// Pixel images as text. Every letter is one pixel, the colors are in COLORS.
// "." is transparent. Your own monster? Just add a new grid here
// and enter its name as "image" for the boss in app/items.py.

const COLORS = {
  k: "#0e1024", w: "#e8e8f0", g: "#2fbf71", G: "#1e8a50", y: "#f5c542", Y: "#b8892a",
  r: "#e2492f", R: "#9c2a1a", b: "#4a7fb5", B: "#2c4f7c", s: "#f2c29b", n: "#8a5a3b",
  N: "#5a3a24", p: "#b9a3e3", P: "#7a5fb0", o: "#f08a3c", a: "#9aa3b5", A: "#5d6478",
};

// The hero's own letters, one per body part: s skin, S skin shadow, h hair, H hair shadow, c clothes,
// C clothes shadow, L legs, F shoes; their edges t, u, i, I, d, D, l, f. Other pictures don't see these.
const HERO_COLORS = {
  s: "#f2c29b", S: "#d9a07a", t: "#856b55", u: "#775843", h: "#8a5a3b", H: "#5a3a24", i: "#4c3220", I: "#322014",
  c: "#4a7fb5", C: "#2c4f7c", d: "#294664", D: "#182b44", L: "#5a3a24", l: "#322014", F: "#3b2a22", f: "#201713",
};
// The hero's skin palette, [skin, shadow]. Visiting people get one of them by chance
// (game/encounters.py rolls it for every visit: data.skin); later the hero can pick one too.
const SKIN_TONES = [["#f2c29b", "#d9a07a"], ["#e0ac69", "#c08850"], ["#c68642", "#9a6330"], ["#8d5524", "#6b3e1a"],
  ["#5c3a1e", "#432a15"]];
// A color at 55 %: the edge tone of a body part (the hero's t, u, i … are made the same way).
function edgeTone(hex) {
  return "#" + [1, 3, 5].map((i) => Math.round(parseInt(hex.slice(i, i + 2), 16) * 0.55).toString(16).padStart(2, "0")).join("");
}
// The colors that give a person skin tone i: skin, shadow and their edges.
function skinColors(i) {
  const [s, S] = SKIN_TONES[i] || SKIN_TONES[0];
  return { s, S, t: edgeTone(s), u: edgeTone(S) };
}
// Visiting people (enc_witch …): like the hero, their outline is a darker tone of the part next to it,
// one letter per part (t, u skin; digits and the rest for hair, clothes, hats). Made from the drafts.
const ENC_PEOPLE_COLORS = {
  t: "#856b55", u: "#775843", S: "#d9a07a", L: "#5a3a24", F: "#3b2a22", "0": "#433461", "1": "#876c24",
  "2": "#322014", "3": "#322014", "4": "#201713", "5": "#555a64", "6": "#4c3220", "7": "#333742", "8": "#808084",
  "9": "#294664", x: "#7c281a", X: "#1a693e", z: "#114c2c", Z: "#56170e", v: "#182b44", V: "#844c21",
};
const SPRITE_COLORS = {
  hero: HERO_COLORS,
  ...Object.fromEntries(["enc_witch", "enc_healer", "enc_smith", "enc_veteran", "enc_trader", "enc_trainer", "enc_bard",
    "enc_librarian", "enc_apprentice", "enc_robber", "enc_rival"].map((k) => [k, ENC_PEOPLE_COLORS])),
  enc_friend: { ...HERO_COLORS, c: "#2fbf71", C: "#1e8a50", d: "#1a693e", D: "#114c2c" },   // the hero's body in green
};

const SPRITES = {
  // 20 × 23, built so that later the look (hair, skin) and worn items can change: its letters are
  // parts, not colors (HERO_COLORS). The edge is a darker tone of each part instead of black.
  hero: [
    "......iiiiiiii......", ".....ihhhhhhhhi.....", "....ihhhhhhhhhhi....", "....ihHhhhhhhHhi....",
    "....ihkksssskkhi....", "....tskwsssskwst....", "....uSssssssssSu....", "....tsssskksssst....",
    ".....uSssssssSu.....", "......ukSSSSku......", ".....dkcccccckd.....", "....dccccccccccd....",
    "....dcCccccccCcd....", "...dckcccccccckcd...", "...dckCccccccCkcd...", "...dckCCCCCCCCkcd...",
    "...tsknnnnnnnnkst...", "...ttdccccccccdtt...", "......DCCCCCCD......", "......lLLkkLLl......",
    "......lLLkkLLl......", ".....fFFFkkFFFf.....", ".....ffffffffff.....",
  ],
  slime: [
    "................", "......kkkk......", "....kkggggkk....", "...kggggggggk...",
    "..kggwkggwkggk..", "..kggwkggwkggk..", "..kggggggggggk..", ".kggggkkkkggggk.",
    ".kgggkrrrrkgggk.", ".kggggggggggggk.", "kGgggggggggggGGk", "kGGGGGGGGGGGGGGk",
    ".kkkkkkkkkkkkkk.",
  ],
  // The training dummy of the practice fight (battle.js, game/practice.py): a straw sack with a target on a wooden cross.
  dummy: [
    "....kkkkkk....", "...kyyyyyyk...", "...kyNyyNyk...", "...kyyyyyyk...", "....kyYYyk....",
    "kkkkkkkkkkkkkk", "knnnnnnnnnnnnk", "kkkkyyyyyykkkk", "...kyrrrryk...", "...kyrwwryk...", "...kyrwwryk...",
    "...kyrrrryk...", "...kyyyyyyk...", "....kkNNkk....", "......Nn......", "......Nn......", "....kkNNkk....", "...kNNNNNNk...",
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
  // Stands for the pet that is still to come (petCard in hero.js)
  paw: [
    "...oo..oo...", "..ooo..ooo..", "..ooo..ooo..", "oo.o....o.oo", "ooo.oooo.ooo", ".oooooooooo.", "..oooooooo..",
    ".oooooooooo.", ".oooooooooo.", "..ooo..ooo..",
  ],
  // The first pet hatches (hatch.js): two cracks, then the two halves
  egg_crack: [
    "...kkkk...", "..kwwkwk..", ".kwwkwwwk.", ".kwgkkwgk.", "kwwwwkwwwk",
    "kwwgwwgwwk", "kwwwwwwwwk", ".kwwwwwwk.", "..kkkkkk..",
  ],
  egg_open: [
    "...kkkk...", "..kwwkwk..", ".kwwkwwwk.", ".kwgkkwgk.", "kkkwwkkwwk",
    "kwwkkwwkkk", "kwwwwwwwwk", ".kwwwwwwk.", "..kkkkkk..",
  ],
  shell_top: ["...kkkk...", "..kwwwwk..", ".kwwwwwwk.", ".kwgwwwgk.", "kwwkwwkwwk", "kkk.kk.kkk"],
  shell_low: ["kk..kk..kk", "kwkkwwkkwk", "kwwwwwwwwk", ".kwwwwwwk.", "..kkkkkk.."],
  // The pets once more: worn out or asleep (_low), and very happy (_joy)
  fox_low: [
    "............", "............", ".kk......kk.", "kookkkkkkook", "kooooooooook", "kokkooookkok",
    ".kwwwkkwwwk.", "..kwwwwwwkb.", "..koooooook.", "..kooooookwk", "..kkkkkkkk..",
  ],
  fox_joy: [
    "k..........k", "kok......kok", "koo......ook", "koookkkkoook", "kookooookook", "kokokookokok",
    ".kwwwkkwwwk.", "..kwwrrwwk..", "...kooook.wk", "..koooookwok", "..kooooookk.", "..kkkkkkkk..",
  ],
  owl_low: [
    "............", ".kkkkkkkkkk.", "knnnnnnnnnnk", "knnnnnnnnnnk", "knnnnnnnnnnk", "knkkkyykkknk",
    "knbnnyynnnnk", "knnssssssnnk", "knnssssssnnk", ".knnssssnnk.", "..kykkkkyk..", "..kkk..kkk..",
  ],
  owl_joy: [
    ".kk........kk.", ".knnkkkkkknnk.", ".knnnnnnnnnnk.", ".kwkwnnnnwkwk.", ".kkwknnnnkwkk.",
    "kkwwwnyynwwwkk", "knknnnyynnnknk", "knknssssssnknk", ".kknssssssnkk.", "..knnssssnnk..",
    "...kykkkkyk...", "...kkk..kkk...",
  ],
  baby_dragon_low: [
    "............", "............", "..kk....kk..", ".kggkkkkggk.", ".kggggggggk.", ".kkkggggkkk.",
    ".kgbggggggk.", "..kggggggk..", ".kkkyyyykkk.", "kggkyyyykggk", ".kkkggggkkk.", "...kk..kk...",
  ],
  baby_dragon_joy: [
    "..k......k..", "..kgk..kgk..", "..kggkkggk..", ".kggggggggk.", ".kgkggggkgk.", ".kkgkggkgkk.",
    "k.kggrrggk.k", "kgkkyyyykkgk", "kggkyyyykggk", ".k.kyyyyk.k.", "...kggggkkk.", "...kk..kk...",
  ],
  blob_low: [
    "............", "............", "............", "............", "...kkkkkk...", ".kkbbbbbbkk.",
    "kbbbbbbbbbbk", "kbkkbbbbkkbk", "kbwbbkkbbbbk", "kBbbbbbbbbBk", "kBBBBBBBBBBk", ".kkkkkkkkkk.",
  ],
  blob_joy: [
    "....kkkk....", "...kbbbbk...", "..kbbbbbbk..", ".kbkbbbbkbk.", ".kkbkbbkbkk.", ".kbbbrrbbbk.",
    ".kbbbbbbbbk.", "..kbbbbbbk..", ".kBbbbbbbBk.", "kBBBBBBBBBBk", ".kkkkkkkkkk.",
  ],
  // The stage on the quest page (stage.js): sky, what grows in which season, what a boss leaves lying around
  st_sun: ["...oo...", ".oyyyyo.", ".yyyyyy.", "oyywyyyo", "oyyyyyyo", ".yyyyyy.", ".oyyyyo.", "...oo..."],
  st_raincloud: ["...aaa....", "..aAAAaa..", ".aAAAAAAa.", "aAAAAAAAAa", ".aaaaaaaa.", "..b..b..b.", ".b..b..b.."],
  st_cloud: ["...aaa....", "..awwaaa..", ".awwaaaaa.", "aaaaaaaaaa", ".AAAAAAAA."],
  st_flag: ["ayyyy.", "ayyyyy", "ayNyyy", "ayyyy.", "ay....", "a.....", "a.....", "a.....", "a....."],
  st_petal: ["r.", "rr"],
  st_leaf: ["oo.", ".oo"],
  st_flake: ["w.w", ".w.", "w.w"],
  st_grass: ["g..g..g", ".g.gg.g", "GgGgGgG"],
  st_tulip: ["r.r.r", "rrrrr", ".rrr.", "..g..", "g.g.g", ".ggg."],
  st_bloom: [".rr..", "ryyr.", ".rr..", ".g.g.", "..Gg.", "..G.."],
  st_bud: ["..r..", "..g..", ".Gg..", "..G.."],
  st_sunflower: [".yyyyy.", "yyNNNyy", "yNNNNNy", "yyNNNyy", ".yyyyy.", "...G...", ".GGG...", "...GGG.", "...G..."],
  st_bush: ["...gggg...", ".gggggggg.", "ggGgggGggg", "gGgggggGgg", "GGgGgGGgGG"],
  st_shroom: [".rrrr.", "rwrrwr", "rrrrrr", "..ww..", "..ww.."],
  st_fir: [
    "....w....", "...gwg...", "..ggggg..", "...wgg...", "..gggww..", ".ggggggg.", "..wwgg...",
    ".gggggww.", "ggggggggg", "....N....", "....N....",
  ],
  st_snowman: [
    "..AAAA..", "..AAAA..", ".AAAAAA.", "..wwww..", "..wkwk..", "..wwow..", ".rrrrrr.", "wwwwwwww",
    "wwwwwwww", ".wwwwww.",
  ],
  st_rock: ["..aaa...", ".aaaaA..", "aaaaaAA."],
  st_tuft: ["N...N..", ".N.NN..", ".NNN.N."],
  st_branch: ["N...N.", ".N.N..", ".NN..N", "..N.N.", "..NN..", "..N..."],
  st_puddle: ["..ggggg..", "gggGgggGg"],
  st_shirt: ["b.bb.b", "bbbbbb", ".bbbb.", ".bBbb."],
  st_dust: [".aaa.", "aAaAa", ".aaA."],
  st_sock: ["wwrr..", "rrrr..", "rrrr..", "rrrrrw", ".rrrrw"],
  st_fog: ["..aaaaaa..", "aaaaaaaaaa"],
  // … and its special days
  st_pennants: ["NNNNNNNNNNNNNNNN", "rrr.yyy.bbb.ppp.", ".r...y...b...p.."],
  st_lanterns: ["NNNNNNNNNNNNNNNN", "..N.......N.....", ".ooo.....rrr....", ".oyo.....ryr....", ".ooo.....rrr...."],
  st_sheaf: ["y.y.y.y", "yyyyyyy", ".yyyyy.", ".rrrrr.", "..yyy..", ".yyyyy.", "yyyYyyy", "yY.y.Yy"],
  st_pumpkin: ["....G....", ".oonoono.", "ooonooono", "ooonooono", "ooonooono", ".oonoono."],
  st_logs: ["..NN..NN..", ".NNNNNNNN.", "nNNnNNnNNn"],
  st_balloons: [".rr..yy.", "rwrrywyy", "rrrryyyy", ".rr..yy.", "..N..N..", "..N.N...", "...N...."],
  st_burst: [
    "....y....", ".y..y..y.", "..y...y..", "....y....", "yy.y.y.yy", "....y....", "..y...y..",
    ".y..y..y.", "....y....",
  ],
  st_cake: [
    ".....yo.....", ".....ww.....", ".....rr.....", "..kkkkkkkk..", ".kwwwwwwwwk.", ".kwwpwwwpwk.",
    ".knwnnwnnnk.", ".knnnnnnnnk.", ".kppppppppk.", ".knnnnnnnnk.", "kwwwwwwwwwwk", ".kkkkkkkkkk.",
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
  // The pet's food. It gets emptier while the pet eats (stage.js): bowl_2, bowl_1, bowl_0, below
  bowl: ["...nnnnnn...", "..nonnonnn..", "kkkkkkkkkkkk", "krrrrrrrrrrk", "krrwwwwwwrrk", ".krrrrrrrrk.", ".kRRRRRRRRk.", "..kkkkkkkk.."],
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
  // Random encounters (game/encounters.py, ENCOUNTERS in app/items.py). People stand on the hero's body;
  // their edges are letters too (ENC_PEOPLE_COLORS), so a rolled skin tone recolors face and edge alike.
  enc_fairy: ["......kkkk......", ".kk..kyyyyk..kk.", "kppkkyyyyyykkppk", "kpwpksksskskpwpk", "kpppkssrrsskpppk",
    ".kppkksssskkppk.", "..kkkwwwwwwkkk..", "....kwpwwpwk....", "...kswwwwwwsk...", "..ykkwwwwwwkk...",
    "..n.kwwwwwwwwk..", ".n..kppppppppk..", "....kkkkkkkkkk..", "......ks..sk....", "......kk..kk...."],
  enc_spring: ["......kk.......", ".....kbbk......", "....kbwbbk.....", "..w..kbbk..w...", ".wbw.kbbk.wbw..",
    "..w.kkbbkk..w..", ".kkkbbbbbbkkk..", "kaabbwbbbbwbaak", "kaAbbbbwbbbbAak", "kaaAbbbbbbbAaak", "kAaaaaaaaaaaaAk",
    "kaAaaAaaaAaaAak", ".kAAAAAAAAAAAk.", "..kkkkkkkkkkk.."],
  enc_witch: ["............00....", ".........00PP0....", ".......0PPPP0.....", ".....0PPPPPPP0....",
    ".0001yyyyyyyyk000.", "0PPPPPPPPPPPPPPPP0", "000kNNNNNNNNNNk000", "...2NkksssskkN2...", "...tskwsssskwst...",
    "...uSssssssssSu...", "...tsssskksssst...", "....uSssssssSu....", ".....ukSSSSku.....", "....0kPPPPPPk0....",
    "...0PPPPPPPPPP0...", "...0PPPPPPPPPP0...", "..0PkPPPPPPPPkP0..", "..0PkPPPPPPPPkP0..", "..0PkPPPPPPPPkP0..",
    "..tskyyyyyyyykst..", "..tt0PPPPPPPP0tt..", ".....0PPPPPP0.....", ".....3LLkkLL3.....", ".....3LLkkLL3.....",
    "....4FFFkkFFF4....", "....4444444444...."],
  enc_smith: ["...tttttttt.....", "..tsssssssst....", ".tsssssssssst...", ".tsnssssssnst...", ".tskksssskkst...",
    ".tskwsssskwst...", ".uSssssssssSu...", ".2NNNNkkNNNN2...", "..NNNNNNNNNN....", "...NNNNNNNN.5555",
    "..6kNNNNNNk6kaa5", ".6nnnnnnnnnnkAA7", ".6nNnnnnnnNnkkk6", "6nknnnnnnnnknkn.", "6nkNnnnnnnNknkn.",
    "6nkNNNNNNNNknkn.", "tskaaaaaaaakskn.", "tt6nnnnnnnn6t6..", "...2NNNNNN2.....", "...3LLkkLL3.....",
    "...3LLkkLL3.....", "..4FFFkkFFF4....", "..4444444444...."],
  enc_veteran: ["...55555555...", "..5aaaaaaaa5..", ".5aaaaaaaaaa5.", ".5kkkkkkkkkk5.", ".5akksssskka5.",
    ".tskksssskwst.", ".uSssssssssSu.", ".8wwwwkkwwww8.", "..wwwwwwwwww..", "...8wwwwww8...", "..5kaaaaaak5..",
    ".5aaaaaaaaaa5.", ".5aAaaaaaaAa5.", "5akaaaaaaaaka5", "5akAaaaaaaAka5", "5akAAAAAAAAka5", "tskRRRRRRRRkst",
    "tt5aaaaaaaa5tt", "...7AAAAAA7...", "...7AAkkAA7...", "...7AAkkAA7...", "..4FFFkkFFF4..", "..4444444444.."],
  enc_kobold: ["....k........", "...krk.......", "..krrrk......", ".krrrrrk.....", "krrrrrrrk....", "kkkkkkkkk....",
    "ksksssksk....", "ksssosssk....", "kwwwwwwwk....", ".kwwwwwk..kk.", "kgkwwwkgkkyyk", "kggkwkggskyyk",
    "kgggggggk.kk.", ".kggggggk....", ".kNNkkNNk....", "kkkk..kkkk..."],
  enc_librarian: ["......22......", ".....2NN2.....", "...22kkkk22...", "..2NNNNNNNN2..", ".2NNNNNNNNNN2.",
    ".2NNNNNNNNNN2.", ".5akkaaaakka5.", ".tskwsssskwst.", ".uSssssssssSu.", ".tsssskksssst.", "..uSssssssSu..",
    "...ukSSSSku...", "..0kPPPPPPk0..", ".0PPPPPPPPPP0.", ".0PPPPPPPPPP0.", "0PkPPPPPPPPkP0", "0PkPPPPPPPPkP0",
    "0PkkkkkkkkkkP0", "tskbwbbbbwbkst", "ttkbbbbbbbbktt", "..9kkkkkkkk9..", "...3LLkkLL3...", "...3LLkkLL3...",
    "..4FFFkkFFF4..", "..4444444444.."],
  enc_playmate: ["..kk.....kk.....", ".kwwk...kwwk....", ".kwpk...kwpk....", ".kwpk...kwpk....", ".kwwkkkkkwwk....",
    "kwwwwwwwwwwwk...", "kwwkwwwwkwwwk...", "kwwwwppwwwwwk..k", "kwwwwwwwwwwwk.kw", ".kwwwwwwwwwwkkwk",
    ".kwwwwwwwwwwwwk.", ".kwwwkwwwwkwwk..", ".kkkk.kkkk.kkk.."],
  enc_dig: ["..w..........w..", ".....kkkkk......", "....kyyyyyk.....", "....kyYyyyk.....", "....kyYyyyk..w..",
    ".....kkkkk......", "................", "......kkkk......", "....kkNNNNkk....", "...kNNnNNnNNk...",
    "..kNNNNNNNNNNk..", ".kNnNNNNNnNNNNk.", "kNNNNNNnNNNNNNNk", "kkkkkkkkkkkkkkkk"],
  enc_healer: ["...8888888888....", "..8wwwwwwwwww8...", ".8wwwwwwwwwwww8..", "8wkwawwwwwwawkw8.",
    "8wkwkksssskkwkw8.", "8wkskwsssskwskw8.", "8wkSssssssssSkw8.", "8wksssskksssskw8.", ".8tuSssssssSu88..",
    "....ukSSSSku.....", "...8kwwwwwwk8....", "..8wwwwwwwwww8...", "..8wawwwwwwaw8...", ".8wkwwwwwwwwkw8..",
    ".8wkawwwwwwakw8..", ".8wkaaaaaaaakkkxx", ".tskggggggggkknrx", ".tt8wwwwwwww8knn6", "....5aaaaaa5.6666",
    "....3LLkkLL3.....", "....3LLkkLL3.....", "...4FFFkkFFF4....", "...4444444444...."],
  enc_trader: ["....6666666666....", "....6nnnnnnnn6....", "....1yyyyyyyy1....", "kkk6kkkkkkkkkk6kkk",
    "...6nnnnnnnnnn6...", "...6nNnnnnnnNn6...", "...6nkksssskkn6...", "...tskwsssskwst...", "...uSssssssssSu...",
    "...tsssskksssst...", "....uSssssssSu....", ".....ukSSSSku.....", "....XkggggggkX....", "...XggggggggggX...",
    "...XgGggggggGgX...", "..XgkggggggggkgX..", "..XgkGggggggGkgX..", "..XgkGGGGGGGGkgX..", "..tskyyyyyyyykst..",
    "..ttXggggggggXtt..", ".....zGGGGGGz.....", ".....3LLkkLL3.....", ".....3LLkkLL3.....", "....4FFFkkFFF4....",
    "....4444444444...."],
  enc_trainer: ["......xx.......", ".....xrrx......", ".....xrrx......", "..555kkkk555...", ".5aaaaaaaaaa5..",
    ".7AAAAAAAAAA7..", ".5aAaaaaaaAa5..", ".5akksssskka5..", ".tskwsssskwst..", ".uSssssssssSk8.", ".tsssskksssskw8",
    "..uSssssssSukw8", "...ukSSSSku.8w8", "..ZkRRRRRRkZkw8", ".ZRRRRRRRRRRkw8", ".ZRRRRRRRRRRkw8", "ZRkRRRRRRRRkkw8",
    "ZRkRRRRRRRRkkw8", "ZRkRRRRRRRRkky1", "tskyyyyyyyykst.", "ttZRRRRRRRRZtt.", "...ZRRRRRRZ....", "...7AAkkAA7....",
    "...7AAkkAA7....", "..4FFFkkFFF4...", "..4444444444..."],
  enc_apprentice: ["..vvvvvvvvv.....", ".vBBBBBBBBkk....", "kkkkkkkkkkkk1...", ".1yYyyyyyyYy1...",
    ".1ykksssskky1...", ".tskwsssskwst...", ".uSssssssssSu...", ".tsssskksssst...", "..uSssssssSu....",
    "...ukSSSSku.....", "..VkooooookV....", ".VooooooooooV...", ".VoRooooooRoV...", "VokooooooookoV..",
    "VokRooooooRkoV..", "VokRRRRRRRRkoV..", "tsknnnnnnnnkkk66", "ttVooooooooknyn6", "...ZRRRRRRk66166",
    "...3LLkkLL3.....", "...3LLkkLL3.....", "..4FFFkkFFF4....", "..4444444444...."],
  enc_map: ["kkkkkkkkkkkkkk", "ksssssssssssNk", "ksYYsssssssssk", "kssYssssrsrssk", "ksssYssssrsssk",
    "kssssYssrsrssk", "ksssssYssssssk", "kssssYsssssssk", "ksssYssssssssk", "kssYsssssgsgsk", "ksYsssssgGgGsk",
    "ksssssssssssNk", "kkkkkkkkkkkkkk"],
  enc_bounty: ["kkkkkkkkkkkk", "kssssssssssk", "ksYYYYYYYYsk", "kssssssssssk", "kssskkkksssk", "ksskNNNNkssk",
    "ksskNkkNkssk", "ksskNNNNkssk", "kssskkkksssk", "kssssssssssk", "kssyyyyyyssk", "kssssssssssk", "kkkkknnkkkkk",
    "....knnk....", "....knnk....", "...kkkkkk..."],
  enc_bard: ["............8w8", "...........8ww8", "..00000000.8w8.", ".0PPPPPPPP0....", "0PPPPPPPPPPP0..",
    ".VooooooooooV..", ".VoRooooooRoV..", ".VokksssskkoV..", ".tskwsssskwst..", ".uSssssssssSu..", ".tsssskksssst..",
    "..uSssssssSu...", "...ukSSSSku....", "..XkggggggkX...", ".XggggggggggX..", ".XgGggggggGgX..", "XgkggggggggkgX.",
    "XgkGggggggGkgX.", "XgkGGGGGGGGkgX.", "tskyyyyyyyykst.", "ttXggggggggXtt.", "...zGGGGGGz....", "...3LLkkLL3....",
    "...3LLkkLL3....", "..4FFFkkFFF4...", "..4444444444..."],
  enc_star: [".........k...", "........kyk..", "......kkyyykk", "......kyyyyyk", ".......kyyyk.", ".......kykyk.",
    ".....Y.kk.kk.", "....YY.......", "...Yo........", "..Yo.........", ".Yo..........", "Y............"],
  enc_letter: ["kkkkkkkkkkkkkk", "kaawwwwwwwwaak", "kwwaawwwwaawwk", "kwwwwakkawwwwk", "kwwwwkrrkwwwwk",
    "kwwwkrRrrkwwwk", "kwwwwkrrkwwwwk", "kwwwwwkkwwwwwk", "kwwwwwwwwwwwwk", "kAAAAAAAAAAAAk", "kkkkkkkkkkkkkk"],
  enc_robber: ["...2222222222....", "..2NNNNNNNNNN2...", ".2NNNNNNNNNNNN2..", "2NkNNNNNNNNNNkN2.",
    "2NkNkksssskkNkN2.", "2NkkkwkkkkkwkkN2.", "2NkSssssssssSkN2.", "2NksssskksssskN2.", ".2tuSssssssSu22..",
    "....ukSSSSku.....", "...2kNNNNNNk2....", "..2NNNNNNNNNN25..", "..2NNNNNNNNNNka5.", ".2NkNNNNNNNNkka5.",
    ".2NkNNNNNNNNkka5.", ".2NkNNNNNNNNkkyy1", ".tskkkkkkkkkkst..", ".tt2NNNNNNNN2tt..", "....2NNNNNN2.....",
    "....2kkkkkk2.....", "....4kkkkkk4.....", "...4FFFkkFFF4....", "...4444444444...."],
  enc_rival: ["......xxxxxxxx....", ".....xrrrrrrrrx...", "....xrrrrrrrrrrx..", "....xrRrrrrrrRrx..",
    "....xrkksssskkrx..", "....tskwsssskwst..", "....uSssssssssSk8.", "....tsssskksssskw8", ".....uSssssssSukw8",
    "......ukSSSSku.8w8", ".....ZkRRRRRRkZkw8", "....ZRRRRRRRRRRkw8", "5555kkRRRRRRRRRkw8", "5aaaakRRRRRRRRkkw8",
    "5aRRakRRRRRRRRkkw8", "5aRRakRRRRRRRRkky1", "5aaaakyyyyyyyykst.", ".5aa5ZRRRRRRRRZtt.", "..55..ZRRRRRRZ....",
    "......3LLkkLL3....", "......3LLkkLL3....", ".....4FFFkkFFF4...", ".....4444444444..."],
  enc_cauldron: ["....p...p.......", ".....p.p..p.....", "...p..p..p......", "..kkkkkkkkkkkk..", ".kAggGggggGggAk.",
    "kkkkkkkkkkkkkkkk", ".kAAAAAAAAAAAAk.", "kAAaAAAAAAAAAAAk", "kAaAAAAAAAAAAAAk", "kAAAAAAAAAAAAAAk",
    ".kAAAAAAAAAAAAk.", "..kkkkkkkkkkkk..", "...r.ro..or.r...", "..orrrorrorrro.."],
  enc_goblin: [".....kkkkkk......", "k..kkggggggkk..k.", "kgkggggggggggkgk.", ".kggkykggkykggk..",
    "..kggggGGggggk...", "..kggwkwwkwggk...", "...kkggggggkk....", "....kNNNNNNk.....", "...kgkNNNNkgkkkkk",
    "..kgk.kNNk.kkwwk.", "..kk..kNNk.kwkwk.", "....kNNkkNNkwwkk.", "....kNk..kNkkkkk.", "...kkk....kkk...."],
  // Calendar (game/calendar.py): seasonal goods, resolution, anniversary cake, festival stall.
  // The stall's awning is X with its edge Z: calendar.js paints them in the season's colours.
  spring_herbs: ["....p.....", "...pwp.g..", "..g.p.gGg.", ".gGg.gG.g.", "..gGgGg...", "...gGg....", "...rrr....", "...gGg....", "...gGg....", "....G....."],
  parasol: ["....YR....", "..YyyrrR..", ".YyyyrrrR.", "YyyyyrrrrR", "Y.Y.YR.R.R", "....N.....", "....N.....", "....N.....", "..N.N.....", "...N......"],
  harvest_basket: ["..y.r.y...", ".yrrrryy..", "yrrorrryy.", "NNNNNNNNNN", "NnNnNnNnNN", "NNnNnNnNnN", ".NnNnNnNN.", ".NNnNnNnN.", "..NNNNNN.."],
  hot_water_bottle: ["...AAAA...", "...AaaA...", "..RRRRRR..", ".RrrrrrrR.", "RrrwrrrrrR", "RrrrrrrrrR", "RrRRRRRrrR", "RrrrrrrrrR", "RrRRRRRrrR", "RrrrrrrrrR", ".RrrrrrrR.", "..RRRRRR.."],
  resolution: [".aaaaaaaa.", "awwwwwwwwa", ".awAAAAwa.", ".awwwwwwa.", ".awAAAwwa.", ".awwwwwwa.", ".awAAArra.", ".awwwrrRa.", "awwwwwrRwa", ".aaaaaaaa."],
  anniversary: ["....y.....", "....o.....", "....w.....", ".PPPPPPPP.", "PwpwpwpwpP", "PppppppppP", "PPPPPPPPPP", "PwwwwwwwwP", "PppppppppP", "PPPPPPPPPP"],
  stall: ["y.r.y.r.y.r.y.r.", ".ZZZZZZZZZZZZZZ.", "ZXwXwXwXwXwXwXwZ", "ZXwXwXwXwXwXwXwZ", ".ZZZZZZZZZZZZZZ.", ".Nn..........nN.", ".Nn..........nN.", ".Nn..........nN.", ".Nn..........nN.", "NNNNNNNNNNNNNNNN", "NnnnnnnnnnnnnnnN", "NNNNNNNNNNNNNNNN"],
};
// Made from the pictures above: the bowl with less and less in it, and the animal friend, the hero's body with a straw hat.
Object.entries({ bowl_2: ["............", "...nonnon..."], bowl_1: ["............", ".....nn....."], bowl_0: ["............", "............"] })
  .forEach(([name, top]) => { SPRITES[name] = [...top, ...SPRITES.bowl.slice(2)]; });
SPRITES.enc_friend = ["......YYYYYYYY......", ".....YyyyyyyyyY.....", ".....YrrrrrrrrY.....", "..YYYyyyyyyyyyyYYY..", ...SPRITES.hero.slice(4)];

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
  travellers: ["xxxx.", "xxxxx", "xxxx.", "..x..", "..x.."],      // signpost
  wheel_of_year: [".xxx.", "x.x.x", "xxxxx", "x.x.x", ".xxx."],   // wheel with spokes
  good_intentions: ["xxxx.", "x..x.", "x.xx.", "x..x.", ".xxxx"], // scroll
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
// darker: every tone one step darker (class "dim": a sad pet, a defeated raid boss, broken armor, a bowl the pet can't eat from now).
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
  const s = drawSprite(name, size, cssClass, colors);
  return `<img class="px ${cssClass}" src="${s.src}" width="${s.w}" height="${s.h}" alt="">`;
}

// Draws a picture once per color mix and keeps it: { src (a data: URL), w, h } in screen pixels.
function drawSprite(name, size, cssClass, colors) {
  const grid = SPRITES[name] || SPRITES.egg;
  const toneText = getComputedStyle(document.documentElement).getPropertyValue("--px-tones").trim();
  const tones = toneText.split(/\s+/);
  let palette = { ...COLORS, ...SPRITE_COLORS[name], ...colors };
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
  return _spriteCache[cacheKey];
}

// How a beaten boss goes: it flashes white twice, then it sinks into the ground, wobbling. Returns the pictures one
// after another, [name, ms], for the battle (battle-fx.js) and the stage (stage.js); made on first use.
const SINK_STEPS = 9;
function dyingPictures(name) {
  const grid = SPRITES[name], h = grid.length;
  if (!SPRITES[name + "_flash"]) {
    SPRITES[name + "_flash"] = grid.map((row) => row.replace(/[^.k]/g, "w"));
    for (let i = 1; i <= SINK_STEPS; i++) {
      const down = Math.round(h * i / SINK_STEPS);
      SPRITES[name + "_sink" + i] = grid.map((row, y) => {
        const from = y - down;   // every second pair of rows one pixel aside, the other way round in the next picture
        return from < 0 ? ".".repeat(row.length) : (Math.floor(from / 2) + i) % 2 ? "." + grid[from].slice(0, -1) : grid[from];
      });
    }
  }
  return [[name + "_flash", 90], [name, 90], [name + "_flash", 90],
    ...Array.from({ length: SINK_STEPS }, (_, i) => [name + "_sink" + (i + 1), 100])];
}
// The first boss drops an egg while it sinks: how high the egg is, in its own pixels, 80 ms each. It bounces once.
const EGG_FALL = [0, 5, 9, 11, 9, 5, 0, 2, 0], EGG_FALL_MS = 80;

// Small symbols inside texts and buttons, instead of emoji (at most 7×7, drawn 2 screen pixels per pixel).
// In the language files they are written {i:name}, see t() in i18n.js; in code: icon("fire").
// No black outline: on dark schemes it would vanish and change the shape. Each shape is edged
// in a darker shade of its own color instead (gold → Y, red → R, white → a, …).
const ICONS = {
  fire: ["...r...", "..rr...", "..ror.r", ".rooorr", "roooyor", "royyyor", ".rrrrr."],
  coin: ["..YYY..", ".YwyyY.", "YwyYyyY", "YyyYyyY", "YyyYyyY", ".YyyyY.", "..YYY.."],
  joker: ["aaaaa", "arrra", "awwra", "awwra", "arwra", "awrwa", "aaaaa"],
  trophy: ["YYYYYYY", "YywyyyY", ".YyyyY.", "..YyY..", "...Y...", "..YyY..", ".YYYYY."],
  skull: [".aaaaa.", "awwwwwa", "aAAwAAa", "awwAwwa", ".awwwa.", ".wawaw."],
  crown_s: ["Y..Y..Y", "YY.Y.YY", "YyYyYyY", "YyyryyY", "YyyyyyY", "YYYYYYY"],
  monster: ["a.....a", "aa...aa", ".rrrrr.", "rryryrr", "rrrrrrr", "rRwRwRr", ".RRRRR."],
  gift: [".rr.rr.", "..rrr..", "BBBrBBB", "BbbrbbB", "BbbrbbB", "BbbrbbB", "BBBrBBB"],
  sparkle: ["...Y...", "...y...", "..YyY..", "YyywyyY", "..YyY..", "...y...", "...Y..."],
  level_up: ["...G...", "..GgG..", ".GgggG.", "GggwggG", "GGgggGG", "..GgG..", "..GGG.."],
  target: [".RRRRR.", "RrrrrrR", "RrwwwrR", "RrwrwrR", "RrwwwrR", "RrrrrrR", ".RRRRR."],
  limit: [".rrrrr.", "rr...rr", "r.r...r", "r..r..r", "r...r.r", "rr...rr", ".rrrrr."],
  finish: ["nwAwAwA", "nAwAwAw", "nwAwAwA", "nAwAwAw", "n......", "n......", "n......"],
  milestone: ["nrrr...", "nrrrrrr", "nrrrrrR", "nRR.RRR", "n......", "n......", "n......"],
  crit: ["r..r..r", ".roror.", ".oyyyo.", "roywyor", ".oyyyo.", ".roror.", "r..r..r"],
  clock: [".YYYYY.", "YwwAwwY", "YwwAwwY", "YwwAAwY", "YwwwwwY", "YwwwwwY", ".YYYYY."],   // swallows a new daily not due today
  hourglass: ["nnnnnnn", ".a...a.", "..aya..", "...y...", "..aya..", ".ayyya.", "nnnnnnn"],
  repeat: ["..ggg..", ".g...g.", "g...ggg", ".G...g.", "GGG...G", ".G...G.", "..GGG.."],
  link: ["aaaa...", "a..aaaa", "a..a..a", "aaaa..a", "...aaaa"],
  calendar: [".A...A.", "rrrrrrr", "rrrrrrr", "awwwwwa", "awAwAwa", "awwwwwa", "aaaaaaa"],
  note: ["YYYYYY", "YyyyyY", "YYYYyY", "YyyyyY", "YYYyyY", "YyyyY.", "YYYY.."],
  pause: ["BBBBBBB", "BbbbbbB", "BbwbwbB", "BbwbwbB", "BbwbwbB", "BbbbbbB", "BBBBBBB"],
  swords: ["...w...", "..awa..", "..awa..", "..awa..", ".YYYYY.", "...n...", "...Y..."],
  shield: ["BBBBBBB", "BbbybbB", "BbbybbB", "ByyyyyB", "BbbybbB", ".BbybB.", "..BBB.."],
  sad: ["..aa...", ".awwaa.", "awwwwwa", "aaaaaaa", ".b.b.b.", "b.b.b.."],
  jester: ["Y..Y..Y", "P..R..G", "PP.R.GG", "PpPRGgG", ".pprgg.", "YYYYYYY"],
  paw: ["....o.o", "....ooo", ".....o.", ".......", "o.o....", "ooo....", ".o....."],
  egg: ["..aa..", ".awwa.", "awwAwa", "awwwwa", "aAwwwa", "awwwwa", ".aaaa."],
  heart_broken: [".rr.rr.", "rwr.rrr", "rr.rrrr", ".rr.rr.", "..r.r.."],
  party: ["r...b..", "..y...g", "b...r..", "...g..y", ".y...b.", "g..r...", "...b..r"],
  search: [".aaa...", "awbba..", "abbba..", "abbba..", ".aaan..", "....nn.", ".....nn"],
  flask: ["..aaa..", "..awa..", "..awa..", ".awwwa.", "aggggga", "agwggga", ".aaaaa."],
  trash: ["..aaa..", "aaaaaaa", ".aAaAa.", ".aAaAa.", ".aAaAa.", ".aaaaa."],
  bang: ["y", "y", "y", ".", "y"],   // the blinking "!" on the encounter banner
  moon_new: ["..aaa..", ".aAAAa.", "aAAAAAa", "aAAAAAa", "aAAAAAa", ".aAAAa.", "..aaa.."],   // calendar chips
  moon_full: ["..www..", ".wwwww.", "wwwawww", "wwwwwww", "wwwwaww", ".wwwww.", "..www.."],
  // Mood logbook (draft P1): the moon of "close day" and "how was
  // yesterday?", and one weather per level, 1 = thunderstorm … 6 = bright sun (no faces: no emojis).
  moon: ["...yyy.", "..yy...", ".yy....", ".yy....", ".yy....", "..yy...", "...yyy."],
  mood_1: [".........", "..ddd....", ".ddddddd.", "ddddddddd", "ddddddddd", ".ddydddd.", "...yy....", "....y....", "...y....."],
  mood_2: [".........", "..ccc....", ".ccccccc.", "ccccccccc", ".ccccccc.", ".........", ".b..b..b.", "..b..b...", ".b..b..b."],
  mood_3: [".........", ".........", "...ccc...", ".cccccc..", "cccccccc.", "ccccccccc", ".ccccccc.", ".........", "........."],
  mood_4: ["....yyy..", "...yyyyy.", "..cccyyyy", ".ccccccy.", "ccccccccc", "ccccccccc", ".ccccccc.", ".........", "........."],
  mood_5: [".........", "...yyy...", "..yyyyy..", ".yyyyyyy.", ".yyyyyyy.", ".yyyyyyy.", "..yyyyy..", "...yyy...", "........."],
  mood_6: ["y...y...y", ".y.....y.", "...yyy...", "..yyyyy..", "y.yyyyy.y", "..yyyyy..", "...yyy...", ".y.....y.", "y...y...y"],
  // Schonzeit and Schwungzeit (game/phases.py): one color, CSS paints it (jade or gold, dark on their tag).
  phase_rest: ["xxxxxxx", "xxxxxxx", "xxxxxxx", "xxxxxxx", ".xxxxx.", "..xxx..", "...x..."],
  phase_boost: ["....xx.", "...xx..", "..xx...", ".xxxxx.", "...xx..", "..xx...", ".xx...."],
  warning: ["...Y...", "..YyY..", "..YNY..", ".YyNyY.", ".YyyyY.", "YyyNyyY", "YYYYYYY"],
  robot: ["...r...", "...a...", "aaaaaaa", "awbwbwa", "awwwwwa", "awAAAwa", "aaaaaaa"],
  book: [".RRRRRR", "RrrrrrR", "RrYYYrR", "RrrrrrR", "RrrrrrR", "Rwwwwbw", ".RRRRbR"],
  ok: ["GGGGGGG", "GggggwG", "GgggwgG", "GwgwggG", "GgwgggG", "GgggggG", "GGGGGGG"],
  home: ["...R...", "..RrR..", ".RrrrR.", "RrrrrrR", ".awwwa.", ".awnwa.", ".aanaa."],
  globe: [".BBBBB.", "BbbggbB", "BggbggB", "BbgbbbB", "BbbbggB", "BbbbgbB", ".BBBBB."],
  question: [".rrrr..", "rr..rr.", "....rr.", "...rr..", "..rr...", ".......", "..rr..."],
  box: ["NNNNNNN", "NnnYnnN", "NNNYNNN", "NnnnnnN", "NnnnwwN", "NnnnnnN", "NNNNNNN"],
  people: [".aa....", ".aa.bb.", "aaa.bb.", "aaabbbb", "aaabbbb"],
  pencil: [".sYYYar", "NsyyyaR", ".sYYYar"],
  door: ["NNNNN", "NnnnN", "NnnnN", "NnnyN", "NnnnN", "NnnnN", "NNNNN"],
  key: [".YY....", "Y..YYYY", ".YY.Y.Y"],
  unlock: [".aaa.", "a...a", "a....", "YYYYY", "YyyyY", "YyNyY", "YYYYY"],
  gear: ["a.aaa.a", ".aaaaa.", "aaAAAaa", "aaA.Aaa", "aaAAAaa", ".aaaaa.", "a.aaa.a"],
  star: ["...Y...", "..YyY..", "YYYyYYY", "YyywyyY", ".YyyyY.", "YyYYYyY", "YY...YY"],
  // Plain signs: "x" is not a color. They are drawn as a mask and take the color of the text
  // around them (CSS currentColor), like the characters they replace.
  tick: ["......x", ".....xx", "x...xx.", "xx.xx..", ".xxx...", "..x...."],
  cross: ["xx...xx", ".xx.xx.", "..xxx..", ".xx.xx.", "xx...xx"],
  right: ["....x..", "....xx.", "xxxxxxx", "....xx.", "....x.."],
  left: ["..x....", ".xx....", "xxxxxxx", ".xx....", "..x...."],
  up: ["...x...", "..xxx..", ".xxxxx.", "...x...", "...x...", "...x..."],
  down: ["...x...", "...x...", "...x...", ".xxxxx.", "..xxx..", "...x..."],
  sort: [".x.....", "xxx..x.", ".x...x.", ".x...x.", ".x..xxx", ".....x."],
  end_day: ["...xxx.", "..xx...", ".xx....", ".xx....", ".xx....", "..xx...", "...xxx."],   // the moon again, in the scheme's own gold (readable on light schemes)
  grip: ["xx.xx", "xx.xx", ".....", "xx.xx", "xx.xx", ".....", "xx.xx", "xx.xx"],   // the handle to drag a list
  view: ["..xx.....", "xxxxxxxxx", "..xx.....", ".........", ".....xx..", "xxxxxxxxx", ".....xx.."],   // two sliders: how the quest page looks
  filter: ["xxxxxxx", ".xxxxx.", "..xxx..", "...x...", "...x..."],
  menu: ["xxxxxxx", ".......", "xxxxxxx", ".......", "xxxxxxx"],
  checkbox: ["xxxxxxx", "x.....x", "x.....x", "x.....x", "x.....x", "xxxxxxx"],
  checkbox_done: ["xxxxxxx", "x....xx", "x...x.x", "xx.x..x", "x.x...x", "xxxxxxx"],
  undo: [".x.....", "xxxxxx.", ".x....x", "......x", ".xxxxx."],
  edit: [".....x.", "....xxx", "...xxx.", "..xxx..", ".xxx...", "xx.....", "x.xxxxx"],
  quote: ["xx.xx", "xx.xx", ".x..x", "x..x."],
  collapse: ["...x", "..xx", ".xxx", "xxxx", ".xxx", "..xx", "...x"],
};
for (const [name, grid] of Object.entries(ICONS)) SPRITES["i:" + name] = grid;
// The weather of the mood logbook in the drafts' own tones: a warm grey cloud, a dark storm cloud, gold sun, blue rain.
const WEATHER_COLORS = { c: "#c99a98", d: "#7a6264", y: "#ffc53d", b: "#6fb7ff" };
for (const name of ["moon", "mood_1", "mood_2", "mood_3", "mood_4", "mood_5", "mood_6"]) SPRITE_COLORS["i:" + name] = WEATHER_COLORS;

// An icon as HTML ("" for an unknown name). Decoration only: the text next to it says the same.
function icon(name, size = 2) {
  const grid = ICONS[name];
  if (!grid) return "";
  if (!grid.join("").includes("x")) return sprite("i:" + name, size, "icon");
  const s = drawSprite("i:" + name, size, "", { x: "#ffffff" });   // only the shape counts, CSS paints it
  return `<i class="px icon glyph" style="width:${s.w}px;height:${s.h}px;--glyph:url(${s.src})" aria-hidden="true"></i>`;
}
