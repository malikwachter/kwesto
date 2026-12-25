// Kwesto – the interface: the pets and the bosses as pixel pictures, built like those in sprites.js and drawn the
// same way: sprite("fox", 3). Here because every creature brings its own colors.
//   colors  letter -> color, or -> the letter of the part whose edge it is (withEdges in sprites.js)
//   look    the picture, about 22 pixels wide for a pet and up to 28 for a boss
//   low     pets: worn out, asleep or lonely -> "fox_low"
//   joy     pets: very happy -> "fox_joy". Only the rows that differ from look (row number -> row)
//   baby    pets: up to level 4 -> "fox_baby", with its own baby_low and baby_joy
//   old     pets: from level 30 -> "fox_old": the rows with the master's headband (colors BAND) and white brows,
//           old_low the same for low. Happy is put together: the band of old over the face of joy
//   ring    pets with a ring around their eyes: its letter and the one it closes to when they blink
//           (blinking itself is worked out: "fox_blink", "fox_baby_blink", "fox_old_blink", see closeEyes below)
//   mess    bosses: what they leave lying around on the stage: a picture, or the name of one (st_…) in sprites.js
// Your own monster? Add it here and enter its name as "image" for the boss in app/items.py.

const CREATURES = {
  // Pets (PETS in app/items.py)
  fox: {
    colors: { d: "#5a2f2a", e: "#6b3328", h: "#ffffff", O: "#c4622a", r: "#e2604f", W: "#d8c0ac", w: "#f7ebdd", 1: "d",
      2: "O", 3: "W", 4: "o", 5: "w" },
    look: [
      "..4..............4.....", ".4o4............4o4....", ".4oo4..........4oo4....", ".4oeo4........4oeo4....",
      ".4oeeo44444444oeeo4....", ".4oeeooooooooooeeo4....", ".4oooooooooooooooo4....", "4oooooooooooooooooo4...",
      "4ooookkooooookkoooo4...", "5woookhooooookhooow55..", "5wwwoooowwwwoooowwwww5.", ".5wwwwwwwkkwwwwwwwwwww5",
      "..3WwwwwwwwwwwwwW5wwww5", "...2OWWwwwwwwWWO2wwwww5", "...4oooWwwwwWooo4Ooooo4", "..4ooooOwwwwOooooooooo4",
      "..4oooOoOwwOoOooooooO2.", "..4ooOOooOOooOOooooO2..", "..2OOOddd11dddOOOOO2...", "...222111..11122222....",
    ],
    low: [
      "..4..............4.....", ".4o4............4o4....", ".4oo4..........4oo4....", ".4oeo4........4oeo4....",
      ".4oeeo44444444oeeo4....", ".4oeeooooooooooeeo4....", ".4oooooooooooooooo4....", "4oooooooooooooooooo55..",
      "4oookookooookookoooww5.", "5woookkooooookkooowwww5", "5wwwoooowwwwoooowwwwww5", ".5wwwwwwwkkwwwwwwwwwww5",
      "..3WwwwwwwwwwwwwWOoooo4", "...4OWWwwwwwwWWO4ooooo4", "..4oooOoOwwOoOooooooO2.", "..4ooOOooOOooOOooooO2..",
      "..2OOOddd11dddOOOOO2...", "...222111..11122222....",
    ],
    joy: { 9: "5wookookooookookoow55..", 12: "..3WwwwwwrrwwwwwW5wwww5" },
    baby: [
      "..4........4.....", ".4o........o4....", ".4o4......4o4....", ".4oo444444oo4....", ".4oooooooooo4....",
      "4oooooooooooo4...", "4ookkooookkoo4...", "5wokhooookhow55..", "5wwooowwooowwww5.", "...WWwkkwWWwwwww5",
      "..4ooOwwOooooooo4", "..4oOoOOoOooooO2.", "..4OOooooOOooO2..", "..2OddddddOOO2...", "...2111111222....",
    ],
    baby_low: [
      "..4........4.....", ".4o4......4o4....", ".4oo444444oo4....", ".4oooooooooo4....", "4oooooooooooo55..",
      "4okookookookoww5.", "5wokkooookkowwww5", "5wwooowwooowwwww5", ".5wwwwkkwwwwwwww5", "...WWwwwwWWooooo4",
      "..4OOooooOOooO2..", "..2OddddddOOO2...", "...2111111222....",
    ],
    baby_joy: { 7: "5wkookookookw55.." },
    old: {
      4: ".4oeeo44444444oeeo4XX..", 5: ".XxxxxxxxxxxxxxxxxXxxX.", 6: ".XXXXXXXXXXXXXXXXXXXxxX",
      7: "4ooozzzoooooozzzooo4Xx.", 8: "4ooookkooooookkoooo4.X.",
    },
    old_low: {
      4: ".4oeeo44444444oeeo4XX..", 5: ".XxxxxxxxxxxxxxxxxXxxX.", 6: ".XXXXXXXXXXXXXXXXXXXxxX",
      7: "4ooozzzoooooozzzooo5Xx.", 8: "4oookookooookookooowwX.",
    },
  },
  owl: {
    colors: { h: "#ffffff", N: "#6d4629", n: "#9a6844", o: "#e8892c", S: "#d0a57a", s: "#f2d3ac", 1: "N", 2: "n", 3: "o",
      4: "s" },
    ring: "ys",
    look: [
      "..2..............2..", ".2n2............2n2.", ".2nn222222222222nn2.", ".2nnnnnnnnnnnnnnnn2.",
      ".2nnnnnnnnnnnnnnnn2.", ".2nssssnnnnnnssssn2.", ".4syyyysnnnnsyyyys4.", ".4sykkysnoonsykkys4.",
      ".4sykhysoooosykhys4.", ".4syyyysoooosyyyys4.", ".2nssssnnoonnssssn2.", ".1nnnnnnnnnnnnnnnn1.",
      "1NNnnssssssssssnnNN1", "1NNNsssSssssSsssNNN1", "1NNNsSssssssssSsNNN1", "1NNNssssSssSssssNNN1",
      ".1NNnsSssssssSsnNN1.", "..1NnnssssssssnnN1..", "...13oo344443oo31...", ".....33......33.....",
    ],
    low: [
      "..2..............2..", ".2n2............2n2.", ".2nn222222222222nn2.", ".2nnnnnnnnnnnnnnnn2.",
      ".2nnnnnnnnnnnnnnnn2.", ".2nssssnnnnnnssssn2.", ".4ssssssnnnnssssss4.", ".4skssksnoonskssks4.",
      ".4sskkssoooosskkss4.", ".4ssssssoooossssss4.", ".2nssssnnoonnssssn2.", ".1nnnnnnnnnnnnnnnn1.",
      "1NNnnssssssssssnnNN1", "1NNNsssSssssSsssNNN1", ".1NNnsSssssssSsnNN1.", "..1NnnssssssssnnN1..",
      "...13oo344443oo31...", ".....33......33.....",
    ],
    joy: { 6: ".4ssssssnnnnssssss4.", 7: ".4sskkssnoonsskkss4.", 8: ".4skssksooooskssks4.", 9: ".4ssssssoooossssss4." },
    baby: [
      "..2........2..", ".2n........n2.", ".2n22222222n2.", ".2nnnnnnnnnn2.", ".2nsssnnsssn2.", ".4syyyssyyys4.",
      ".4skkyssykks4.", ".4skhyssykhs4.", ".2nsssnnsssn2.", ".1nnnnnnnnnn1.", "1NNssssssssNN1", ".1NnsSssSsnN1.",
      "..1nnssssnn1..", "...3oo33oo3...", "....33..33....",
    ],
    baby_low: [
      "..2........2..", ".2n........n2.", ".2n22222222n2.", ".2nnnnnnnnnn2.", ".2nsssnnsssn2.", ".4kssksskssk4.",
      ".4skksssskks4.", ".1nnnnnnnnnn1.", "1NNsssSSsssNN1", ".1NnsSssSsnN1.", "..1nnssssnn1..", "...3oo33oo3...",
      "....33..33....",
    ],
    baby_joy: { 5: ".4ssssssssss4.", 6: ".4skksssskks4.", 7: ".4kssksskssk4." },
    old: {
      3: ".2nnnnnnnnnnnnnnnn2XX", 4: ".XxxxxxxxxxxxxxxxxXxxX", 5: ".XXXXXXXXXXXXXXXXXXXxxX",
      6: ".4szzzysnnnnsyzzzs4.Xx", 7: ".4sykkysnoonsykkys4..X",
    },
    old_low: {
      3: ".2nnnnnnnnnnnnnnnn2XX", 4: ".XxxxxxxxxxxxxxxxxXxxX", 5: ".XXXXXXXXXXXXXXXXXXXxxX",
      6: ".4szzzssnnnnsszzzs4.Xx", 7: ".4skssksnoonskssks4..X",
    },
  },
  baby_dragon: {
    colors: { c: "#f0dcb0", G: "#2a8d55", g: "#3fbf74", h: "#ffffff", p: "#f08a3c", q: "#b9562a", r: "#f59b8a",
      Y: "#d3b25c", y: "#f3dc8c", 1: "G", 2: "g", 3: "q", 4: "p", 5: "c", 6: "y", 7: "r" },
    look: [
      ".....5............5.....", "....5c5..........5c5....", "....5cc2222222222cc5....", ".....5cggggggggggc5.....",
      "....2gggggggggggggg2....", "...2gggggggggggggggg2...", "...2gggggggggggggggg2...", "...2gggkkggggggkkggg2...",
      "...2gggkhggggggkhggg2...", ".4.7rggggggggggggggr7.4.", "4p4.2ggggGggggGgggg2.4p4", "4pp4.1GggggggggggG1.4pp4",
      "4pqp4.1GGGGGGGGGG1.4pqp4", "4pqqp42gyyyyyyyyg24pqqp4", ".4pqq2ggYYYYYYYYgg2qqp4.", "..4p4gggyyyyyyyyggg2p4c5",
      "...42gggYYYYYYYYggg22gg2", "....2gGggyyyyyyggGg2gg2.", ".....1GGG166661GGGgGg2..", "......111......111GG1...",
      "..................11....",
    ],
    low: [
      ".....5............5.....", "....5c5..........5c5....", "....5cc2222222222cc5....", ".....5cggggggggggc5.....",
      "....2gggggggggggggg2....", "...2gggggggggggggggg2...", "...2gggggggggggggggg2...", ".4.2ggkggkggggkggkgg2.4.",
      "4p42gggkkggggggkkggg24p4", "4pp4rggggggggggggggr4pp4", "4pqp4ggggGggggGgggg4pqp4", "4pqqp4GggggggggggG1pqqp4",
      ".4pqq31GGGGGGGGGG13qqp4.", "..4p422gyyyyyyyyg224p4c5", "...42gggYYYYYYYYggg22gg2", "....2gGggyyyyyyggGg2gg2.",
      ".....1GGG166661GGGgGg2..", "......111......111GG1...", "..................11....",
    ],
    joy: { 8: "...2ggkggkggggkggkgg2...", 11: "4pp4.1GgggkkkkgggG1.4pp4", 12: "4pqp4.1GGGGrrGGGG1.4pqp4" },
    baby: [
      "....5........5....", "...5c22222222c5...", "...2gggggggggg2...", "..2ggkkggggkkgg2..", "..2ggkhggggkhgg2..",
      "44.2gggGggGggg2.44", "4p4.1gggggggg1.4p4", "4qp4.GGGGGGGG.4pq4", "4qqp4gyyyyyyg4pqq4", ".pqq2gYYYYYYg2qqp.",
      ".4p4ggyyyyyygg2p45", "..42ggYYYYYYgg22g2", "...2gggyyyyggg2gg.", "....1GG1661GGgGg2.", ".....11....11GG1..",
      ".............11...",
    ],
    baby_low: [
      "....5........5....", "...5c22222222c5...", "....5gggggggg5....", "...2gggggggggg2...", "..2gkggkggkggkg2..",
      "442ggkkggggkkgg244", "4qqp4gggggggg1pqq4", ".pqq3GGGGGGGG3qqp.", ".4p42gyyyyyyg24p45", "..42ggYYYYYYgg22g2",
      "...2gggyyyyggg2gg.", "....1GG1661GGgGg2.", ".....11....11GG1..", ".............11...",
    ],
    baby_joy: { 4: "..2gkggkggkggkg2..", 6: "4p4.1gggkkggg1.4p4", 7: "4qp4.GGGrrGGG.4pq4" },
    old: {
      3: ".....5cggggggggggc5.XX..", 4: "....XxxxxxxxxxxxxxxXxxX.", 5: "...XXXXXXXXXXXXXXXXXXxxX",
      6: "...2ggzzzggggggzzzgg2Xx.", 7: "...2gggkkggggggkkggg2.X.",
    },
    old_low: {
      3: ".....5cggggggggggc5.XX..", 4: "....XxxxxxxxxxxxxxxXxxX.", 5: "...XXXXXXXXXXXXXXXXXXxxX",
      6: "...2ggzzzggggggzzzgg2Xx.", 7: ".4.2ggkggkggggkggkgg2.X.",
    },
  },
  blob: {
    colors: { B: "#3d6fa8", b: "#5a9bd6", h: "#ffffff", l: "#a9d5f5", r: "#f59bb0", 1: "B", 2: "b", 3: "l" },
    look: [
      ".........22.........", "........2bb2........", ".......2bbbb2.......", ".....22bbbbbb22.....",
      "...23bbbbbbbbbb22...", "..2bllbbbbbbbbbbb2..", ".2bblbbbbbbbblbbbb2.", ".2bbbbbbbbbbbbbbbb2.",
      "2bbbbkkbbbbbbkkbbbb2", "2bbbbkhbbbbbbkhbbbb2", "2brrbbbbbbbbbbbbrrb2", "2bbbbbbbkkkkbbbbbbb2",
      "2bbbbbbbbbbbbbbbbbb2", "1BbbbbbbbbbbbblbbbB1", "1BBBBbbbbbbbbbbBBBB1", ".1BBBBBBBBBBBBBBBB1.",
      "..1111111111111111..",
    ],
    low: [
      ".........22.........", "........2bb2........", ".......2bbbb2.......", ".....22bbbbbb22.....",
      "...23bbbbbbbbbb22...", "..2bllbbbbbbbbbbb2..", ".2bblbbbbbbbblbbbb2.", ".2bbbbbbbbbbbbbbbb2.",
      "2bbbkbbkbbbbkbbkbbb2", "2bbbbkkbbbbbbkkbbbb2", "2brrbbbbbbbbbbbbrrb2", "2bbbbbbbkkkkbbbbbbb2",
      "2bbbbbbbbbbbbbbbbbb2", "1BbbbbbbbbbbbblbbbB1", ".122222222222232221.",
    ],
    joy: { 9: "2bbbkbbkbbbbkbbkbbb2", 12: "2bbbbbbbbrrbbbbbbbb2" },
    baby: [
      "......22......", ".....2bb2.....", "...22bbbb22...", "..llbbbbbbbb..", ".2bbbbbbbbbb2.", "2bbkkbbbbkkbb2",
      "2bbkhbbbbkhbb2", "2bbbbbkkbbbbb2", "1BBbbbbbbbbBB1", ".1BBBBBBBBBB1.", "..1111111111..",
    ],
    baby_low: [
      ".....2bb2.....", "...22bbbb22...", "..llbbbbbbbb..", ".2bbbbbbbbbb2.", "2bkbbkbbkbbkb2", "2bbkkbbbbkkbb2",
      "2bbbbbkkbbbbb2", "1BbbbbbbbblbB1", ".122222222321.",
    ],
    baby_joy: { 4: ".2bkkbbbbkkb2.", 5: "2bkbbkbbkbbkb2", 6: "2bbbbbbbbbbbb2" },
    old: {
      4: "...23bbbbbbbbbb22.XX", 5: "..XxxxxxxxxxxxxxxXxxX", 6: ".XXXXXXXXXXXXXXXXXXxxX", 7: ".2bbzzzbbbbbbzzzbb2Xx",
      8: "2bbbbkkbbbbbbkkbbbb2X",
    },
    old_low: {
      4: "...23bbbbbbbbbb22.XX", 5: "..XxxxxxxxxxxxxxxXxxX", 6: ".XXXXXXXXXXXXXXXXXXxxX", 7: ".2bbzzzbbbbbbzzzbb2Xx",
      8: "2bbbkbbkbbbbkbbkbbb2X",
    },
  },
  cat: {
    colors: { A: "#767e98", a: "#a7aec2", h: "#ffffff", p: "#f0a3ab", w: "#f3f1f0", 1: "A", 2: "a", 3: "w" },
    look: [
      "..2..............2....", ".2a2............2a2...", ".2aa2..........2aa2...", ".2apa2222112222apa2...",
      ".2appaaaaAAaaaappa2...", ".2aaaaaAaAAaAaaaaa2...", ".2aaaaaAaAAaAaaaaa2...", "2aaaaaaaaaaaaaaaaaa11.",
      "2aaakkaaaaaaaakkaaaAA1", "1AaakhaaaAAaaakhaaAaa2", "2aaaaaaawppwaaaaaaaaa2", "1AaaaawwwwwwwwaaaaAAA1",
      ".2aaaawwwkkwwwaaaa2aa2", "..1AaaaawwwwaaaaA11aa2", "...1aaaawwwwaaaa12AAA1", "..1AaaaawwwwaaaaAaaa2.",
      "..2aaaaAwwwwAaaaaaa2..", "..1AaaaAaaaaAaaaA12...", "..2aaaaAwwwwAaaaa2....", "...22221333312222.....",
    ],
    low: [
      "..2..............2....", ".2a2............2a2...", ".2aa2..........2aa2...", ".2apa2222112222apa2...",
      ".2appaaaaAAaaaappa2...", ".2aaaaaAaAAaAaaaaa211.", ".2aaaaaAaAAaAaaaaa2AA1", "2aaaaaaaaaaaaaaaaaaaa2",
      "2aakaakaaaaaakaakaaaa2", "1AaakkaaaAAaaakkaaAAA1", "2aaaaaaawppwaaaaaaaaa2", "1AaaaawwwwwwwwaaaaAaa2",
      ".2aaaawwwkkwwwaaaaAAA1", "..1AaaaawwwwaaaaAaaa2.", "..2aaaaAwwwwAaaaaaa2..", "..1AaaaAaaaaAaaaA12...",
      "..2aaaaAwwwwAaaaa2....", "...22221333312222.....",
    ],
    joy: { 9: "1AakaakaaAAaakaakaAaa2" },
    baby: [
      "..2........2....", ".2a........a2...", ".2a2......2a2...", ".2aa222222aa2...", ".2aaaaAAaaaa2...",
      "2aaaaaaaaaaaa11.", "2aakkaaaakkaaAA1", "1AakhaaaakhaAaa2", "2aaaaaaaaaaaaaa2", "1AaaawppwaaaAAA1",
      ".2aaawkkwaaa2aa2", "..1aaaaaaaa11aa2", "...aaaaaaaa2AAA1", "..2aaaAAaaa2....", "...22211222.....",
    ],
    baby_low: [
      "..2........2....", ".2a........a2...", ".2a2......2a2...", ".2aa222222aa2...", ".2apaaaaaapa2...",
      ".2aaaaAAaaaa211.", ".2aaaaAAaaaa2AA1", "2akaakaakaakaaa2", "1AakkaaaakkaAAA1", "2aaaawppwaaaaaa2",
      ".2aaawkkwaaaAAA1", "..2aaaAAaaa2....", "...22211222.....",
    ],
    baby_joy: { 7: "1AkaakaakaakAaa2" },
    old: {
      4: ".2appaaaaAAaaaappa2XX.", 5: ".XxxxxxxxxxxxxxxxxXxxX", 6: ".XXXXXXXXXXXXXXXXXXXxxX",
      7: "2aazzzaaaaaaaazzzaa1Xx", 8: "2aaakkaaaaaaaakkaaaAAX",
    },
    old_low: {
      4: ".2appaaaaAAaaaappa2XX.", 5: ".XxxxxxxxxxxxxxxxxXxxX", 6: ".XXXXXXXXXXXXXXXXXXXxxX",
      7: "2aazzzaaaaaaaazzzaaaXx", 8: "2aakaakaaaaaakaakaaaaX",
    },
  },
  hedgehog: {
    colors: { C: "#d3ae85", c: "#f4dcb8", d: "#5a3a24", h: "#ffffff", N: "#7d5438", n: "#a87a52", r: "#f0a08a", 1: "d",
      2: "N", 3: "C" },
    look: [
      ".......2.22.2.......", "....2.2N2NN2N2.2....", "...2N2NNNNNNNN2N2...", "..22NNNnNNNNnNNN22..",
      ".2N2NnNNNnnNNNnN2N2.", ".2NNNNNnNNNNnNNNNN2.", ".22NnNNNNNNNNNNnN22.", "2NNNNNccNNNNccNNNNN2",
      ".2NnNccccccccccNnN2.", "2NNNNckkcccckkcNNNN2", ".2NNcckhcccckhccNN2.", "2NnNccccccccccccNnN2",
      ".2NNrrccckkcccrrNN2.", "2NNNccccccccccccNNN2", ".2NnCccccccccccCnN2.", "..2NNCccccccccCNN2..",
      "...2NNCCCCCCCCNN2...", "....1ddd1331ddd1....", ".....111....111.....",
    ],
    low: [
      ".......2.22.2.......", "....2.2N2NN2N2.2....", "...2N2NNNNNNNN2N2...", "..22NNNnNNNNnNNN22..",
      ".2N2NnNNNnnNNNnN2N2.", ".2NNNNNnNNNNnNNNNN2.", ".22NnNNNNNNNNNNnN22.", "2NNNNNccNNNNccNNNNN2",
      ".2NnNccccccccccNnN2.", "2NNNNkcckcckcckNNNN2", ".2NNcckkcccckkccNN2.", "2NnNccccccccccccNnN2",
      ".2NNrrccckkcccrrNN2.", "2NNNccccccccccccNNN2", ".222NNCCCCCCCCNN222.", "....1ddd1331ddd1....",
      ".....111....111.....",
    ],
    joy: { 10: ".2NNckcckcckcckcNN2." },
    baby: [
      "....2.22.2....", "...2N2NN2N2...", "..2NnNNNNnN2..", ".2NNNNNNNNNN2.", "2NNccNNNNccNN2", ".2nccccccccn2.",
      "2NNkkcccckkNN2", ".2NkhcccckhN2.", "2NNccccccccNN2", ".2NccckkcccN2.", "2NNccccccccNN2", "..2CCCCCCCC2..",
      "...dd1331dd...", "...11....11...",
    ],
    baby_low: [
      "....2.22.2....", "...2N2NN2N2...", "..2NnNNNNnN2..", ".2NNNNNNNNNN2.", "2NNccNNNNccNN2", ".2nccccccccn2.",
      "2NkcckcckcckN2", ".2ckkcccckkc2.", ".2NccckkcccN2.", ".22CCCCCCCC22.", "...dd1331dd...", "...11....11...",
    ],
    baby_joy: { 6: "2NckkcccckkcN2", 7: ".2kcckcckcck2." },
    old: {
      5: ".2NNNNNnNNNNnNNNNN2XX", 6: ".XxxxxxxxxxxxxxxxxXxxX", 7: "XXXXXXXXXXXXXXXXXXXXxxX",
      8: ".2NnNzzzcccczzzNnN2.Xx", 9: "2NNNNckkcccckkcNNNN2.X",
    },
    old_low: {
      5: ".2NNNNNnNNNNnNNNNN2XX", 6: ".XxxxxxxxxxxxxxxxxXxxX", 7: "XXXXXXXXXXXXXXXXXXXXxxX",
      8: ".2NnNzzzcccczzzNnN2.Xx", 9: "2NNNNkcckcckcckNNNN2.X",
    },
  },
  frog: {
    colors: { G: "#5f9a34", g: "#8fcf4a", h: "#ffffff", L: "#c0d088", l: "#e6f0b8", r: "#f0a08a", 1: "G", 2: "g",
      3: "r" },
    ring: "hg",
    look: [
      "...222........222...", "..2ggg2......2ggg2..", ".2ghhhg2....2ghhhg2.", ".2ghkkg222222gkkhg2.",
      ".2ghkhggggggggkhhg2.", ".2gggggggggggggggg2.", "2gggggggggggggggggg2", "2gggggggkggkggggggg2",
      "2gggggggggggggggggg2", "3rrkggggggggggggkrr3", "3rrgkkkkkkkkkkkkgrr3", ".2ggllllllllllllgg2.",
      "..2GllllllllllllG2..", ".2gGllllllllllllGg2.", "2ggggGllllllllGgggg2", "2gGgggGLLLLLLGgggGg2",
      "2ggGggg2GGGG2gggGgg2", "1GGG2ggg2112ggg2GGG1", ".111.222....222.111.",
    ],
    low: [
      "...222........222...", "..2ggg2......2ggg2..", ".2ggggg2....2ggggg2.", ".2gkggk222222kggkg2.",
      ".2ggkkggggggggkkgg2.", ".2gggggggggggggggg2.", "2gggggggggggggggggg2", "2gggggggkggkggggggg2",
      "2gggggggggggggggggg2", "3rrkggggggggggggkrr3", "3rrgkkkkkkkkkkkkgrr3", ".2ggllllllllllllgg2.",
      "..2GllllllllllllG2..", ".2gGllllllllllllGg2.", "2ggGggg2GGGG2gggGgg2", "1GGG2ggg2112ggg2GGG1",
      ".111.222....222.111.",
    ],
    joy: { 2: ".2ggggg2....2ggggg2.", 3: ".2ggkkg222222gkkgg2.", 4: ".2gkggkggggggkggkg2." },
    baby: [
      "..222....222..", "..ggg2..2ggg..", ".2hhhg22ghhh2.", ".2hkkg22gkkh2.", ".2hkhggggkhh2.", ".2gggggggggg2.",
      "2gggggggggggg2", "3rkggggggggkr3", "3rgkkkkkkkkgr3", ".2gllllllllg2.", ".2GllllllllG2.", "2gGggg22gggGg2",
      "1GG2gggggg2GG1", ".11.222222.11.",
    ],
    baby_low: [
      "..222....222..", "..ggg2..2ggg..", ".2gggg22gggg2.", ".2kggk22kggk2.", ".2gkkggggkkg2.", "2gggggggggggg2",
      "3rkggggggggkr3", "3rgkkkkkkkkgr3", ".2GllllllllG2.", "2gGggg22gggGg2", "1GG2gggggg2GG1", ".11.222222.11.",
    ],
    baby_joy: { 2: ".2gggg22gggg2.", 3: ".2gkkg22gkkg2.", 4: ".2kggkggkggk2." },
    old: {
      2: ".2gzzzg2....2gzzzg2.", 4: ".2ghkhggggggggkhhg2XX", 5: ".XxxxxxxxxxxxxxxxxXxxX",
      6: "XXXXXXXXXXXXXXXXXXXXxxX", 7: "2gggggggkggkggggggg2Xx", 8: "2gggggggggggggggggg2.X",
    },
    old_low: {
      2: ".2gzzzg2....2gzzzg2.", 4: ".2ggkkggggggggkkgg2XX", 5: ".XxxxxxxxxxxxxxxxxXxxX",
      6: "XXXXXXXXXXXXXXXXXXXXxxX", 7: "2gggggggkggkggggggg2Xx", 8: "2gggggggggggggggggg2.X",
    },
  },
  axolotl: {
    colors: { h: "#ffffff", l: "#fde3ea", m: "#f2809d", P: "#d98aa4", p: "#f7b3c6", R: "#b23a5e", r: "#e2557a", 1: "R",
      2: "P", 3: "r", 4: "p" },
    look: [
      "..3................3..", ".3r3..4444444444..3r3.", "3rRr34pppppppppp43rRr3", ".31RrpppppppppppprR13.",
      "3r33pppppppppppppp33r3", "1RrrRppppppppppppRrrR1", ".33rRpkkppppppkkpRr33.", "3r33ppkhppppppkhpp33r3",
      "1RrrRppppppppppppRrrR1", ".13rpmmppppppppmmpr31.", ".3r3PpppkppppkpppP3r3.", "3r3.2PpppkkkkpppP2.3r3",
      ".3...2PPppppppPP2..43.", "....4ppllllllllpp44pr3", "...2pppllllllllppp4pr3", "..2Pp4PllllllllP4pPpr3",
      "...244PllllllllP4pPr3.", "....4ppPllllllPppPr3..", "....4ppP2PPPP2Ppp43...", ".....442.2222.244.....",
    ],
    low: [
      "..3................3..", ".3r3..4444444444..3r3.", "3rRr34pppppppppp43rRr3", ".31RrpppppppppppprR13.",
      "3r33pppppppppppppp33r3", "1RrrRppppppppppppRrrR1", ".33rRkppkppppkppkRr33.", "3r33ppkkppppppkkpp33r3",
      "1RrrRppppppppppppRrrR1", ".13rpmmppppppppmmpr31.", ".3r3PpppkppppkpppP3r3.", "3r3.2PpppkkkkpppP24pr3",
      ".3...2PPppppppPP2.4pr3", "....4ppllllllllpp4ppr3", ".....4PllllllllP4pPr3.", "....4ppPllllllPppPr3..",
      "....4ppP2PPPP2Ppp43...", ".....442.2222.244.....",
    ],
    joy: { 7: "3r33pkppkppppkppkp33r3" },
    baby: [
      "..3..........3..", ".3r.44444444.r3.", "3rR3pppppppp3Rr3", ".31rppppppppr13.", "3r3pppppppppp3r3",
      "1RrRppppppppRrR1", ".33RkkppppkkR33.", "3r3pkhppppkhp3r3", "1RrRppppppppRrR1", ".3rPppkppkppPr3.",
      "3r32pppkkppp23r3", ".3..PPppppPP.43.", "..2pPllllllPppr3", "...4pP2PP2Pp4...", "....42.22.24....",
    ],
    baby_low: [
      "..3..........3..", ".3r.44444444.r3.", "3rR3pppppppp3Rr3", ".31rppppppppr13.", "1RrkppkppkppkrR1",
      ".33pkkppppkkp33.", "3r3pppppppppp3r3", ".3rPppkppkppPr3.", "3r32pppkkppp2pr3", ".3..PPppppPP.pr3",
      "....PllllllPpr3.", "...4pP2PP2Pp4...", "....42.22.24....",
    ],
    baby_joy: { 6: ".33pkkppppkkp33.", 7: "3r3kppkppkppk3r3" },
    old: {
      3: ".31RrpppppppppppprXX3.", 4: "3r33xxxxxxxxxxxxxxxxX3", 5: "1RrrRzzzXXXXXXzzzRXxxX",
      6: ".33rRpkkppppppkkpRrXx.", 7: "3r33ppkhppppppkhpp33X3",
    },
    old_low: {
      3: ".31RrpppppppppppprXX3.", 4: "3r33xxxxxxxxxxxxxxxxX3", 5: "1RrrRzzzXXXXXXzzzRXxxX",
      6: ".33rRkppkppppkppkRrXx.", 7: "3r33ppkkppppppkkpp33X3",
    },
  },
  bat: {
    colors: { d: "#4a3575", h: "#ffffff", L: "#a58bd6", l: "#cdb8ee", M: "#b0486e", m: "#e79ab8", r: "#f59bb0",
      V: "#5f4596", v: "#8d6cc9", 1: "d", 2: "V", 3: "v", 4: "M" },
    look: [
      "....3............3....", "...3v3..........3v3...", "...3vv3........3vv3...", "...3vmv33333333vmv3...",
      "...3vmmvvvvvvvvmmv3...", ".2.3vvvvvvvvvvvvvv3.2.", "2V23vvvvvvvvvvvvvv32V2", "2VV2vvkkvvvvvvkkvv2VV2",
      "2VVVvvkhvvvvvvkhvvVVV2", "2VMVvrrvvvmmvvvrrvVMV2", "2VMMVvvvkkkkkkvvvVMMV2", "2VMMVVvvvhvvhvvvVVMMV2",
      "2V4MMVvllllllllvVMM4V2", ".2.4MVvvllllllvvVM4.2.", "....2VvvvLLLLvvvV2....", "....2VVvvvvvvvvVV2....",
      ".....2VVVVVVVVVV2.....", "......1dd1221dd1......", ".......11....11.......",
    ],
    low: [
      "....3............3....", "...3v3..........3v3...", "...3vv3........3vv3...", "...3vmv33333333vmv3...",
      "...3vmmvvvvvvvvmmv3...", ".2.3vvvvvvvvvvvvvv3.2.", "2V23vvvvvvvvvvvvvv32V2", "2VV2vkvvkvvvvkvvkv2VV2",
      "2VVVvvkkvvvvvvkkvvVVV2", "2VMVvrrvvvmmvvvrrvVMV2", "2VMMVvvvkkkkkkvvvVMMV2", "2VMMVVvvvhvvhvvvVVMMV2",
      "2V4MMVvllllllllvVMM4V2", ".2.4MVvvllllllvvVM4.2.", "....42VVVVVVVVVV24....", "......1dd1221dd1......",
      ".......11....11.......",
    ],
    joy: { 8: "2VVVvkvvkvvvvkvvkvVVV2" },
    baby: [
      "..3..........3..", ".3v3........3v3.", ".3vv3......3vv3.", ".3vmv333333vmv3.", "23vvvvvvvvvvvv32",
      "22vvkkvvvvkkvv22", "2VvvkhvvvvkhvvV2", "2MVvvvkkkkvvvVM2", "2MVVvvvhhvvvVVM2", ".4MVvvllllvvVM4.",
      "..2VVvvvvvvVV2..", "...2VVVVVVVV2...", "....1dd11dd1....", ".....11..11.....",
    ],
    baby_low: [
      "..3..........3..", ".3v3........3v3.", ".3vv3......3vv3.", ".3vmv333333vmv3.", "22vkvvkvvkvvkv22",
      "2VvvkkvvvvkkvvV2", "2MVvvvkkkkvvvVM2", "2MVVvvvhhvvvVVM2", ".4MVvvllllvvVM4.", "..42VVVVVVVV24..",
      "....1dd11dd1....", ".....11..11.....",
    ],
    baby_joy: { 6: "2VvkvvkvvkvvkvV2" },
    old: {
      3: "...3vmv33333333vmv3XX.", 4: "...XxxxxxxxxxxxxxxXxxX", 5: ".XXXXXXXXXXXXXXXXXXXxxX",
      6: "2V23vzzzvvvvvvzzzv32Xx", 7: "2VV2vvkkvvvvvvkkvv2VVX",
    },
    old_low: {
      3: "...3vmv33333333vmv3XX.", 4: "...XxxxxxxxxxxxxxxXxxX", 5: ".XXXXXXXXXXXXXXXXXXXxxX",
      6: "2V23vzzzvvvvvvzzzv32Xx", 7: "2VV2vkvvkvvvvkvvkv2VVX",
    },
  },
  turtle: {
    colors: { C: "#cdb380", c: "#f0dcb0", G: "#5ea044", g: "#8fd36a", h: "#ffffff", r: "#f59b8a", T: "#7a4a2e",
      t: "#b97a45", u: "#d9a065", 1: "G", 2: "T", 3: "g", 4: "C", 5: "c" },
    look: [
      ".......22222222.......", ".....22TTTTTTTT22.....", "....2TTuuuuuuuuTT2....", "...2TuuTttttttTuuT2...",
      "..2TuttTttttttTttuT2..", "..2TtttTttttttTtttT2..", ".2TTTTTTTTTTTTTTTTTT2.", ".2TuuTTggggggggTTuuT2.",
      "2TTttTggggggggggTttTT2", "2TtttTggggggggggTtttT2", "2TTTTTgkkggggkkgTTTTT2", "2TuutTgkhggggkhgTtuuT2",
      "2TtttTrrggggggrrTtttT2", "2TTTTT5gggkkggg5TTTTT2", "4CcccccGGGGGGGGcccccC4", ".4CCccccccccccccccCC4.",
      "3gggGCCCCCCCCCCCCGggg3", "3gggg3cccccccccc5gggg3", "1GGGG155555555551GGGG1", ".1111............1111.",
    ],
    low: [
      ".......22222222.......", ".....22TTTTTTTT22.....", "....2TTuuuuuuuuTT2....", "...2TuuTttttttTuuT2...",
      "..2TuttTttttttTttuT2..", "..2TtttTttttttTtttT2..", ".2TTTTTTTTTTTTTTTTTT2.", ".2TuuTTggggggggTTuuT2.",
      "2TTttTggggggggggTttTT2", "2TtttTggggggggggTtttT2", "2TTTTTkggkggkggkTTTTT2", "2TuutTgkkggggkkgTtuuT2",
      "2TtttTrrggggggrrTtttT2", "2TTTTT4gggkkggg4TTTTT2", "3gggGCCCCCCCCCCCCGggg3", "3gggg3cccccccccc5gggg3",
      "1GGGG155555555551GGGG1", ".1111............1111.",
    ],
    joy: { 11: "2TuutTkggkggkggkTtuuT2" },
    baby: [
      "....22222222....", "...2TTTTTTTT2...", "..2TuuuuuuuuT2..", "..ttTttttttTtt..", ".2TTTTTTTTTTTT2.",
      ".2uTggggggggTu2.", "2TtggggggggggtT2", "2TTgkkggggkkgTT2", "2TtgkhggggkhgtT2", "2TT5gggkkggg5TT2",
      "4CccGGGGGGGGccC4", ".4cccccccccccc4.", "3ggccccccccccgg3", "1GG5555555555GG1", ".11..........11.",
    ],
    baby_low: [
      "....22222222....", "...2TTTTTTTT2...", "..2TuuuuuuuuT2..", "..ttTttttttTtt..", ".2TTTTTTTTTTTT2.",
      ".2uTggggggggTu2.", "2TtggggggggggtT2", "2TTkggkggkggkTT2", "2TtgkkggggkkgtT2", "2TT4gggkkggg4TT2",
      "3ggccccccccccgg3", "1GG5555555555GG1", ".11..........11.",
    ],
    baby_joy: { 6: "2TtgkkggggkkgtT2", 7: "2TTkggkggkggkTT2", 8: "2TtggggggggggtT2" },
    old: {
      7: ".2TuuTTggggggggTXXuT2.", 8: "2TTttTxxxxxxxxxxxxXTT2", 9: "2TtttTzzzXXXXzzzXxxXT2",
      10: "2TTTTTgkkggggkkgTXxTT2", 11: "2TuutTgkhggggkhgTtXuT2",
    },
    old_low: {
      7: ".2TuuTTggggggggTXXuT2.", 8: "2TTttTxxxxxxxxxxxxXTT2", 9: "2TtttTzzzXXXXzzzXxxXT2",
      10: "2TTTTTkggkggkggkTXxTT2", 11: "2TuutTgkkggggkkgTtXuT2",
    },
  },
  mushling: {
    colors: { C: "#d9b78e", c: "#f7e3c4", h: "#ffffff", q: "#f0a08a", R: "#a8301f", W: "#e0c3b0", w: "#f9efe2", 1: "n",
      2: "R", 3: "C", 4: "r", 5: "c" },
    look: [
      "......44444444......", "....44rrrrrrrr44....", "...4rrrrrrrrrrrr4...", "..4rrwwrrrrrrwwrr4..",
      ".4rrwwwwrrrrwwwwrr4.", ".4rrwwwwrwwrwwwwrr4.", "4rrrrwwrwwwwrwwrrrr4", "4rrrrrrrwwwwrrrrrrr4",
      "2RwwrrrrrWWrrrrrwwR2", "2RRwRRRRRRRRRRRRwRR2", ".2RRCCCCCCCCCCCCRR2.", "..25cccccccccccc52..",
      "..5ccckkcccckkccc5..", "..5ccckhcccckhccc5..", "..5cqqccccccccqqc5..", "..5cccccckkcccccc5..",
      "..3CccccccccccccC3..", "...3CCCCCCCCCCCC3...", "....1nn133331nn1....", ".....11......11.....",
    ],
    low: [
      "......44444444......", "....44rrrrrrrr44....", "...4rrrrrrrrrrrr4...", "..4rrwwrrrrrrwwrr4..",
      ".4rrwwwwrrrrwwwwrr4.", ".4rrwwwwrwwrwwwwrr4.", "4rrrrwwrwwwwrwwrrrr4", "4rrrrrrrwwwwrrrrrrr4",
      "2RwwrrrrrWWrrrrrwwR2", "2RRwRRRRRRRRRRRRwRR2", ".2RRCCCCCCCCCCCCRR2.", "..25cccccccccccc52..",
      "..5cckcckcckcckcc5..", "..5ccckkcccckkccc5..", "..3CccccccccccccC3..", "...3CCCCCCCCCCCC3...",
      "....1nn133331nn1....", ".....11......11.....",
    ],
    joy: { 13: "..5cckcckcckcckcc5.." },
    baby: [
      "...44444444...", "..4rrrrrrrr4..", ".4rwrrrrrrwr4.", ".rrwwrwwrwwrr.", "4rrrrwwwwrrrr4", "2wwrrrWWrrrww2",
      "2RwRRRRRRRRwR2", ".RRCCCCCCCCRR.", ".25cccccccc52.", ".5ckkcccckkc5.", ".5ckhcccckhc5.", ".5cccckkcccc5.",
      "..3CCCCCCCC3..", "...n133331n...", "...1......1...",
    ],
    baby_low: [
      "...44444444...", "..4rrrrrrrr4..", ".rrwwrwwrwwrr.", "4rrrrwwwwrrrr4", "2wwrrrWWrrrww2", "2RwRRRRRRRRwR2",
      ".RRCCCCCCCCRR.", ".25cccccccc52.", ".5kcckcckcck5.", ".5ckkcccckkc5.", "..3CCCCCCCC3..", "...n133331n...",
      "...1......1...",
    ],
    baby_joy: { 8: ".25kkcccckk52.", 9: ".5kcckcckcck5.", 10: ".5cccccccccc5." },
    old: {
      9: "2RRwRRRRRRRRRRRRwRRXX", 10: ".XxxxxxxxxxxxxxxxxXxxX", 11: "..XXXzzzXXXXzzzXXX.XxxX",
      12: "..5ccckkcccckkccc5..Xx", 13: "..5ccckhcccckhccc5...X",
    },
    old_low: {
      9: "2RRwRRRRRRRRRRRRwRRXX", 10: ".XxxxxxxxxxxxxxxxxXxxX", 11: "..XXXzzzXXXXzzzXXX.XxxX",
      12: "..5cckcckcckcckcc5..Xx", 13: "..5ccckkcccckkccc5...X",
    },
  },
  ember_chick: {
    colors: { b: "#c9581f", c: "#fff0c2", h: "#ffffff", o: "#f58a2e", q: "#f58a5c", Y: "#e09a2c", y: "#ffcf4d", 1: "b",
      2: "Y", 3: "r", 4: "o", 5: "y" },
    look: [
      ".........33...........", ".......33rr33.........", "......3r3rr3r3........", "......3rroorr3........",
      ".....555oyyo555.......", "....5yyyyyyyyyy5......", "...5yyyyyyyyyyyy5.....", "..5yyyyyyyyyyyyyy5....",
      "..5yyyyyyyyyyyyyy5....", "..5yykkyyyyyykkyy5....", ".35yykhyybbyykhyy53...", "3r4yqqyybbbbyyqqy4r33.",
      "3royyyyyybbyyyyyyor3r3", "3rooyyccccccccyyoor3r3", "3rroyyccccccccyyorrro4", ".3roYyccccccccyYoroor3",
      "..3rYYyccccccyYYroor3.", "...32YYYYYYYYYY23443..", "....1b1b1221b1b1......", ".....1.1....1.1.......",
    ],
    low: [
      ".........33...........", ".......33rr33.........", "......3r3rr3r3........", "......3rroorr3........",
      ".....555oyyo555.......", "....5yyyyyyyyyy5......", "...5yyyyyyyyyyyy5.....", "..5yyyyyyyyyyyyyy5....",
      "..5yyyyyyyyyyyyyy5....", "..5ykyykyyyykyyky5..3.", ".35yykkyybbyykkyy533r3", "3r4yqqyybbbbyyqqy4r3r3",
      "3royyyyyybbyyyyyyorro4", "3rooyyccccccccyyooror3", ".33rYYyccccccyYYroor3.", "...32YYYYYYYYYY23443..",
      "....1b1b1221b1b1......", ".....1.1....1.1.......",
    ],
    joy: { 10: ".35ykyykybbykyyky53..." },
    baby: [
      ".....3333.......", "....3rrrr3......", "...555oo555.....", "...yyyyyyyy.....", "..5yyyyyyyy5....",
      ".5ykkyyyykky5...", ".5ykhyyyykhy5...", "34yqyybbyyqy433.", "3oyyyyyyyyyyo3r3", ".royccccccyoror3",
      ".3rYyccccyYror3.", "..3YYYYYYYY343..", "...b1b11b1b.....", "...1.1..1.1.....",
    ],
    baby_low: [
      ".....3333.......", "....3rrrr3......", "...555oo555.....", "..5yyyyyyyy5....", ".5kyykyykyyk5.3.",
      ".5ykkyyyykky53r3", "3oyyyyyyyyyyoro4", "3ooyccccccyooor3", ".3rYyccccyYror3.", "..3YYYYYYYY343..",
      "...b1b11b1b.....", "...1.1..1.1.....",
    ],
    baby_joy: { 6: ".5kyykyykyyk5..." },
    old: {
      5: "....5yyyyyyyyyy5.XX...", 6: "...XxxxxxxxxxxxxXxxX..", 7: "..XXXXXXXXXXXXXXXXxxX.",
      8: "..5yzzzyyyyyyzzzy5Xx..", 9: "..5yykkyyyyyykkyy5.X..",
    },
    old_low: {
      5: "....5yyyyyyyyyy5.XX...", 6: "...XxxxxxxxxxxxxXxxX..", 7: "..XXXXXXXXXXXXXXXXxxX.",
      8: "..5yzzzyyyyyyzzzy5Xx..", 9: "..5ykyykyyyykyyky5.X3.",
    },
  },

  // Bosses
  slime: {
    colors: { G: "#2f8f55", g: "#4cc46a", l: "#a6eba8", R: "#7a2030", r: "#f08a8a", S: "#8d8a94", s: "#f3ead2",
      w: "#f4f4ee", 1: "G", 2: "g" },
    look: [
      "...........2222...........", ".........22gggg22.........", ".......22gggggggg22.......",
      "......2gggggggggggg2......", ".....2gggggggggggggg2.....", "....2ggllgggggggggggg2....",
      "...2ggglgggggggggggggg2...", "...2gglggggggggggggggg2...", "..2ggGGGGggggggggGGGGgg2..",
      "..2ggGGGGggggggggGGGGgg2..", "..2ggwkkwggggggggwkkwgg2..", "..2ggwkkwggggggggwkkwgg2..",
      ".2gggggggggggggggggggggg2.", ".2gggggkkkkkkkkkkkkggggg2.", ".2ggggggkRRRRRRRRkgggggg2.",
      ".2gggggggkRrrrrRkggggggg2.", "2ggggggggggkkkkgggggggggg2", "2gggssssggggggggggglggggg2",
      "2gggsSSsggggggggggggggggg2", "1GggssssggggggggggggGgggG1", "1GGgsSssggGggggGgggGGGgGG1",
      "1GGGGGGGGGGGGGGGGGGGGGGGG1", ".1GGGG1GGGGG11GGGGG1GGGG1.", "..1111.11111..11111.1111..",
    ],
    mess: "puddle",
  },
  golem: {
    colors: { b: "#4f93d2", e: "#ffd84a", f: "#f7fbff", l: "#b5e0f7", O: "#4f9460", o: "#7bc48a", R: "#ab3b30",
      r: "#e2604f", W: "#a9b1c4", w: "#dfe4ee", Y: "#c4922c", 0: "f", 1: "O", 2: "A", 3: "o", 4: "W", 5: "R",
      6: "Y", 7: "w", 8: "r", 9: "y" },
    look: [
      "........8888888888........", "......99rrrrrrrrrr99......", "....39yyrrrRrrRrrryy93....",
      "...3oyyyyrRrrrrRryyyyo3...", "..3ooooyyyrrrrrryyyoooo3..", "..3oOwwwwwwwwwwwwwwwwOo3..",
      "...7wwwwwwwwwwwwwwwwww7...", "...7wkkkwwwwwwwwwwkkkw7...", "...7wkeekkwwwwwwkkeekw7...",
      "...7wwkkkkwwwwwwkkkkww7...", "...7wwwwwwwwwwwwwwwwww7...", "...4WWWWkkkkkkkkkkWWWW4...",
      ".3334WWWWWWWWWWWWWWWW4333.", "3oooAwwwwwwwwwwwwwwwwAooo3", "3oOoowwwAAAAAAAAAAwwwooOo3",
      "1OoOowwAAbbbbbbbbAAwwoOoO1", "9yyyywAAblbbbbbblbAAwyyyy9", "9yYyywAAbbbbbbbbbbAAwyyYy9",
      "6YyYywAAfbbfbbfbbfAAwyYyY6", "8rrrrwAAffffffffffAAwrrrr8", "8rRrrwwAAffffffffAAwwrrRr8",
      "5RrR5wwwAAAAAAAAAAwww7RrR5", "0ff04WWWWWWWWWWWWWWWW40ff0", "0fff0WWWWWWWWWWWWWWWW4fff0",
      ".0002AAAAA244442AAAAA2000.", "...2AAAAAA2....2AAAAAA2...", "....222222......222222....",
    ],
    mess: "shirt",
  },
  dragon: {
    colors: { c: "#f0dcb0", h: "#ffffff", p: "#8a2a3c", q: "#b5404a", r: "#d8472f", Y: "#c99a3f", y: "#f5d06a", 1: "p",
      2: "R", 3: "r", 4: "c" },
    look: [
      ".......4............4.......", "......4c4..........4c4......", "......4cc3333333333cc4......",
      ".1....4ccrrrrrrrrrrcc4....1.", "1p1...3rrrrrrrrrrrrrr3...1p1", "1pp1.3rrrrrrrrrrrrrrrr3.1pp1",
      "1pqp13rkkrrrrrrrrrrkkr31pqp1", "1pqqp1rykkkrrrrrrkkkyr1pqqp1", "1pqqqprrykrrrrrrrrkyrrpqqqp1",
      "1pqpqprrrrrrrrrrrrrrrrpqpqp1", "1pqpqqrrrrrkrrrrkrrrrrqqpqp1", "1pqpqqRrrrrrrrrrrrrrrRqqpqp1",
      "1pqpqqqrkkkkkkkkkkkkrqqqpqp1", "1pppqqqRhRhRhRRhRhRhRqqqppp1", ".1p1pqqRRRRRRRRRRRRRRqqp1p1.",
      "..11prrryyyyyyyyyyyyrrrp11..", "...3rrrryYYYYYYYYYYyrrrr3...", "..3rrrrryyyyyyyyyyyyrrrrr3..",
      "..3rRrrryYYYYYYYYYYyrrrRr3..", "..3rr3rrryyyyyyyyyyrrr3rr3..", "..4cc3rrryYYYYYYYYyrrr3cc4..",
      "...43rrrrryyyyyyyyrrrrr34...", "...3rrrRrrRRRRRRRRrrRrrr3...", "...3rrrrR2222222222Rrrrr3...",
      "...4c4c4c4........4c4c4c4...", "....4.4.4..........4.4.4....",
    ],
    mess: "dust",
  },
  hydra: {
    colors: { e: "#ffe27a", h: "#ffffff", P: "#6d55a8", p: "#9a7fdc", q: "#c4b0f0", W: "#d8cabc", w: "#f7efe4", 1: "k",
      2: "P", 3: "p", 4: "q", 5: "W", 6: "w", 7: "h" },
    look: [
      "............3333............", "...........3pppp3...........", "..........1pppppp1..........",
      ".........1kkppppkk1.........", "...3333..3pekppekp3..3333...", "..3pppp363pppppppp363pppp3..",
      ".6pkkpppw3pwwwwwwp3wpppkkp6.", "6wpekppww61khkkhk16wwppkepw6", "6wwpppppw6.3pppp3.6wpppppww6",
      "1kkkkpppp3.33333..3ppppkkkk1", "7hr1kppp3..3ppp3...3pppk1rh7", ".6wpppp34..4qqq4...43ppppw6.",
      "..63333q4..4qqq4...4q33336..", "....3ppp3..3ppp3...3ppp3....", "....3ppp4..3ppp3...4ppp3....",
      "....46565634qqq43356565466..", "....6wWwWw665656p5WwWwW5ww6.", "....6wWwWw6wWwWw65WwWwW5ww6.",
      ".....656566wWwWw6p56565www6.", ".....3ppppp65656ppppPP24qq4.", ".....4qqqqqqqqqqqqqqqq43qq4.",
      ".....3ppppppppppppppPP2ppp3.", ".....3pppppppppppppPPP2ppp3.", "....6w4qqqqqqqqqqqqqq4w6q4..",
      "....6ww2PPPpPPPPPPPP2ww64...", "....5WWW22PPPPPPPP22WWW5....", ".....555552222222255555.....",
    ],
    mess: "sock",
  },
  kraken: {
    colors: { A: "#7a839a", a: "#a4adbf", B: "#2f66a8", b: "#4a90d9", c: "#cfd0d8", e: "#ffe27a", F: "#cfe6f7",
      h: "#ffffff", m: "#dfe4ee", n: "#9a6a3c", R: "#8f2f28", r: "#e2604f", s: "#a9d5f5", w: "#f4f1ec", 1: "B",
      2: "b", 3: "A", 4: "a", 5: "F", 6: "m", 7: "r", 8: "w", 9: "h" },
    look: [
      "...888......................", "..8www8..............7777...", ".8wwwww8............7rrrr77.",
      "8wwcccww8.22222222..7rRRrrr7", "8wwcnnww82bbbbbbbb2.7rrrr7r7", "8wwcncww2bbssbbbbbb27rrrrrr7",
      ".8wwwww2bbsbbbbbbbbb2rrrr77.", "..8www2bbbbbbbbbbbbbb2777...", "...8882bbbbbbbbbbbbbb2222...",
      "..2bbb2bkkbbbbbbbbkkb2bbb2..", "..2bbb2beekkbbbbkkeeb2bbb2..", "..2bbb2beekhbbbbkheeb2bbb2..",
      "..2bsb2bbbbbbbbbbbbbb2bsb2..", "..2bbb2bbbkkkkkkkkbbb2bbb2..", "...2bb2bbkbbbbbbbbkbb2bb2...",
      "...2b999bbbbbbbbbbbbb2sb2...", "...29hhh9b99bbbbbbb991999...", ".669hhhhh9hh9922669hh9hhh96.",
      "6m9hhhFhhhhhh2bb29hhhhhFh9m6", "4aa9hFFhhFhhh2bbb29hFhhh9aa4", ".4aa955995999a2bbs295999aa4.",
      ".4aaaaaaaaaaaaa2bb2aaaaaaa4.", ".4aaaaaaaaaaaa22sb2aaaaaAA3.", ".3AAAAAAAAAAA2bbbb2AAAAAAA3.",
      "..33AAAAAAAAA2bbb2AAAAAA33..", "....33333333332223333333....",
    ],
    mess: [".www....", "wcccw.rr", ".www..rr"],
  },
  snooze_clock: {
    colors: { 1: "#f4f1ec", B: "#3d5aa0", b: "#5a7fd0", c: "#fbeedd", G: "#c08e2a", g: "#ffc53d", h: "#ffffff",
      L: "#d9b48a", p: "#f0a08a", q: "#6b452a", R: "#8f2f28", r: "#e2604f", Y: "#a8622a", y: "#d98a3d", 2: "b",
      3: "Y", 4: "G", 5: "y", 6: "g", 7: "h" },
    look: [
      "............22222...77......", "...........2bbbbb227hh7.....", "...666....2bbbbbbb7hhhh76...",
      "..6ggg6..2bbbBbbbb7hhhh7g6..", ".6gGggg6777777777777hh7gGg6.", "6gGgggg7hhhhhhhhhhhh77gggGg6",
      "6gggggg7hhhhhhhhhhhh7gggggg6", "4GGGGGGG777777777777GGGGGGG4", ".43YY345yyyyyyyyyyyy543YY34.",
      "...33.5yyyccccccccyyy5.33...", ".....5yqyccccccccccyqy3.....", "....5yyycccccqccccccyyY3....",
      "....5yyccccccqcccccccyY3....", "...5yyyLLLLccqcccLLLLyYY3...", "...5yychkkhccqccchkkhcYY3...",
      "...5yyqqhhcccRRccchhqqYY3...", "...5yycccccccRRcccccccYY3...", "...5yycccccccccqccccccYY3...",
      "...5yyccppccccccqcppccYY3...", "...5yyyccccckkkkcccccYYY3...", "....5yyyqccckrrkcccqYYY3....",
      "....3YyyycccckkccccYYYY3....", ".....3YYyycccqqcccYYYY3.....", "......3YYYYYYYYYYYYYY3......",
      ".....333YYYYYYYYYYYY333.....", "....3YYY33YYYYYYYY33YYY3....", "....3YYYY3333333333YYYY3....",
      ".....3333..........3333.....",
    ],
    mess: [".bbbbb.", "b1bbb1b", ".bbbbb."],
  },
  cable_spider: {
    colors: { D: "#3b4160", d: "#5a6180", E: "#ffd0c8", e: "#ff5a4a", g: "#58b368", r: "#d9503f", u: "#4a90d9",
      W: "#b4b4c4", w: "#eceaf0", y: "#ffc53d", 1: "D", 2: "u", 3: "g", 4: "d", 5: "W", 6: "r", 7: "w", 8: "y" },
    look: [
      "....8.8..............8.8....", "...8y8y8............8y8y8...", "...7y8y8............8y8y7...",
      "..7wwww7............7wwww7..", "..7wwww7............7wwww7..", "...5WW5..............5WW5...",
      "...655r6............6r556...", "...6rrr6............6rrr6...", "....6rrr6.44444444.6rrr6....",
      ".....6rrr4yydddddy4rrr6.....", ".....6rrrrdyyddyyddrrr6.....", "......64drrrdyyddrrd16......",
      "....444ddddrrrrrrrddD144....", "...4dd4dkkkddddddkkkD1dd4...", "..4dd4dddeekkddkkeedDD1dd4..",
      "..4dd4dddeeEkddkEeeDDD1dd4..", ".4ddd4dddeeeddddeeeDDD1ddd4.", "4ddd4.4dddddddddddDDD1.4ddd4",
      "4dd4.24dddkkkkkkkkDDD12.4dd4", "4dd4.2u1DdkwkwwkwkDD1u2.4dd4", "4dd42uuu1DDkkkkkkDD1uuu24dd4",
      "45542uuu21DDDDDDDD12uuu24554", "5WW5255235111111115325525WW5", "7ww75WW55WW5....5WW55WW57ww7",
      "7ww77ww77ww7....7ww77ww77ww7", "8yy87ww77ww7....7ww77ww78yy8", ".88.8yy88yy8....8yy88yy8.88.",
      ".....88..88......88..88.....",
    ],
    mess: ["....ww..", "uu..wwyy", ".uuuww.."],
  },
  bin_troll: {
    colors: { A: "#667087", a: "#8d98ac", e: "#ffe27a", G: "#64804a", g: "#8aa86a", h: "#ffffff", m: "#c3cbd9",
      n: "#a7c285", Y: "#c08e2a", y: "#ffd84a", 1: "G", 2: "A", 3: "g", 4: "a", 5: "m", 6: "y" },
    look: [
      "............2222............", "...........2AAAA2...........", "........5552A22A2555........",
      "......55mmmm2mm2mmmm55......", "....55mmmmmmmmmmmmmmmm55....", "...5mmaaaaaaaaaaaaaaaamm5...",
      "...2AAAAAAAAAAAAAAAAAAAA2...", "....22222222222222222222....", "......3gggggggggggggg3......",
      ".....3gggggggggggggggg3.....", ".33..3gkkggggggggggkkg3..33.", "3gg333geekkggnnggkkeeg333gg3",
      "3gGgg3gekhggnnnnggkheg3ggGg3", ".3gG3ggggggnnnnnngggggg3Gg3.", "..3g3ggggggGnnnnGgggggg3g3..",
      "...33g333kkk66kkkkk333g33...", "....53ggg356yy66553ggg35....", "...53gggg3mm6yyy6m3gggg35...",
      "...43gGgG1aa6yYyy61GgGg34...", "....43131aa6yy66y6a13134....", "....4aaAaaa6y6aa6AaaaAa4....",
      "....4aaAaaaA6aaaaAaaaAa4....", "....2AAAAAAAAAAAAAAAAAA2....", "....4aaAaaaAaaaaaAaaaAa4....",
      "....4aaAaaaAaaaaaAaaaAa4....", ".....4aAaaaAaaaaaAaaaA2.....", ".....2AAAAAAAAAAAAAAAA2.....",
      "......2222222222222222......",
    ],
    mess: ["..Y..", ".yyy.", "yy.yy", "y...y"],
  },
  couch_ogre: {
    colors: { e: "#ffe27a", h: "#ffffff", l: "#eaa57e", n: "#5a3a24", Q: "#b0603f", q: "#d98a62", R: "#9a4a34",
      r: "#c26a4a", T: "#7a1f2c", t: "#e2604f", 1: "k", 2: "n", 3: "R", 4: "Q", 5: "r", 6: "q" },
    look: [
      ".....553555553555553555.....", "....5rrRrrrrrRrrrrrRrrr5....", "...5rrrRrrrrrRrrrrrRrrrr5...",
      "...5rrrRrrrrrRrrrrrRrrrr5...", "...5rrrRrrrrrRrrrrrRrrrr5...", "...3RRRkkkRRRRRRRRkkkRRR3...",
      "...5rrrRkkkkrRrrkkkkrrrr5...", "...5rrrReekkrRrrkkeerrrr5...", "...5rrrReekkrRrrkkeerrrr5...",
      "..555rrRrrrrrRrrrrrRrrr555..", ".5rrr5RRRRRRRRRRRRRRRR5rrr5.", "5rrrr5rRrrrrrRrrrrrRrr5rrrr5",
      "5rllr511111111111111115rllr5", "5rrrr5kkkkkkkkkkkkkkkk5rrrr5", "5rRrr5hhkhhkkhhkkhhkhh5rrRr5",
      "5rRrr5hTkhTTTTTTTThkTh5rrRr5", "5rrrr5TTTTttttttttTTTT5rrrr5", "5rRrr5ThTTttttttttTThT5rrRr5",
      "5rRrr566666666666666665rrRr5", "5rrrr5qqqqqqqqqqqqqqqq5rrrr5", "5rRrr5llllllllllllllll5rrRr5",
      "5rRRr5qqqqqqqqqqqqqqqq5rRRr5", "3RRRR3QqqqqqqQQqqqqqqQ3RRRR3", ".3333QQQQQQQQQQQQQQQQQQ3333.",
      "....24444444444444444442....", "....2nn2............2nn2....", ".....22..............22.....",
    ],
    mess: [".rrrr.", "rrRRrr", ".rrrr."],
  },
  mail_mimic: {
    colors: { b: "#4a90d9", g: "#7c86a0", h: "#ffffff", l: "#ffdb7a", R: "#7a1f2c", r: "#d9503f", W: "#cfc6bf",
      w: "#fbf6ee", Y: "#b97f1c", y: "#f2b632", 1: "g", 2: "Y", 3: "r", 4: "y", 5: "w" },
    look: [
      ".............55555555......", ".....55555555wwwwwwww5.....", "....5wwwwwww5wbbwwrrw53333.",
      "....5wrwwbbw5wwwwwrrw3rrrr3", "....544444444444444443rrrr3", "...44yyyyyyyyyyyyyyyy3rrr3.",
      "..4yyyyllllllllllllyy1g13..", ".4yyyyyyyyyyyyyyyyyyy1g14..", ".4yyyyyyyyyyyyyyyyyyy1g14..",
      "4yykkkyyyyyyyyyyyyyyk1g1y4.", "4yyyhkkkyyyyyyyyyykkk1g1y4.", "4yyyhhkkyyyyyyyyyykkhh1yy4.",
      "4yyyhhhyyyyyyyyyyyyhhhyyy4.", "4yyyyyyyyyyyyyyyyyyyyyyyy4.", "4ykkkkkkkkkkkkkkkkkkkkkky4.",
      "4ykwkwwkwwkwwwwkwwkwwkwky4.", "4ykRkRkR5555555555RkRkRky4.", "4ykRRRR5wwwwwwwwww5RRRRky4.",
      "4ykwkRR5wWwwwwwwWw5RRkwky4.", "4ykwwkw5wwWwwwwWww5wkwwky4.", "4yykkkk5wwwWrrWwww5kkkkyy4.",
      "4yyyyyy5wwwwrrwwww5yyyyyy4.", "2YYYYYY5wwwwwwwwww5YYYYYY2.", "2YYYYYY5wwwwwwwwww5YYYYYY2.",
      ".222222255555555552222222..", "........1gggggggg11........", "........1gggggggggg1.......",
      ".........1111111111........",
    ],
    mess: ["wwwwwww", "wWwwwWw", "wwWrWww", "wwwwwww"],
  },
  crumb_king: {
    colors: { A: "#75635e", a: "#a08d86", b: "#4a90d9", C: "#a87a3f", c: "#d9a865", e: "#ffe27a", h: "#ffffff",
      l: "#e0cfc2", n: "#6b452a", p: "#f0a3ab", V: "#7f1f2c", v: "#b3313f", Y: "#c08e2a", y: "#ffc53d", 0: "l",
      1: "k", 2: "n", 3: "A", 4: "V", 5: "a", 6: "C", 7: "v", 8: "Y", 9: "c", u: "h", x: "y", z: "p" },
    look: [
      "........x..x.xx.x..x........", "......5xyxxyxyyxyxxyx5......", "....55axyyyyyyyyyyyyxa55....",
      "...5aaaxyryybbbbyyryxaaa5...", "..5aapp8YYYYYYYYYYYY8ppaa5..", "..5appp58888888888885pppa5..",
      ".5aapp5aaaaaaaaaaaaaa5ppaa5.", "..5ap5aaaaaaaaaaaaaaaa5pa5..", "..5aa1kkkaaaaaaaaaakkk1aa5..",
      "...5a5aekkaaaaaaaakkea5a5...", "....5aaeekaaallaaakeeaa5....", "....5aaeeaaallllaaaeeaa5z...",
      "....3AaaaaaalpplaaaaaaA3pz..", "...7v3Aaalllllllllla99994pz.", "...75555allkkkkkkll9cccc9pz.",
      "...5aaaa5llhhkkhhl9cncccc9z.", "...5aaaaa50uu11uu09555cnc9z.", "...75aaaa5llllllll5aaa5cc9z.",
      "...7v5555llllllll5aaaa5c9pz.", "....7v5aalllllllll555529ppz.", ".....75aallllllllllAA34ppz..",
      "...99993999999l999999929z...", ".92cccc9cccccc9cccccccnc999.", "9cncccccccnccccccnccccccccc9",
      "9cccncccccccccccccccnccccnc9", "6CCCCCCCCCCCCCCCCCCCCCCCCCC6", ".66666666666666666666666666.",
    ],
    mess: [".cc....", "cCc..c.", "ccc.ccC"],
  },
  doomscroll_eye: {
    colors: { C: "#3a93c8", c: "#6fd6f0", D: "#4a5078", d: "#2b2f4a", h: "#ffffff", I: "#b02a70", i: "#ff5aa0",
      l: "#c8f4ff", r: "#ff4a4a", S: "#d99a3d", s: "#ffd27a", v: "#8d6cc9", W: "#d5e4f5", x: "#3a2a5a", 1: "d",
      2: "W", 3: "S", 4: "r", 5: "s", 6: "h" },
    look: [
      "....................4444....", "...................4rrrr4...", ".......111111111114rrhhrr4..",
      "......1ddddddddddd4rrrhrr4..", ".....1dDDDDDDDDDDD4rrrhrr4..", ".....1ddddddddddddd4rrrr4...",
      ".....1ddcccccccccccc4444....", ".....1ddclllllccccccdd1.....", "...551ddcccxxxxxxcccdd155...",
      "..5ss1ddcxxxxxxxxxxcdd1ss5..", "..5ss1ddxxxxxxxxxxxxdd1ss5..", "..5ss1ddkkkkkkkkkkkkdd1ss5..",
      ".5sss1d6hhhhiiiihhhW2d1sss5.", "5ssss1d6rhhihhkiihhr2d1ssss5", "3SSss1d6hhhihkkkihWW2d1ssSS3",
      "5ssss1d6hrhikkkkIhrW2d1ssss5", "3SSss1d6hhhiikkIIWWW2d1ssSS3", ".5sss1dd2WrhIIIIWrW2dd1sss5.",
      "..5551ddC2WWWWWWWW2Cdd1555..", ".....1ddvv22WWWW22vvdd1.....", ".....1ddvhhh2222vrrvdd1.....",
      ".....1ddvxxxxvvvvrrvdd1.....", ".....1ddvvvvvvvvvvvvdd1.....", ".....1dddddddddddddddd1.....",
      ".....1dddddDDDDDDddddd1.....", "......1dddddddddddddd1......", ".......11111111111111.......",
    ],
    mess: [".rrr.", "rrhrr", "rrhrr", ".rrr."],
  },
  thirsty_plant: {
    colors: { B: "#8a662e", b: "#c49a4a", e: "#ffe27a", G: "#63802f", g: "#8fae4a", l: "#bcd06a", M: "#8f2550",
      m: "#d9487a", n: "#5a3a24", O: "#94492a", o: "#c9703f", q: "#e09a68", t: "#f59bb0", w: "#fff8e6", 1: "G",
      2: "M", 3: "g", 4: "O", 5: "l", 6: "b", 7: "o", 8: "q", 9: "w" },
    look: [
      "......3333333333333333......", "....33gggggggggggggggg33....", "...3gggggggggggggggggggg3...",
      "...3gkkggggggggggggggkkg3...", "..3ggekkkggggggggggkkkegg3..", "..3gGeekkggggggggggkkeeGg3..",
      "..3ggeeeggGggggggGggeeegg3..", "..5llllllllllllllllllllll5..", "..9wmwmmwmmwmwwmwmmwmmwmw9..",
      "..2MwMMwMMwMMMMMMwMMwMMwM2..", "..2MMMttttttttttttttttMMM2..", "..2MwMMwMMwMMwwMMwMMwMMwM2..",
      "..9wmwmmwmmwmwwmwmmwmmwmw9..", "..5llllllllllllllllllllll5..", "...3gggggggggggggggggggg3...",
      "....1GGGGGGGGGGGGGGGGGG1....", ".....111111111111111111.....", "...666bbbbb1GgGG1bbbbb666...",
      "..6bbb8888888888888888bbb6..", ".6bBb8qqqqqqqqqqqqqqqq8bBb6.", "6bbBb7oooooooooooooooo7bBbb6",
      "6bBb64OOOOOOOOOOOOOOOO46bBb6", "6bb6..7oooonooooooooO4..6bb6", "6b6...7ooonnooooooOoO4...6b6",
      ".6.....7ooonnooooooO4.....6.", ".......7oooonoooooOO4.......", "........4OOOOOOOOOO4........",
      ".........4444444444.........",
    ],
    mess: ["bb....", "bBbb..", ".bBBbb"],
  },
};

