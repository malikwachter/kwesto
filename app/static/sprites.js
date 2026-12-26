// Pixel images as text. Every letter is one pixel, the colors are in COLORS.
// "." is transparent. The pets and the bosses are in creatures.js.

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
// No picture has a black frame: its edge is a darker tone of the part next to it. In a list of colors, a value of one
// letter means just that: { o: "#f08a3c", 1: "o" } makes "1" the edge of the part "o".
const withEdges = (colors) => Object.fromEntries(Object.entries(colors)
  .map(([char, color]) => [char, color.length === 1 ? edgeTone(colors[color] || COLORS[color]) : color]));
// Pictures drawn with the letters of COLORS: for them only the edges.
const EDGE_COLORS = withEdges({ 0: "r", 1: "G", 2: "g", 3: "b", 4: "N", 5: "A", 6: "n", 7: "a", 8: "Y", 9: "p", v: "y", x: "s", z: "w" });
const EGG_COLORS = withEdges({ g: "#4cc46a", W: "#cfc0b4", w: "#f6efe4", 1: "k", 2: "g", 3: "W", 4: "w" });
// Items: every material has its own colors, so a crystal blade doesn't look like a wooden sword.
const ITEM_COLORS = {
  potion: { c: "#d5dbe8", n: "#a06c45", R: "#a8321f", w: "#f4f4f8", 1: "n", 2: "R", 3: "c", 4: "r" },
  hammer: { A: "#6d758a", a: "#a4adbf", N: "#6b452a", n: "#a06c45", w: "#f4f4f8", Y: "#c08e2a", 1: "N", 2: "A",
    3: "n", 4: "a", 5: "Y", 6: "w", 7: "y" },
  half_shield: { A: "#6d758a", a: "#a4adbf", b: "#4f8fcb", l: "#b9dcf4", 1: "a", 2: "l" },
  jester: { P: "#5f4596", p: "#8d6cc9", q: "#f0a08a", R: "#a8321f", Y: "#c08e2a", 1: "p", 2: "Y", 3: "r", 4: "q",
    5: "s", 6: "y" },
  bowl: { l: "#f58a72", n: "#b8814f", o: "#8a5a34", R: "#a8321f", w: "#f4f4f8", 1: "o", 2: "R", 3: "n", 4: "r",
    5: "l" },
  hourglass: { l: "#b9dcf4", N: "#6b452a", n: "#a06c45", Y: "#c08e2a", 1: "N", 2: "n", 3: "l" },
  glasses: { b: "#4f8fcb", l: "#b9dcf4", R: "#a8321f", 1: "R", 2: "r" },
  joker: { c: "#d5dbe8", w: "#f4f4f8", 1: "c", 2: "w" },
  wooden_sword: { l: "#dba878", m: "#b9804f", N: "#6b452a", n: "#a06c45", y: "#8a5a34", 1: "N", 2: "y", 3: "n",
    4: "m" },
  iron_sword: { A: "#6d758a", a: "#a4adbf", l: "#eef1f7", N: "#6b452a", n: "#a06c45", Y: "#c08e2a", 1: "N", 2: "A",
    3: "n", 4: "a", 5: "Y", 6: "y" },
  crystal_blade: { l: "#e2fbff", M: "#3a93b8", m: "#6fd6e8", N: "#4e3b7a", n: "#7a5fb0", y: "#b9a3e3", 1: "M",
    2: "N", 3: "m", 4: "n", 5: "y" },
  leather_cap: { l: "#c99468", M: "#7a4e30", n: "#a06c45", T: "#b98a4a", t: "#d9a865", 1: "M", 2: "n", 3: "T",
    4: "t" },
  iron_helmet: { A: "#6d758a", a: "#a4adbf", l: "#eef1f7", T: "#5d6478", t: "#7c86a0", 1: "T", 2: "A", 3: "t",
    4: "a" },
  dragon_helmet: { c: "#f0dcb0", l: "#f58a6a", M: "#9c2a1a", m: "#d8472f", Y: "#c08e2a", 1: "M", 2: "Y", 3: "m",
    4: "c", 5: "y" },
  leather_vest: { l: "#c99468", M: "#7a4e30", n: "#a06c45", T: "#4a2f1d", t: "#5a3a24", 1: "T", 2: "t", 3: "M",
    4: "n" },
  chainmail: { M: "#7c86a0", m: "#b4bccd", N: "#6b452a", t: "#8a5a34", 1: "N", 2: "M", 3: "t", 4: "m" },
  mithril_armor: { l: "#e2fbff", M: "#3a93b8", m: "#6fd6e8", T: "#5a4590", 1: "M", 2: "T", 3: "m", 4: "P" },
  cloth_shoes: { l: "#86cf9a", M: "#357a4c", m: "#4f9e6a", S: "#d9c3a0", y: "#e6f0dc", 1: "M", 2: "m", 3: "l",
    4: "S" },
  iron_boots: { A: "#6d758a", a: "#a4adbf", l: "#eef1f7", S: "#5d6478", t: "#7c86a0", 1: "S", 2: "A", 3: "t",
    4: "a" },
  wind_boots: { l: "#d8f7ff", M: "#3a93b8", m: "#5fc4d8", S: "#e8f4f8", w: "#f4f4f8", 1: "M", 2: "m", 3: "S",
    4: "w", 5: "y" },
  duck: { o: "#e07f3a", Y: "#c08e2a", 1: "Y", 2: "o", 3: "y" },
  plant: { G: "#2a8d55", g: "#3fbf74", O: "#b35c25", o: "#e07f3a", 1: "G", 2: "g", 3: "O", 4: "o" },
  cat_statue: { A: "#6d758a", a: "#a4adbf", l: "#d5dbe8", P: "#8a5a3b", q: "#5a3a24", 1: "k", 2: "q", 3: "P",
    4: "a", 5: "l" },
  crown: { b: "#4f8fcb", Y: "#c08e2a", 1: "Y", 2: "y" },
};
const SPRITE_COLORS = {
  hero: HERO_COLORS,
  ...Object.fromEntries(Object.entries(ITEM_COLORS).map(([k, colors]) => [k, withEdges(colors)])),
  ...Object.fromEntries(["enc_fairy", "enc_spring", "enc_kobold", "enc_playmate", "enc_dig", "enc_map", "enc_bounty",
    "enc_star", "enc_letter", "enc_cauldron", "enc_goblin", "raid_fort", "dummy", "scroll", "chart", "gear", "clipboard"]
    .map((k) => [k, EDGE_COLORS])),
  ...Object.fromEntries(["egg", "egg_crack", "egg_open", "shell_top", "shell_low"].map((k) => [k, EGG_COLORS])),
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
  // The training dummy of the practice fight (battle.js, game/practice.py): a straw sack with a target on a wooden cross.
  dummy: [
    "....vvvvvv....", "...vyyyyyyv...", "...vyNyyNyv...", "...vyyyyyyv...", "....vyYYyv....", "66666kkkk66666",
    "6nnnnnnnnnnnn6", "6666yyyyyy6666", "...vyrrrryv...", "...vyrwwryv...", "...vyrwwryv...", "...vyrrrryv...",
    "...vyyyyyyv...", "....vvNNvv....", "......Nn......", "......Nn......", "....44NN44....", "...4NNNNNN4...",
  ],
  egg: [
    ".....444444.....", "....4wwwwww4....", "...4wwwwwwww4...", "..4wwwwwwwwww4..", "..4wggwwwwggw4..",
    ".4wwggwwwwggww4.", ".4wwwwwwwwwwww4.", "4wwwwwwwwwwwwww4", "4wwwwwggggwwwww4", "4wwwwwggggwwwww4",
    "4wggwwwwwwwwggw4", "4wggwwwwwwwwggw4", "3WwwwwwwwwwwwwW3", ".3WWwwwwwwwwWW3.", "..3WWWWWWWWWW3..",
    "...3333333333...",
  ],
  // Stands for the pet that is still to come (petCard in hero.js)
  paw: [
    "...oo..oo...", "..ooo..ooo..", "..ooo..ooo..", "oo.o....o.oo", "ooo.oooo.ooo", ".oooooooooo.", "..oooooooo..",
    ".oooooooooo.", ".oooooooooo.", "..ooo..ooo..",
  ],
  // The first pet hatches (hatch.js): two cracks, then the two halves
  egg_crack: [
    ".....444444.....", "....4wwwwww4....", "...4wwwwwwww4...", "..4wwwwwwwwww4..", "..4wggwwwwggw4..",
    ".4wwggwwwwggww4.", ".4wwwwwwkwwwww4.", "4wwwwkwkwkwwwww4", "4wwwwwkgggkwwww4", "4wwwwwggggwwwww4",
    "4wggwwwwwwwwggw4", "4wggwwwwwwwwggw4", "3WwwwwwwwwwwwwW3", ".3WWwwwwwwwwWW3.", "..3WWWWWWWWWW3..",
    "...3333333333...",
  ],
  egg_open: [
    ".....444444.....", "....4wwwwww4....", "...4wwwwwwww4...", "..4wwwwwwwwww4..", "..4wggwwwwggw4..",
    ".4wwggwkwwggww4.", ".1wwkwwwkwwwkw4.", "1kwkwkwkwkwkwkw4", "4wkwwwkgggkwwwk1", "4wwwwwggkgwwwww4",
    "4wggwwwwwwwwggw4", "4wggwwwwwwwwggw4", "3WwwwwwwwwwwwwW3", ".3WWwwwwwwwwWW3.", "..3WWWWWWWWWW3..",
    "...3333333333...",
  ],
  shell_top: [
    ".....444444.....", "....4wwwwww4....", "...4wwwwwwww4...", "..4wwwwwwwwww4..", "..4wggwwwwggw4..",
    ".4wwggwwwwggww4.", ".4wwwwwwwwwwww4.", "4www4www4www4ww4", ".4w4.2g2.4w4.4w4", "..4...2...4...4.",
  ],
  shell_low: [
    "....4...4...4...", ".4.4w4.2w2.4w4..", "4w4www2ggg4www4.", "4wwwwwggggwwwww4", "4wggwwwwwwwwggw4",
    "4wggwwwwwwwwggw4", "3WwwwwwwwwwwwwW3", ".3WWwwwwwwwwWW3.", "..3WWWWWWWWWW3..", "...3333333333...",
  ],
  // The stage on the quest page (stage.js): sky, what grows in which season, what a boss leaves lying around
  st_sun: ["...oo...", ".oyyyyo.", ".yyyyyy.", "oyywyyyo", "oyyyyyyo", ".yyyyyy.", ".oyyyyo.", "...oo..."],
  st_raincloud: ["...aaa....", "..aAAAaa..", ".aAAAAAAa.", "aAAAAAAAAa", ".aaaaaaaa.", "..b..b..b.", ".b..b..b.."],
  st_cloud: ["...aaa....", "..awwaaa..", ".awwaaaaa.", "aaaaaaaaaa", ".AAAAAAAA."],
  st_flag: ["ayyyy.", "ayyyyy", "ayNyyy", "ayyyy.", "ay....", "a.....", "a.....", "a.....", "a....."],
  // What stands on the way in the journey on the statistics page (journey.js); a level's number goes onto the sign
  jr_sign: ["111111111", "1nnnnnnn1", "1nnnnnnn1", "1nnnnnnn1", "1nnnnnnn1", "1nnnnnnn1", "111111111", "...1N1...", "...1N1...", "...1N1..."],
  jr_pole: ["...1......", ".w.1.w....", "1111111...", "...n.b....", "...n..b...", "...n..b...", "...n...b..", "...n...b..", "...n....b.",
    "...n....bb", "...n......", "..1n1....."],   // an outage of three days or more: a pole whose wire hangs loose
  // The window after an outage (outage.js): the server with its three lamps (L, colored there), its socket, the plug, a spark
  srv: ["kkkkkkkkkkkkkk", "kaaaaaaaaaaaak", "kaAAAAAAAALaak", "kaaaaaaaaaaaak", "kkkkkkkkkkkkkk", "kaaaaaaaaaaaak", "kaAAAAAAAALaak",
    "kaaaaaaaaaaaak", "kkkkkkkkkkkkkk", "kaaaaaaaaaaaak", "kaAAAAAAAALaak", "kaaaaaaaaaaaak", "kkkkkkkkkkkkkk", ".kk........kk."],
  srv_socket: ["kkkkk", "kwwwk", "kwkwk", "kwwwk", "kwkwk", "kwwwk", "kkkkk"],
  srv_plug: ["....kkkk...", "...kAAAAk..", "nnnkAAAAwww", "nnnkAAAAk..", "...kAAAAwww", "....kkkk..."],
  srv_spark: ["..y..", "y.w.y", ".www.", "y.w.y", "..y.."],
  // The nightly copy (server.js): the disk, whole and broken in two, and its box in two layers with a lamp (L, colored there)
  disk: ["kkkkkkkkkk.", "kbaaaAabbbk", "kbaaaAabbbk", "kbaaaaabbbk", "kbbbbbbbbbk", "kbwwwwwwwbk", "kbwAAAAAwbk", "kbwwwwwwwbk", "kbwAAAwwwbk",
    "kbwwwwwwwbk", "kkkkkkkkkkk"],
  disk_left: ["kkkkk...", "kbaaaA..", "kbaaa...", "kbaa....", "kbbbb...", "kbwwww..", "kbwAAAA.", "kbwwww..", "kbwAA...", "kbwwww..", "kkkkk..."],
  disk_right: ["..kkkkk.", "...abbbk", "..Aabbbk", ".aaabbbk", "..bbbbbk", "...wwwbk", "....Awbk", "...wwwbk", "..Awwwbk", "...wwwbk", "..kkkkkk"],
  disk_box_back: ["kkkkkkkkkkkkkkkkkkk", "kNNNNNNNNNNNNNNNNNk"],
  disk_box: ["kkkkkkkkkkkkkkkkkkk", "knnnnnnnnnnnnnnnnnk", "knnnnnnnnnnnnnLLnnk", "knnwwwwwwwnnnnLLnnk", "knnwAAAAwwnnnnnnnnk", "knnwwwwwwwnnnnnnnnk",
    "knnnnnnnnnnnnnnnnnk", "kNNNNNNNNNNNNNNNNNk", "kkkkkkkkkkkkkkkkkkk"],
  jr_tent: ["....1....", "...1o1...", "..1owo1..", ".1owNwo1.", "1owNNNwo1", "111111111"],
  jr_grave: ["..111..", ".1waa1.", ".1w1a1.", ".1waa1.", ".1waa1.", ".1waa1.", "1111111"],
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
    "....11....", "...1nn1...", "...3cc3...", "...3cc3...", "..3crrc2..", ".4crrrrR2.", "4rwwrrrrR2", "4rwrrrrrR2",
    "4rrrrrrRR2", ".4rrrRRR2.", "..444222..",
  ],
  hammer: [
    ".64444442.", "6waaaaaaA2", "4aaaaaaAA2", "4aaaaaaAA2", "2AAAAAAAA2", ".223nN122.", "...3nN1...", "...7yY5...",
    "...3nN1...", "...3nN1...", "...3nN1...", "....31....",
  ],
  half_shield: [
    ".22221111.", "2llllaaaa1", "2lbbbAAAa1", "2lbbyAAAa1", "2lbyyAAAa1", "2lbbyAAAa1", "2lbbbAAAa1", ".2lbbAAa1.",
    "..2lbAa1..", "...2la1...", "....21....",
  ],
  jester: [
    ".....33..11.....", "...33rr31pp11...", "..3rrrrrppppp1..", ".3rrRRrrppPPpp1.", ".6rR3rrrppp1Pp6.",
    "6yy6rrrrpppp1yy6", "6yY2yyyyyyyy6yY2", ".625ssssssss562.", "...5sksssskss5..", "...5sksssskss5..",
    "...4qskkkksq4...", "...5sskrrkss5...", "....5sskkss5....", "...6yrrppyyp1...", "....63311661....",
  ],
  // The pet's food. It gets emptier while the pet eats (stage.js): bowl_2, bowl_1, bowl_0, below
  bowl: [
    ".....3313.....", "...31nnon13...", "..3nonnnnon3..", ".3nnnnonnnnn3.", ".5llllllllll5.", ".4rrwrrrrwrr4.",
    ".4rrwwwwwwrr4.", "4rrrwrrrrwrrr4", "2RRRRRRRRRRRR2", ".222222222222.",
  ],
  hourglass: [
    ".22222222.", "2nnnnnnnn2", ".3llllll3.", ".3lyyyyl3.", ".3lyyyyl3.", "..3lyyl3..", "...3yY3...", "..3llyl3..",
    ".3llyyll3.", ".3lyyyyl3.", ".2yyyyYY1.", "2nnnnnnnN1", ".22222221.",
  ],
  glasses: [".2222..2222.", "2rrrr22rrrr2", "2rlbrrrrlbr2", "2rbbr22rbbR1", "2rrRR12rrRR1", ".2211..2211."],
  clipboard: [
    "...vvvv...", "666vyyv666", "6nnkkkknn6", "6nwwwwwwn6", "6nwgwAAwn6", "6nwwwwwwn6", "6nwgwAAwn6", "6nwwwwwwn6",
    "6nwAwAAwn6", "6nwwwwwwn6", "6nnnnnnnn6", "6666666666",
  ],
  joker: [
    ".2222221.", "2wwwwwwc1", "2wrwwwwc1", "2wwwywwc1", "2wwyryww2", "2wyrrryc1", "2wwyrywc1", "2wwwywwc1",
    "2wwwwwrc1", "1ccccccc1", ".1111111.",
  ],
  wooden_sword: [
    ".........44.", "........4mm4", ".......4mlm4", "......4mly2.", ".....4mly2..", ".22.4mly2...", "2yy2mly2....",
    ".2yymy2.....", "..2yNy2.....", ".3nn1Ny2....", "3nN1.12.....", ".31.........",
  ],
  iron_sword: [
    ".........44.", "........4aa4", ".......4ala4", "......4alA2.", ".....4alA2..", ".66.4alA2...", "6yy6alA2....",
    ".6yyaA2.....", "..6yYy6.....", ".3nn5Yy6....", "3nN1.56.....", ".31.........",
  ],
  crystal_blade: [
    ".........33.", "........3mm3", ".......3mlm3", "......3mlM1.", ".....3mlM1..", ".55.3mlM1...", "5yy5mlM1....",
    ".5yymM1.....", "..5yny5.....", ".4nn4ny5....", "4nN2.45.....", ".42.........",
  ],
  leather_cap: [
    "...2222...", "..2nnnn1..", ".2nlnnnM1.", "2nlnnnnnM1", "2nnnnnnMM1", "4tttttttT3", "2nM1441MM1", "2nM1..1MM1",
    ".21....11.",
  ],
  iron_helmet: [
    "...4444...", "..4aaaa2..", ".4alaaaA2.", "4alaaaaaA2", "4aaaaaaAA2", "3tttttttt3", "4aaatTAAA2", "4aa4tT2AA2",
    "4aA2312AA2", ".42....22.",
  ],
  dragon_helmet: [
    ".4......4.", "4c4....4c4", "4cc3333cc4", ".43mmmm14.", ".3mlmmmM1.", "3mlmmmmmM1", "3mmmmmmMM1", "5yyyyyyyy5",
    "3mmmyYMMM1", "3mm3yY1MM1", "3mM1521MM1", ".31....11.",
  ],
  leather_vest: [
    ".44....44.", "4nn4..4nn4", "4nln44nnM3", "4nlnnnnnM3", "4nnnnnnnM3", ".4nlnnnM3.", ".4nnnnnM3.", ".2tttyTT1.",
    ".4nnnnMM3.", ".4nnnMMM3.", "..444333..",
  ],
  chainmail: [
    ".44....44.", "4mm4..4mm4", "4mMm42mMm4", "2MmMmMmMm4", "4mMmMmMmM2", ".4mMmMmM2.", ".2MmMmMm4.", ".3tttyNN1.",
    ".4mMmMmM2.", ".2MmMmMm4.", "..242424..",
  ],
  mithril_armor: [
    ".33....33.", "3mm3..3mm3", "3mlm33mmM1", "3mlmmmmmM1", "3mmmmmmmM1", ".3mlmmmM1.", ".3mmmmmM1.", ".4PPPyTT2.",
    ".3mmmmMM1.", ".3mmmMMM1.", "..333111..",
  ],
  cloth_shoes: [
    ".2321....", "2mlmM22..", "2mlmmmm1.", "2mymymmM1", "4SSSSSSS4", ".4444444.",
  ],
  iron_boots: [
    ".3333....", "3tttt3...", "4alaA2...", "4alaA2...", "4alaA44..", "4alaaaa2.", "4aaaaaaA2", "1SSSSSSS1",
    ".1111111.",
  ],
  wind_boots: [
    ".4..5555....", "4w45yyyy5...", "4ww4mlmM1...", ".4wwmlmM1...", "..4wmlmM22..", "...2mlmmmm1.", "...2mmmmmmM1",
    "...3SSSSSSS3", "....3333333.",
  ],
  duck: [
    "...333....", "..3yyy3...", ".3yyyyy2..", ".3yykyoo2.", ".3yyyyooo2", ".33yyy332.", "3y3yyyyy3.", "3yyyYYYyy3",
    "3yyyyYyyY1", ".3yyyyyYY1", "..1YYYYY1.", "...11111..",
  ],
  plant: [
    "...2..22..", "..2g22gg2.", ".2gGg2gGg2", "..2gGgG12.", ".2ggGgg2..", "2gG1GgGg2.", ".244Gg43..", ".4oooooO3.",
    ".3OOOOOO3.", "..4oooO3..", "..4oooO3..", "...4443...",
  ],
  cat_statue: [
    "..4........4..", ".4a4......4a4.", ".4aa444444aa4.", ".4aaaaaaaaaa4.", ".4aaaaaaaaaa4.", ".1kkkkaakkkk1.",
    ".4akyaaaayka4.", ".4aaaaAAaaaa4.", "..4aaakkaaa4..", "..5aaaaaaaa5..", ".5laaaaaaaal5.", ".5laaaAAaaal5.",
    ".5laaaAAaaal5.", ".3AaaakkaaaA3.", "3PPPPPPPPPPPP3", "2qqqqqqqqqqqq2", ".222222222222.",
  ],
  crown: [
    ".2...2...2.", "2y2.2y2.2y2", "2yy2yyy2yy2", "2yyyyyyyyy2", "2ybyyryyby2", "2yyyyyyyyy2", "1YYYYYYYYY1",
    ".111111111.",
  ],
  // For a beaten boss, in the metal of MEDALS below: b/l and B/D = the two halves of the ribbon, O = the skull
  medal: [
    ".11111.....22222.", "1bblbb1...2BBDBB2", "1bblbb1...2BBDBB2", ".1bblbb1.2BBDBB2.", ".1bblbb1.2BBDBB2.",
    "..1bblbb1BBDBB2..", "...1bblbbBDBB2...", "...1bblbbBDBB2...", "....1bblbbBB2....", ".....1bblbb2.....",
    ".....33YYY33.....", "....3YYYYYYY3....", "...3YwwyyyyYY3...", "..3YwwyyyyyyYY3..", "..3YwyyOOOyyyY3..",
    ".3YYyyOOOOOyyYY3.", ".3YYyyOyOyOyyYY3.", ".3YYyyOOOOOyyYY3.", "..3YyyyOyOyyyY3..", "..3YYyyyyyyyYY3..",
    "...3YYyyyyyYY3...", "....3YYYYYYY3....", ".....33YYY33.....", ".......333.......",
  ],
  // A project's raid boss: a living fortress, stormed task by task (only a picture, see raid_hp in game/projects.py)
  raid_fort: [
    ".666..6666..666.", ".6n6..6nn6..6n6.", ".6n6666nn6666n6.", ".6nnnnnnnnnnnn6.", ".6nNnnnnnnnnNn6.",
    ".6nnkkknnkkknn6.", ".6nnkyknnkyknn6.", ".6nnnnnnnnnnnn6.", ".6nnkwkwwkwknn6.", ".6nnkkkkkkkknn6.",
    ".6nnnnnnnnnnnn6.", ".4NnnnnnnnnnnN4.", ".4NNnnnnnnnnNN4.", "44NNNNNNNNNNNN44", "4444444444444444",
  ],
  // Symbol rows instead of bars (⚙ Display → Bars): a heart per 10 % life, a gem per 10 % XP.
  // Same size and build: R = edge, w = shine, r = fill. core.js colors them like the scheme.
  heart: [".RR.RR.", "RwrRrrR", "RrrrrrR", ".RrrrR.", "..RrR..", "...R..."],
  gem: ["..RRR..", ".RwrrR.", "RwrrrrR", ".RrrrR.", "..RrR..", "...R..."],
  // Tab icons that are not items (the tabs use iron_sword, iron_helmet and potion as well)
  scroll: [
    ".66666666.", "6nnnnnnnn6", ".6wwwwww6.", ".zwaaaawz.", ".zwwwwwwz.", ".zwaaawwz.", ".zwwwwwwz.", ".6waaaaw6.",
    "6nnnnnnnn6", ".66666666.",
  ],
  chart: [
    "........222", "........2g2", "....vvv.2g2", "....vyv.2g2", "000.vyv.2g2", "0r0.vyv.2g2", "0r0.vyv.2g2",
    "0r0.vyv.2g2", "0000vvv2222",
  ],
  gear: [
    "....777....", ".77.7a7.77.", ".7a7aaa7a7.", "..7aaaaa7..", "77aakkkaa77", "7aaak.kaaa7", "77aakkkaa77",
    "..7aaaaa7..", ".7a7aaa7a7.", ".77.7a7.77.", "....777....",
  ],
  // Random encounters (game/encounters.py, ENCOUNTERS in app/items.py). People stand on the hero's body;
  // their edges are letters too (ENC_PEOPLE_COLORS), so a rolled skin tone recolors face and edge alike.
  enc_fairy: [
    "......vvvv......", ".99..vyyyyv..99.", "9pp9vyyyyyyv9pp9", "9pwpksksskskpwp9", "9pppkssrrsskppp9",
    ".9ppkksssskkpp9.", "..99zwwwwwwz99..", "....zwpwwpwz....", "...xswwwwwwsx...", "..yvzwwwwwwkz...",
    "..n.zwwwwwwwwz..", ".n..9pppppppp9..", "....9999999999..", "......xs..sx....", "......xx..xx....",
  ],
  enc_spring: [
    "......33.......", ".....3bb3......", "....3bwbb3.....", "..w..3bb3..w...", ".wbw.3bb3.wbw..", "..w.33bb33..w..",
    ".77kbbbbbbkk7..", "7aabbwbbbbwbaa7", "7aAbbbbwbbbbAa7", "7aaAbbbbbbbAaa7", "5AaaaaaaaaaaaA5", "7aAaaAaaaAaaAa7",
    ".5AAAAAAAAAAA5.", "..55555555555..",
  ],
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
  enc_kobold: [
    "....0........", "...0r0.......", "..0rrr0......", ".0rrrrr0.....", "0rrrrrrr0....", "0kkkkkkk0....",
    "xsksssksx....", "xsssosssx....", "zwwwwwwwz....", ".zwwwwwz..vv.", "2gkwwwkg2vyyv", "2ggkwkggsvyyv",
    "2ggggggg2.vv.", ".2gggggg2....", ".4NN22NN4....", "4444..4444...",
  ],
  enc_librarian: ["......22......", ".....2NN2.....", "...22kkkk22...", "..2NNNNNNNN2..", ".2NNNNNNNNNN2.",
    ".2NNNNNNNNNN2.", ".5akkaaaakka5.", ".tskwsssskwst.", ".uSssssssssSu.", ".tsssskksssst.", "..uSssssssSu..",
    "...ukSSSSku...", "..0kPPPPPPk0..", ".0PPPPPPPPPP0.", ".0PPPPPPPPPP0.", "0PkPPPPPPPPkP0", "0PkPPPPPPPPkP0",
    "0PkkkkkkkkkkP0", "tskbwbbbbwbkst", "ttkbbbbbbbbktt", "..9kkkkkkkk9..", "...3LLkkLL3...", "...3LLkkLL3...",
    "..4FFFkkFFF4..", "..4444444444.."],
  enc_playmate: [
    "..zz.....zz.....", ".zwwz...zwwz....", ".zwp9...zwp9....", ".zwp9...zwp9....", ".zwwzzzzzwwz....",
    "zwwwwwwwwwwwz...", "zwwkwwwwkwwwz...", "zwwwwppwwwwwz..z", "zwwwwwwwwwwwz.zw", ".zwwwwwwwwwwzzwz",
    ".zwwwwwwwwwwwwz.", ".zwwwzwwwwzwwz..", ".zzzz.zzzz.zzz..",
  ],
  enc_dig: [
    "..w..........w..", ".....vvvvv......", "....vyyyyyv.....", "....vyYyyyv.....", "....vyYyyyv..w..",
    ".....v8vvv......", "................", "......4444......", "....44NNNN44....", "...4NNnNNnNN4...",
    "..4NNNNNNNNNN4..", ".4NnNNNNNnNNNN4.", "4NNNNNNnNNNNNNN4", "4444444444444444",
  ],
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
  enc_map: [
    "xxxxxxxxxxxx44", "xsssssssssssN4", "xsYYsssssssssx", "xssYssssrsrssx", "xsssYssssrsssx", "xssssYssrsrssx",
    "xsssssYssssssx", "xssssYsssssssx", "xsssYssssssssx", "xssYsssssgsgsx", "xsYsssssgGgGsx", "xsssssssssssN4",
    "xxxxxxxxxxxx44",
  ],
  enc_bounty: [
    "xxxxxxxxxxxx", "xssssssssssx", "xsYYYYYYYYsx", "xssssssssssx", "xssskkkksssx", "xsskNNNNkssx", "xsskNkkNkssx",
    "xsskNNNNkssx", "xssskkkksssx", "xssssssssssx", "xssyyyyyyssx", "xssssssssssx", "xxxxxnnxxxxx", "....6nn6....",
    "....6nn6....", "...666666...",
  ],
  enc_bard: ["............8w8", "...........8ww8", "..00000000.8w8.", ".0PPPPPPPP0....", "0PPPPPPPPPPP0..",
    ".VooooooooooV..", ".VoRooooooRoV..", ".VokksssskkoV..", ".tskwsssskwst..", ".uSssssssssSu..", ".tsssskksssst..",
    "..uSssssssSu...", "...ukSSSSku....", "..XkggggggkX...", ".XggggggggggX..", ".XgGggggggGgX..", "XgkggggggggkgX.",
    "XgkGggggggGkgX.", "XgkGGGGGGGGkgX.", "tskyyyyyyyykst.", "ttXggggggggXtt.", "...zGGGGGGz....", "...3LLkkLL3....",
    "...3LLkkLL3....", "..4FFFkkFFF4...", "..4444444444..."],
  enc_star: [
    ".........v...", "........vyv..", "......vvyyyvv", "......vyyyyyv", ".......vyyyv.", ".......vyvyv.",
    ".....Y.vv.vv.", "....YY.......", "...Yo........", "..Yo.........", ".Yo..........", "Y............",
  ],
  enc_letter: [
    "777zzzzzzzz777", "7aawwwwwwwwaa7", "zwwaawwwwaawwz", "zwwwwakkawwwwz", "zwwwwkrrkwwwwz", "zwwwkrRrrkwwwz",
    "zwwwwkrrkwwwwz", "zwwwwwkkwwwwwz", "zwwwwwwwwwwwwz", "5AAAAAAAAAAAA5", "55555555555555",
  ],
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
  enc_cauldron: [
    "....p...p.......", ".....p.p..p.....", "...p..p..p......", "..522122221225..", ".5AggGggggGggA5.",
    "55kkkkkkkkkkkk55", ".5AAAAAAAAAAAA5.", "5AAaAAAAAAAAAAA5", "5AaAAAAAAAAAAAA5", "5AAAAAAAAAAAAAA5",
    ".5AAAAAAAAAAAA5.", "..55kkkkkkkk55..", "...r.ro..or.r...", "..orrrorrorrro..",
  ],
  enc_goblin: [
    ".....222222......", "2..22gggggg22..2.", "2g2gggggggggg2g2.", ".2ggkykggkykgg2..", "..2ggggGGgggg2...",
    "..2ggwkwwkwgg2...", "...22gggggg22....", "....2NNNNNN2.....", "...2gkNNNNkg2zzzz", "..2gk.kNNk.kkwwz.",
    "..22..kNNk.kwkwz.", "....4NN44NNkwwkz.", "....4N4..4Nkzzzz.", "...444....44z....",
  ],
  // The calendar feed's link is ready (settings.js): a calendar page (the ring around one
  // of its days is CSS: .cal-ready .ring).
  calendar_page: [
    "..A.......A..",
    ".rrrrrrrrrrr.",
    "rrrArrrrrArrr",
    "rrrrrrrrrrrrr",
    "RRRRRRRRRRRRR",
    "wwwwwwwwwwwww",
    "wAAwAAwAAwAAw",
    "wwwwwwwwwwwww",
    "wAAwAAwAAwAAw",
    "wwwwwwwwwwwww",
    "wAAwAAwAAwAAw",
    "wwwwwwwwwwwww",
    "aaaaaaaaaaaaa",
  ],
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
Object.entries({ bowl_2: ["..............", "....33133.....", "...3nnonn33...", "..5nnnnonnn5.."],
  bowl_1: ["..............", "..............", "....331333....", "..55nnonnn55.."],
  bowl_0: ["..............", "..............", "..............", "..5555555555.."] })
  .forEach(([name, top]) => {
    SPRITES[name] = [...top, ...SPRITES.bowl.slice(4)];
    SPRITE_COLORS[name] = SPRITE_COLORS.bowl;
  });
