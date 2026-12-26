// Kwesto – the interface: the two painted pictures of the statistics page (stats.js puts them in): the journey, your
// way through the whole game as a land, and the gold. Each is one <canvas>, one cell of it is 2 screen pixels.
// They are painted for the width they get, so after a change of it they are painted again (drawPictures in stats.js).

const CELL = 2, JOURNEY_SKY = 80, JOURNEY_STRIP = 6;   // cells: the picture's height, and the strip with the bosses below it
const JOURNEY_FREE = 14;                     // cells on the right that are still to come: the hero stands at their edge
const JOURNEY_LOW = 6, JOURNEY_HILL = 48;    // cells: the land at 0 % and what 100 % puts on top
const NIGHT_LAND = { turf: "#2a1530", soil: "#1f0f24", sky: "#14081a" };   // what is still to come
const STRIP = { back: "#0a0305", fled: "#5a3a3e", gold: "#ffcf4a", silver: "#ccd3e0", bronze: "#cf8a55", mark: "#ffc53d" };

const dayNumber = (iso) => Date.UTC(+iso.slice(0, 4), +iso.slice(5, 7) - 1, +iso.slice(8, 10)) / 864e5;   // days since 1970
const isoOf = (number) => new Date(number * 864e5).toISOString().slice(0, 10);
const seasonOf = (iso) => ["winter", "spring", "summer", "autumn"][Math.floor(iso.slice(5, 7) % 12 / 3)];   // like season() on the server
// How many cells fit into the picture's box.
const cellsIn = (canvas) => Math.max(60, Math.floor(canvas.parentElement.clientWidth / CELL));

function sizeCanvas(canvas, width, height) {
  canvas.width = width;
  canvas.height = height;
  canvas.style.width = width * CELL + "px";
  return canvas.getContext("2d");
}

// A picture from sprites.js painted into the canvas, its upper left corner at x, y.
function paintSprite(ctx, name, x, y) {
  const colors = stageColors({ ...COLORS, ...SPRITE_COLORS[name] });
  SPRITES[name].forEach((row, dy) => [...row].forEach((char, dx) => {
    if (!colors[char]) return;
    ctx.fillStyle = colors[char];
    ctx.fillRect(x + dx, y + dy, 1, 1);
  }));
}

// Which days a picture shows, as places in its list of n days: a to b, z = the day at its right edge (after b: days
// still to come). year: "2027", or "" for the whole game.
function shownDays(first, n, year) {
  if (!year) return { a: 0, b: n - 1, z: n - 1 };
  const from = dayNumber(first), z = dayNumber(year + "-12-31") - from;
  return { a: Math.max(0, dayNumber(year + "-01-01") - from), b: Math.min(n - 1, z), z };
}

