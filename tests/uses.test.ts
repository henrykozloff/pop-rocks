import { test } from "node:test";
import assert from "node:assert/strict";
import { countFor, fmtNeed, mwFor, needText, startNeed, useOf, USES, zoningUse } from "../lib/uses";

test("homes, chargers, trucks and floor space turn into MW", () => {
  assert.equal(mwFor(useOf("homes"), 250), 1); // ERCOT: 250 homes to a megawatt
  assert.equal(mwFor(useOf("charging"), 8), 1.2);
  assert.equal(mwFor(useOf("depot"), 60), 6);
  assert.equal(mwFor(useOf("warehouse"), 500_000), 1);
  assert.equal(mwFor(useOf("factory"), 1_000_000), 13);
});

test("each use starts at a size that converts both ways", () => {
  for (const u of USES) {
    const need = startNeed(u.id);
    assert.equal(need.mw, u.startMw);
    if (u.unit) assert.equal(countFor(u, need.mw), u.unit.start, u.name);
    else assert.equal(countFor(u, need.mw), need.mw);
  }
});

test("power reads in plain units", () => {
  assert.equal(fmtNeed(0.004), "4 kW");
  assert.equal(fmtNeed(1.25), "1.3 MW");
  assert.equal(fmtNeed(1200), "1,200 MW");
  assert.equal(needText({ use: "depot", mw: 6 }), "a truck depot (6 MW)");
});

test("every size with a source says where it came from", () => {
  for (const u of USES) if (u.unit) assert.match(u.source!.url, /^https:/);
});

test("zoning is only read for the uses the city codes were sorted for", () => {
  assert.equal(zoningUse({ use: "factory", mw: 13 }), "factory");
  assert.equal(zoningUse({ use: "factory", mw: 80 }), "heavy");
  assert.equal(zoningUse({ use: "homes", mw: 1 }), null);
  assert.equal(zoningUse({ use: "datacenter", mw: 100 }), null);
});