SPRITES.enc_friend = ["......YYYYYYYY......", ".....YyyyyyyyyY.....", ".....YrrrrrrrrY.....", "..YYYyyyyyyyyyyYYY..", ...SPRITES.hero.slice(4)];
// The hero asleep, for the Lucky Day (lucky.js): the head from the side in the hero's own letters, so skin and hair can
// change later; the rest is under the blanket. 1–3 linen, 5–7 blanket, 8 its stripe, n N 4 wood. In bed_up it breathes in.
SPRITES.bed = [
  "4444.....tt..........................", "4nn4.iiitsst.........................",
  "4444ihhhksssttt......................", "4n4ihhhhksssSst7777777.......777.....",
  "4n4ihhhhsssss772555555777...75557....", "4n4ihhhuuhss711255555555577755557....",
  "4n4ihHhuSuhs7112555556555555556557444", "4n4iHHhhuhhS7112555655555555655557nn4",
  "4n43iHHhhhhu7112565555555565555557444", "4n431iiiiiii71126666666666666666674n4",
  "4n433333333371126666666666666666674n4", "4n432222222271128888888888888888874n4",
  "4n433333333371126666666666666666674n4", "4n4nnnnnnnnn77777777777777777777774n4",
  "4n4NNNNNNNNNNNNNNNNNNNNNNNNNNNNNNN4n4", "4n444444444444444444444444444444444n4",
  "4n4...............................4n4", "444...............................444",
];
SPRITES.bed_up = [...SPRITES.bed.slice(0, 2), "4444ihhhksssttt7777777...............", "4n4ihhhhksssSs725555557......777.....", "4n4ihhhhsssss712555555577...75557....",
  ...SPRITES.bed.slice(5)];