const BAND = { x: "#e0483e", X: "#94261f", z: "#f4f4f8" };   // the old master's headband (light, dark) and brows
// The picture `grid` with some rows of its own ("fox_joy"). The headband's knot hangs out to the right: those rows
// are longer, and all others get as wide.
function changeRows(grid, rows) {
  const width = Math.max(grid[0].length, ...Object.values(rows).map((row) => row.length));
  return grid.map((row, y) => (rows[y] || row).padEnd(width, "."));
}
// Both changes at once: the pixels in which `look` and `old` differ are put over `joy`.
const bandOver = (joy, look, old) => old.map((row, y) => [...row].map((c, x) => c === (look[y][x] || ".") ? joy[y][x] || "." : c).join(""));

// The same face with closed eyes, for blinking. Every pet's open eye is "kk" above "kh" (the highlight on either side):
// the lid closes from above, only the lower row stays dark. A ring around the eye closes with it.
function closeEyes(grid, ring = "") {
  const out = grid.map((row) => [...row]);
  grid.forEach((row, y) => [...row].forEach((_, x) => {
    if (row.slice(x, x + 2) !== "kk" || !["kh", "hk"].includes(grid[y + 1]?.slice(x, x + 2))) return;
    for (let v = y - 2; ring && v < y + 4; v++) {
      for (let u = x - 2; u < x + 4; u++) if (out[v]?.[u] === ring[0]) out[v][u] = ring[1];
    }
    out[y][x] = out[y][x + 1] = ring ? ring[1] : row[x - 1];   // the color next to the eye
    out[y + 1][x] = out[y + 1][x + 1] = "k";
  }));
  return out.map((row) => row.join(""));
}

const BOSS_MESS = {};   // picture of the boss -> picture of its mess
for (const [name, { colors, look, low, joy, baby, baby_low, baby_joy, old, old_low, ring, mess }] of Object.entries(CREATURES)) {
  const add = (key, grid) => {
    SPRITES[key] = grid;
    SPRITE_COLORS[key] = palette;
  }, palette = withEdges({ ...colors, ...(old && BAND) });
  add(name, look);
  if (low) {   // a pet
    const happy = changeRows(look, joy), master = changeRows(look, old);
    add(name + "_low", low);
    add(name + "_joy", happy);
    add(name + "_baby", baby);
    add(name + "_baby_low", baby_low);
    add(name + "_baby_joy", changeRows(baby, baby_joy));
    add(name + "_old", master);
    add(name + "_old_low", changeRows(low, old_low));
    add(name + "_old_joy", bandOver(happy, look, master));
    add(name + "_blink", closeEyes(look, ring));
    add(name + "_baby_blink", closeEyes(baby, ring));
    add(name + "_old_blink", closeEyes(master, ring));
  }
  if (Array.isArray(mess)) add(name + "_mess", mess);
  if (mess) BOSS_MESS[name] = Array.isArray(mess) ? name + "_mess" : "st_" + mess;
}
