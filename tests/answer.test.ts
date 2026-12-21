import { test } from "node:test";
import assert from "node:assert/strict";
import { answerFor, keyFacts, rate, supplySub } from "../lib/answer";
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

test("bigger loads need a stronger substation", () => {
  const r = at([{ at: north(SITE, 1), kv: 138 }]);
  assert.equal(answerFor(r, 8).level, "yes");
  assert.equal(answerFor(r, 30).level, "yes");
  assert.equal(answerFor(r, 80).level, "maybe"); // some utilities serve up to about 100 MW at 138 kV
  assert.equal(answerFor(r, 150).level, "no");
  assert.equal(answerFor(at([{ at: north(SITE, 1), kv: 69 }]), 30).level, "no");
});

test("the voltages California and the Carolinas run count like their neighbors", () => {
  assert.equal(answerFor(at([{ at: north(SITE, 1), kv: 66 }]), 8).level, "yes"); // SCE's 66 kV does the job of 69
  assert.equal(answerFor(at([{ at: north(SITE, 1), kv: 100 }]), 30).level, "yes"); // Duke's 100 kV, of 115
  assert.equal(supplySub(at([{ at: north(SITE, 1), kv: 220 }]), 100)?.props.kv, 220); // SCE's 220, of 230
});

test("a very big load wants a strong substation and power plants nearby", () => {
  const strong = at([{ at: north(SITE, 1), kv: 345 }], [{ at: north(SITE, 8), mw: 2000 }]);
  assert.equal(answerFor(strong, 100).level, "yes");
  assert.equal(answerFor(at([{ at: north(SITE, 1), kv: 345 }]), 100).level, "maybe");
  // Past 300 MW it takes new transmission, so the answer is never a plain yes
  assert.equal(answerFor(strong, 500).level, "maybe");
});

test("a stronger substation farther out never hides a closer one that is strong enough", () => {
  const plants = [{ at: north(SITE, 8), mw: 2000 }];
  const close = { at: north(SITE, 0.8), kv: 230 };
  const alone = at([close], plants);
  const withFar = at([close, { at: north(SITE, 4.5), kv: 500 }], plants);
  assert.equal(answerFor(alone, 100).level, "yes");
  assert.equal(answerFor(withFar, 100).level, "yes");
  assert.equal(supplySub(withFar, 100)?.props.kv, 230);
});

test("more grid nearby never makes the answer worse", () => {
  const rank = { yes: 2, maybe: 1, no: 0 };
  const base = [{ at: north(SITE, 3), kv: 115 }];
  for (const kv of [69, 115, 230, 345, 500])
    for (const mi of [0.5, 2, 4])
      for (const mw of [2, 8, 30, 90, 200, 400])
        assert.ok(
          rank[answerFor(at([...base, { at: north(SITE, mi), kv }]), mw).level] >= rank[answerFor(at(base), mw).level],
          `${kv} kV at ${mi} mi made ${mw} MW worse`,
        );
});

test("without published capacity the answer says it is a rule of thumb", () => {
  const a = answerFor(at([{ at: north(SITE, 1), kv: 138 }]), 5);
  assert.equal(a.basis, "rule");
  assert.match(a.source.text, /OpenStreetMap/);
});

// A site whose utility publishes spare capacity on a line within half a mile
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
  const big = answerFor(withCapacity(at([{ at: north(SITE, 1), kv: 138 }]), 6), 30);
  assert.equal(big.level, "yes");
  assert.equal(big.basis, "big");
  assert.equal(big.localMw, 6);
  assert.equal(big.utility, "SCE");
});

const zoned = (verdict: string) =>
  ({ status: "district", market: "nyc", source: "NYC", url: "", code: "M3-1", meaning: "M3-1", cls: "heavy manufacturing", verdicts: { factory: verdict }, verified: true }) as SiteReport["zoning"];

test("the facts under the answer add zoning and flood only where those maps exist", () => {
  const need = { use: "factory", mw: 25 } as const;
  const r = at([{ at: north(SITE, 0.5), kv: 69 }, { at: north(SITE, 2), kv: 230 }]);
  assert.deepEqual(
    keyFacts(r, need).map((f) => f.label),
    ["Nearest substation", "Nearest one strong enough", "Nearest big power line", "Power made within 25 miles"],
  );
  const full = keyFacts({ ...r, zoning: zoned("allowed"), flood: { status: "in", zone: "AE", floodway: false } } as SiteReport, need);
  assert.deepEqual(full.at(-2), { label: "Zoning for a factory", sub: "M3-1, heavy manufacturing", value: "Allowed" });
  assert.equal(full.at(-1)?.value, "Zone AE");
});

test("land zoned against a project ranks below every other site", () => {
  const data = makeAtlas({ subs: [{ at: north(SITE, 1), kv: 230 }] });
  const need = { use: "factory", mw: 13 } as const;
  const good = analyzeSite(data, LON, LAT, 25), bare = analyzeSite(makeAtlas(), LON, LAT, 25);
  assert.equal(rate(data, good, need, zoned("not allowed")!).blocked, true);
  assert.ok(rate(data, good, need, zoned("not allowed")!).points < rate(data, bare, need).points);
  assert.equal(rate(data, good, need, zoned("allowed")!).blocked, false);
});