SPRITE_COLORS.bed = SPRITE_COLORS.bed_up = { ...HERO_COLORS, 1: "#f1ead8", 2: "#cdbf9f", 3: "#8b7f66", 4: "#322014", 5: "#c2473d",
  6: "#93302f", 7: "#571d20", 8: "#f5c542" };

// A boss that breathes in: the row at its chest is there twice, so head and shoulders go up by one pixel and the feet stay.
function breathIn(name) {
  const key = name + ":in", grid = SPRITES[name], chest = Math.round(grid.length * .6);
  if (!SPRITES[key]) {
    SPRITES[key] = [...grid.slice(0, chest), grid[chest], ...grid.slice(chest)];
    SPRITE_COLORS[key] = SPRITE_COLORS[name];
  }
  return key;
}

// The pet's blanket at night (stage.js), in the colors of the one on the hero's bed: `width` pixels wide, each row given
// as its left edge and what fills it. up: the pet breathes in.
function blanket(width, up) {
  const name = `blanket:${width}:${up ? 1 : 0}`;
  if (!SPRITES[name]) {   // put together once, then it is a sprite like the others
    const top = up ? [["....", "7"], ["..77", "5"]] : [["..", "7"]];
    SPRITES[name] = [...top, [".7", "5"], ["7", "5"], ["7", "8"], ["7", "6"], ["7", "7"]].map(([edge, fill]) =>
      edge + fill.repeat(width - 2 * edge.length) + [...edge].reverse().join(""));
    SPRITE_COLORS[name] = SPRITE_COLORS.bed;
  }
  return name;
}