// ------------------------------------------------------------------ The journey
// Paints it and returns what the page needs to know about it: at(x) = the days and numbers of a column, ground(x) = the
// height of the land there, hero = the hero's column, null in a year that is over, and point(x), which marks a column
// (after a tap). page: the pauses, the outage days, the bosses' ends and the year to show.
function paintJourney(canvas, journey, page) {
  const { rates } = journey, n = rates.length, from = dayNumber(journey.first), W = cellsIn(canvas);
  const { a, b, z } = shownDays(journey.first, n, page.year), today = b === n - 1;
  const X = page.year ? Math.max(2, Math.round((b - a + 1) * W / (z - a + 1))) : W - JOURNEY_FREE;   // what comes after it is dark
  const ctx = sizeCanvas(canvas, W, JOURNEY_SKY + JOURNEY_STRIP), H = JOURNEY_SKY;
  const dayAt = (x) => Math.min(b, Math.max(a, a + Math.round(x * (b - a) / (X - 1))));
  const placeOf = (iso) => Math.min(n - 1, Math.max(0, dayNumber(iso) - from));   // something from today: at the last day
  const here = (iso) => placeOf(iso) >= a && placeOf(iso) <= b;
  const columnOf = (iso) => Math.round((placeOf(iso) - a) * (X - 1) / Math.max(1, b - a));
  // Before the first quest was due there is no rate: the land starts as high as the first one
  const first = rates.find((r) => r !== null) ?? 50, rate = rates.map((r) => r ?? first);
  const land = Array.from({ length: W }, (_, x) => JOURNEY_LOW + Math.round(rate[dayAt(x)] / 100 * JOURNEY_HILL));

  // The sky changes slowly: it follows the mean of about two weeks, and no stretch of it is narrower than 12 cells
  const sky = Array.from({ length: X }, (_, x) => {
    const i = dayAt(x), part = rate.slice(Math.max(0, i - 7), i + 8), mean = part.reduce((a, b) => a + b, 0) / part.length;
    return mean >= 72 ? 3 : mean >= 50 ? 2 : 1;
  });
  for (let x = 1, start = 0; x < X; x++) {
    if (sky[x] === sky[x - 1]) continue;
    if (x - start < 12) sky[x] = sky[x - 1]; else start = x;
  }
  const skies = STAGE_SKY.map((bands) => stageColors(bands)), night = stageColors(NIGHT_LAND), strip = stageColors(STRIP);
  const seasons = Object.fromEntries(Object.entries(STAGE_SEASONS).map(([key, s]) => [key, stageColors({ turf: s.turf, soil: s.soil })]));
  const { edge } = stageColors({ edge: "#ffffff" });   // only a few tones: sky and land may share one, a light line parts them
  for (let x = 0; x < W; x++) {
    const [left, right] = [x - 1, x + 2].map((at) => skies[sky[Math.min(X - 1, Math.max(0, at))]]);
    for (let y = 0; x < X && left !== right && y < H; y++) {   // the edge between two skies is dithered, pixel by pixel
      ctx.fillStyle = ((x + y) % 2 ? right : left)[Math.min(3, Math.floor(y / 15))];
      ctx.fillRect(x, y, 1, 1);
    }
    for (let band = 0; x < X && left === right && band < 4; band++) {   // elsewhere four pieces are enough
      ctx.fillStyle = left[band];
      ctx.fillRect(x, band * 15, 1, band < 3 ? 15 : H - 45);
    }
    if (x >= X) {
      ctx.fillStyle = night.sky;
      ctx.fillRect(x, 0, 1, H);
    }
    const { turf, soil } = x < X ? seasons[seasonOf(isoOf(from + dayAt(x)))] : night;
    ctx.fillStyle = soil;
    ctx.fillRect(x, H - land[x], 1, land[x]);
    ctx.fillStyle = turf;
    ctx.fillRect(x, H - land[x], 1, 3);
    if (x < X && (x * 7 + 3) % 11 === 0) ctx.fillRect(x, H - land[x] - 1, 1, 1);
    if (edge !== "#ffffff" && x < X) {
      ctx.fillStyle = edge;
      ctx.fillRect(x, H - land[x], 1, 1);
    }
  }

  // What stands on the way, the most important first: each needs a place of its own and moves a little for it.
  const ground = (x, width = 1) => Math.min(...land.slice(Math.max(0, x), Math.min(W, x + width)));
  const taken = [];
  const place = (name, x, width) => {
    const spot = [0, 6, -6, 10, -10, 14, -14].map((d) => x + d).find((left) => left >= 0 && left + width < X - (today ? 14 : 0) &&
      taken.every(([a, b]) => left + width < a || left > b));
    if (spot === undefined) return null;
    taken.push([spot, spot + width]);
    const top = H - ground(spot, width) - SPRITES[name].length + 1;
    paintSprite(ctx, name, spot, top);
    return [spot, top];
  };
  if (b - a > 6) {   // the best 7 days of what is shown
    let best = Math.max(a, 7);
    for (let i = best; i <= b; i++) if (rate[i] > rate[best]) best = i;
    place("st_flag", columnOf(isoOf(from + best)), 6);
  }
  let level = 1;
  for (const [day, now, died] of journey.levels) {
    if (!died && Math.floor(now / 10) > Math.floor(level / 10)) {   // a sign at level 10, 20, 30 …, the first time
      const at = here(day) && place("jr_sign", columnOf(day) - 4, 9);
      if (at) paintNumber(ctx, Math.floor(now / 10) * 10, at[0] + 1, at[1] + 1);
    }
    level = Math.max(level, now);
  }
  const longOnes = (days, name) => days.forEach((day, i, all) => {   // something stands there from three days in a row on
    const next = (k) => all[i + k] && dayNumber(all[i + k]) === dayNumber(day) + k;
    if (next(1) && next(2) && !next(-1) && dayNumber(day) >= from && here(day)) place(name, columnOf(day) - 3, 9);
  });
  longOnes(page.pauses, "jr_tent");
  longOnes(page.outages, "jr_pole");
  journey.levels.filter((l) => l[2] && here(l[0])).forEach(([day]) => place("jr_grave", columnOf(day) - 3, 7));

  // The strip below: every boss on its day, in the color of its medal
  ctx.fillStyle = strip.back;
  ctx.fillRect(0, H, W, JOURNEY_STRIP);
  for (const [day, medal] of page.ends) {
    if (!here(day)) continue;
    ctx.fillStyle = strip[medal || "fled"];
    ctx.fillRect(Math.max(0, Math.min(X - 2, columnOf(day))), H + (medal ? 1 : 3), 2, medal ? 4 : 1);
  }
  // The finished picture is kept, so a tap only draws its line on it and not the whole land again
  const plain = document.createElement("canvas");
  [plain.width, plain.height] = [canvas.width, canvas.height];
  plain.getContext("2d").drawImage(canvas, 0, 0);
  const point = (x) => {
    ctx.drawImage(plain, 0, 0);
    ctx.fillStyle = strip.mark;
    for (let y = 0; y < H; y += 3) ctx.fillRect(x, y, 1, 2);
  };
  const at = (x) => {
    const i = dayAt(x), last = isoOf(from + i), since = isoOf(from + Math.max(0, i - 6));
    return { first: since, last, rate: rates[i], level: journey.levels.filter((l) => l[0] <= last).at(-1)?.[1] ?? 1,
      bosses: page.ends.filter(([day, medal]) => medal && day >= since && day <= last).length };
  };
  return { at, ground, point, hero: today ? Math.max(0, Math.min(X - 14, W - 16)) : null, end: X };
}

