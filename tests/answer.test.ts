import { test } from "node:test";
import assert from "node:assert/strict";
import { answerFor } from "../lib/answer";
import { analyzeSite, type SiteReport } from "../lib/score";
import { makeAtlas, north } from "./fixtures";

const SITE: [number, number] = [-100, 40];
const [LON, LAT] = SITE;
const at = (subs: { at: [number, number]; kv: number }[], plants: { at: [number, number]; mw: number }[] = []) =>
  analyzeSite(makeAtlas({ subs, plants }), LON, LAT, 25);

test("small loads only need a substation close by", () => {
  assert.equal(answerFor(at([{ at: north(SITE, 2), kv: 69 }]), 3).level, "yes");
  assert.equal(answerFor(at([{ at: north(SITE, 6), kv: 69 }]), 3).level, "maybe");
  assert.equal(answerFor(at([]), 3).level, "no");
});

test("bigger loads need a stronger substation, the same bar as the building types", () => {
  const r = at([{ at: north(SITE, 1), kv: 138 }]);
  assert.equal(answerFor(r, 8).level, "yes");
  assert.equal(answerFor(r, 30).level, "yes");
  assert.equal(answerFor(r, 80).level, "no");
  assert.equal(answerFor(at([{ at: north(SITE, 1), kv: 69 }]), 30).level, "no");
});

test("a very big load wants extra high voltage and power plants nearby", () => {
  const strong = at([{ at: north(SITE, 1), kv: 345 }], [{ at: north(SITE, 8), mw: 2000 }]);
  assert.equal(answerFor(strong, 100).level, "yes");
  const noPlants = at([{ at: north(SITE, 1), kv: 345 }]);
  assert.equal(answerFor(noPlants, 100).level, "maybe");
});

test("without published capacity the answer says it is a rule of thumb", () => {
  const a = answerFor(at([{ at: north(SITE, 1), kv: 138 }]), 5);
  assert.equal(a.basis, "rule");
  assert.match(a.source.text, /OpenStreetMap/);
});

// A site whose utility publishes 6 MW of spare capacity on a line within half a mile
function withCapacity(r: SiteReport, mw: number): SiteReport {
  const hit = { mw, mi: 0.2, kv: 13, circuit: "TEST_1", sub: "Testville", subKv: "", utility: { id: "SCE", name: "Southern California Edison", source: "SCE Integration Capacity Analysis", url: "https://drpep.sce.com/drpep/" } };
  return { ...r, capacity: { nearest: hit, best: hit } } as SiteReport;
}

test("the utility's own number decides where it is published", () => {
  const r = withCapacity(at([{ at: north(SITE, 1), kv: 138 }]), 6);
  const fits = answerFor(r, 5);
  assert.equal(fits.level, "yes");
  assert.equal(fits.basis, "map");
  assert.match(fits.why, /SCE's own map shows 6 MW of spare capacity/);
  assert.match(fits.source.text, /SCE Integration Capacity Analysis, June 2026/);
  const short = answerFor(r, 9);
  assert.equal(short.level, "maybe");
  assert.match(short.why, /only 6 MW spare/);
});

test("loads too big for local lines fall back to the substation rule", () => {
  const r = withCapacity(at([{ at: north(SITE, 1), kv: 138 }]), 6);
  const big = answerFor(r, 30);
  assert.equal(big.level, "yes");
  assert.equal(big.basis, "big");
  assert.equal(big.localMw, 6);
  assert.equal(big.utility, "SCE");
});

test("each preset sets a typical load, and any MW maps back to a building", async () => {
  const { PRESETS, presetFor } = await import("../lib/answer");
  for (const p of PRESETS) assert.equal(presetFor(p.mw).id, p.id);
  assert.equal(presetFor(0.5).id, "warehouse");
  assert.equal(presetFor(500).id, "heavy");
});

test("the best spots nearby sit by the strong grid, and empty land has none", async () => {
  const { bestNearby } = await import("../lib/answer");
  // A weak 69 kV substation by the site, and a 230 kV one 5 miles north
  const data = makeAtlas({ subs: [{ at: north(SITE, 0.3), kv: 69 }, { at: north(SITE, 5), kv: 230 }] });
  assert.equal(answerFor(analyzeSite(data, LON, LAT, 25), 25).level, "no");
  const options = await bestNearby(data, LON, LAT, 25);
  assert.ok(options.length > 0 && options.length <= 3);
  assert.equal(options[0].answer.level, "yes");
  assert.equal(options[0].dir, "north");
  assert.ok(options.every((o) => o.answer.level !== "no"));
  assert.equal((await bestNearby(makeAtlas(), LON, LAT, 25)).length, 0);
});

test("the facts under the answer add zoning and flood only where those maps exist", async () => {
  const { keyFacts } = await import("../lib/answer");
  const r = at([{ at: north(SITE, 0.5), kv: 69 }, { at: north(SITE, 2), kv: 230 }]);
  const labels = keyFacts(r, 25).map((f) => f.label);
  assert.deepEqual(labels, ["Nearest substation", "Strongest within 5 miles", "Nearest high voltage line", "Power plants within 25 miles"]);

  const zoned = {
    ...r,
    zoning: { status: "district", market: "nyc", source: "NYC", url: "", code: "M3-1", meaning: "M3-1", cls: "heavy manufacturing", verdicts: { factory: "allowed" }, verified: true },
    flood: { status: "in", zone: "AE", floodway: false, text: "", market: "nyc", source: "FEMA", url: "", asOf: "Dec 2026" },
  } as SiteReport;
  const facts = keyFacts(zoned, 25);
  assert.deepEqual(facts.at(-2), { label: "Zoning for a factory", sub: "M3-1, heavy manufacturing", value: "Allowed" });
  assert.equal(facts.at(-1)?.value, "Zone AE");
});

test("the next steps ask the utility about this load, and the copy text carries it all", async () => {
  const { nextSteps, answerText } = await import("../lib/answer");
  const r = at([{ at: north(SITE, 1), kv: 138 }]);
  const steps = nextSteps(r, 25);
  assert.equal(steps.ask.length, 2);
  assert.match(steps.ask[0], /the unnamed 138 kV substation 1\.0 mi away have room for a new 25 MW service/);
  const text = answerText("Testville", r, 25, answerFor(r, 25), null);
  assert.match(text, /^Testville \(40\.0000, -100\.0000\), 25 MW\nLikely yes\./);
  assert.match(text, /Rule of thumb/);
  assert.match(text, /Who to call: the local utility/);
});