// The hero has good news (party.js): joy = laughing, up = both arms in the air, left and right = one arm and the other
// leg. Put together from his picture, so his skin and hair stay one thing to change.
{
  const change = (grid, rows) => grid.map((row, y) => rows[y] || row), { hero } = SPRITES;
  const joy = change(hero, { 5: "....tksskssksskt....", 7: "....tssskkkkssst....", 8: ".....uSssrrssSu....." });
  const up = change(hero, { 4: ".tt.ihkksssskkhi.tt.", 5: ".ts.tksskssksskt.st.", 6: ".dc.uSssssssssSu.cd.", 7: ".dcdtssskkkkssstdcd.",
    8: "..dc.uSssrrssSu.cd..", 9: "..dcd.ukSSSSku.dcd..", 10: "...dcdkcccccckdcd...", 11: "....dccccccccccd....", 12: "....ddCccccccCdd....",
    13: ".....dccccccccd.....", 14: ".....dCccccccCd.....", 15: ".....dCCCCCCCCd.....", 16: ".....knnnnnnnnk.....", 17: ".....dccccccccd....." });
  const lifted = ["......lLLk", ".....fFFFk", ".....fffff", ".........."];   // the left foot, one pixel up (rows 19 to 22)
  const mirrored = (row) => [...row].reverse().join("");
  // His left half from one picture, the right one from the other; the foot on the side of the raised arm stays down.
  const halves = (left, right, foot) => left.map((row, y) => {
    const a = row.slice(0, 10), b = right[y].slice(10), raised = lifted[y - 19];
    return !raised ? a + b : foot === "left" ? raised + b : a + mirrored(raised);
  });
  for (const [pose, grid] of Object.entries({ joy, up, left: halves(up, joy, "right"), right: halves(joy, up, "left") })) {
    SPRITES["hero_" + pose] = grid;
    SPRITE_COLORS["hero_" + pose] = HERO_COLORS;
  }
}