function paintNumber(ctx, number, x, y) {
  ctx.fillStyle = stageColors({ ink: "#2a1a1c" }).ink;
  [...String(number)].forEach((digit, i) => TINY_DIGITS[digit].forEach((row, dy) => [...row].forEach((char, dx) => {
    if (char === "x") ctx.fillRect(x + i * 4 + dx, y + dy, 1, 1);
  })));
}

// The hero walks the last bit of the way, step by step on the land. Reduced motion: it stands there already.
let heroWalk = null;
function walkHero(el, picture, walk) {
  clearTimeout(heroWalk);
  el.hidden = picture.hero === null;
  if (el.hidden) return;
  const stand = (x) => {
    el.style.left = x * CELL + "px";
    el.style.bottom = (picture.ground(x + 5, 6) + JOURNEY_STRIP - 1) * CELL + "px";
  };
  const step = (left) => {
    stand(Math.max(0, picture.hero - left * 4));
    if (left) heroWalk = setTimeout(step, 140, left - 1);
  };
  step(walk && !isCalm() ? 5 : 0);
}

// ------------------------------------------------------------------ The gold
function paintGold(canvas, all, year) {   // days still to come stay empty
  const { a, b, z } = shownDays(all.first, all.days.length, year), days = all.days.slice(a, b + 1);
  const W = cellsIn(canvas), H = 46, ctx = sizeCanvas(canvas, W, H + 2), top = Math.max(1, ...days);
  const X = Math.max(2, Math.round(days.length * W / (z - a + 1)));
  const { gold, light } = stageColors({ gold: "#d1952a", light: "#ffcf4a" });
  for (let x = 0; x < X; x++) {
    const height = Math.round(Math.max(0, days[Math.round(x * (days.length - 1) / (X - 1))]) / top * H);   // debts: nothing there
    ctx.fillStyle = gold;
    ctx.fillRect(x, H - height, 1, height);
    ctx.fillStyle = light;
    ctx.fillRect(x, H - height, 1, 2);
    if (x % 5 === 0 && height > 8) ctx.fillRect(x, H - height + 5 + x % 3, 1, 1);
  }
}