SPRITE_COLORS.jr_sign = { n: "#e8bd80", N: "#7a4f28", 1: "#2a1708" };
SPRITE_COLORS.disk = SPRITE_COLORS.disk_left = SPRITE_COLORS.disk_right = { b: "#3f78c8" };
SPRITE_COLORS.disk_box = SPRITE_COLORS.disk_box_back = { n: "#8a5a3b", N: "#5a3a24" };
SPRITE_COLORS.jr_pole = { 1: "#5a3a24", n: "#8a5a3b", b: "#1c0a0e", w: "#e8e8f0" };
SPRITE_COLORS.jr_tent = { o: "#d6711f", w: "#e8e8f0", N: "#3a1a10", 1: "#2a120a" };
SPRITE_COLORS.jr_grave = { w: "#cdd3e0", a: "#8e98ad", 1: "#262b38" };
// Digits of 3 × 5 pixels, for painting onto something small
const TINY_DIGITS = ["xxx x.x x.x x.x xxx", ".x. xx. .x. .x. xxx", "xxx ..x xxx x.. xxx", "xxx ..x .xx ..x xxx", "x.x x.x xxx ..x ..x",
  "xxx x.. xxx ..x xxx", "xxx x.. xxx x.x xxx", "xxx ..x ..x .x. .x.", "xxx x.x xxx x.x xxx", "xxx x.x xxx ..x xxx"].map((d) => d.split(" "));

// The medals for beaten bosses (BOSS_MEDALS in knobs.py), best first. Only the metal differs, the ribbon stays blue.
const medalColors = (y, Y, w, O) => withEdges({ b: "#4f8fcb", l: "#b9dcf4", B: "#2f6299", D: "#7fb2dc", y, Y, w, O, 1: "b", 2: "B", 3: "Y" });
const MEDALS = {
  gold: medalColors("#ffcf4a", "#d1952a", "#fff3bd", "#a86f14"),
  silver: medalColors("#ccd3e0", "#8e98ad", "#ffffff", "#4a5268"),   // the skull dark: in four tones (toTones) it differs from gold only there
  bronze: medalColors("#cf8a55", "#9c5f33", "#f6c79c", "#7a4422"),
};
const medalPic = (kind, size) => sprite("medal", size, "", MEDALS[kind]);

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
  lucky_day: [".x.x.", "xx.xx", "..x..", "xx.xx", ".x.x."],       // clover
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
  if (palette.r !== "#000000") out.r = tones[2 - step];   // black: a silhouette in the logbook gives nothing away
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
  const allowed = pxTones(), tones = allowed.split(/\s+/);   // theme.js
  let palette = { ...COLORS, ...SPRITE_COLORS[name], ...colors };
  // In four tones a "dim" picture is drawn darker instead of grey (style.css drops the filter there)
  const darker = tones.length === 4 && cssClass.split(" ").includes("dim");
  if (tones.length === 4) palette = toTones(palette, tones, darker);
  const cacheKey = name + "@" + size + (colors ? JSON.stringify(colors) : "") + allowed + (darker ? "-dim" : "");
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
      SPRITE_COLORS[name + "_sink" + i] = SPRITE_COLORS[name];
    }
  }
  return [[name + "_flash", 90], [name, 90], [name + "_flash", 90],
    ...Array.from({ length: SINK_STEPS }, (_, i) => [name + "_sink" + (i + 1), 100])];
}
// The first boss drops an egg while it sinks: how high the egg is, in steps of 5 screen pixels, 80 ms each. It bounces once.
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
  plug: ["..w.w..", "..w.w..", ".aaaaa.", ".aaaaa.", "..aAa..", "...A...", "...A..."],   // an outage day
  pause: ["BBBBBBB", "BbbbbbB", "BbwbwbB", "BbwbwbB", "BbwbwbB", "BbbbbbB", "BBBBBBB"],
  swords: ["...w...", "..awa..", "..awa..", "..awa..", ".YYYYY.", "...n...", "...Y..."],
  shield: ["BBBBBBB", "BbbybbB", "BbbybbB", "ByyyyyB", "BbbybbB", ".BbybB.", "..BBB.."],
  sad: ["..aa...", ".awwaa.", "awwwwwa", "aaaaaaa", ".b.b.b.", "b.b.b.."],
  jester: ["Y..Y..Y", "P..R..G", "PP.R.GG", "PpPRGgG", ".pprgg.", "YYYYYYY"],
  paw: ["....o.o", "....ooo", ".....o.", ".......", "o.o....", "ooo....", ".o....."],
  egg: ["..aa..", ".awwa.", "awwAwa", "awwwwa", "aAwwwa", "awwwwa", ".aaaa."],
  heart: SPRITES.heart,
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
  bulb: ["..yyy..", ".ywyyy.", ".yyyyy.", ".yyyyy.", "..yyy..", "..ccc..", "...c..."],   // an idea
  hammer: ["xxxxxx.", "xxxxxxx", "xxxxxx.", "..xx...", "..xx...", "..xx...", "..xx..."],   // in progress
  fort: ["x.xx.x", "xxxxxx", "x.xx.x", "xxxxxx", "xx..xx", "xx..xx"],   // a part of a series
  split: ["xxx.xxx", "x.x.x.x", "x.x.x.x", "x.x.x.x", "x.x.x.x", "xxx.xxx"],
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
  // The quest form's lines (form-lines.js): folded, unfolded, a notification, several quests at once
  unfold: ["x..", "xx.", "xxx", "xx.", "x.."],
  fold: ["xxxxx", ".xxx.", "..x.."],
  bell: ["...x...", "..xxx..", ".xxxxx.", ".xxxxx.", ".xxxxx.", "xxxxxxx", "...x..."],
  several: ["xxxxxxx", ".......", "xxxxxxx", "....x..", "xx..x..", "..xxxxx", "....x..", "....x.."],
};
for (const [name, grid] of Object.entries(ICONS)) SPRITES["i:" + name] = grid;
// The weather of the mood logbook in the drafts' own tones: a warm grey cloud, a dark storm cloud, gold sun, blue rain.
const WEATHER_COLORS = { c: "#c99a98", d: "#7a6264", y: "#ffc53d", b: "#6fb7ff" };
for (const name of ["moon", "mood_1", "mood_2", "mood_3", "mood_4", "mood_5", "mood_6"]) SPRITE_COLORS["i:" + name] = WEATHER_COLORS;
SPRITE_COLORS["i:bulb"] = { y: "#ffc53d", w: "#fff6d8", c: "#c99a98" };

// Small guests of the stage (stage.js): the nervous boss's sweat, the butterfly and, in winter, the robin (two pictures each: wings)
Object.assign(SPRITES, {
  drop: [".b.", ".b.", "bwb", "bbb", ".b."],
  butterfly_1: ["yy.yy", "yokoy", ".yky.", "oy.yo"],
  butterfly_2: [".y.y.", ".oko.", ".yky.", ".o.o."],
  robin_1: ["nn.nnn...", ".nnnnkn..", ".nnnrrnyy", "..nnrrrn.", "..nnrrrn.", "...wwww..", "........."],
  robin_2: ["...nnn...", "..nnnkn..", "..nnrrnyy", ".nnnrrrn.", "nnnnrrrn.", "n..wwww..", "....y.y.."],
});
SPRITE_COLORS.drop = { b: "#6fb7ff", w: "#e6f3ff" };
SPRITE_COLORS.butterfly_1 = SPRITE_COLORS.butterfly_2 = { y: "#ffe08a", o: "#ff8c42", k: "#2a1a20" };
SPRITE_COLORS.robin_1 = SPRITE_COLORS.robin_2 = { n: "#7a5636", k: "#1a1014", r: "#f0502e", y: "#ffc53d", w: "#f3e6d8" };

// An icon as HTML ("" for an unknown name). Decoration only: the text next to it says the same.
function icon(name, size = 2) {
  const grid = ICONS[name];
  if (!grid) return "";
  if (!grid.join("").includes("x")) return sprite("i:" + name, size, "icon");
  const s = drawSprite("i:" + name, size, "", { x: "#ffffff" });   // only the shape counts, CSS paints it
  return `<i class="px icon glyph" style="width:${s.w}px;height:${s.h}px;--glyph:url(${s.src})" aria-hidden="true"></i>`;
}
