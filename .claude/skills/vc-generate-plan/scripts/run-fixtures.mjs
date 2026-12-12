#!/usr/bin/env node
// Fixture runner for validate-plan-artifact.mjs.
// Fixtures live outside process/*/active/ on purpose, so the validator's
// "not under .../active/" path failure is expected and ignored here — each case
// asserts only on the specific diagnostic it is about.
import { execFileSync } from "node:child_process";

const VALIDATOR = ".claude/skills/vc-generate-plan/scripts/validate-plan-artifact.mjs";
const DIR = ".claude/skills/vc-generate-plan/scripts/fixtures/validate-plan-artifact";

function run(file) {
  let out;
  try {
    out = execFileSync("node", [VALIDATOR, `${DIR}/${file}`], { encoding: "utf8" });
  } catch (e) {
    out = e.stdout ?? "";
  }
  return JSON.parse(out);
}

const cases = [
  {
    file: "phase-01-x_PLAN_05-09-26.md",
    desc: "canonical phase plan without execute anchor is NOT legacy",
    assert: (r) => !JSON.stringify(r.warnings).includes("legacy plan shape"),
  },
  {
    file: "phase-01-x.md",
    desc: "bare phase-*.md without execute anchor IS legacy",
    assert: (r) => JSON.stringify(r.warnings).includes("legacy plan shape without an explicit execute-anchor note"),
  },
  {
    file: "date-colon-outside_PLAN_05-09-26.md",
    desc: "`**Date**: value` form accepted",
    assert: (r) => !JSON.stringify(r.failures).includes("missing Date metadata"),
  },
  {
    file: "phase-01-x_PLAN_05-09-26.md",
    desc: "`**Date:** value` form accepted",
    assert: (r) => !JSON.stringify(r.failures).includes("missing Date metadata"),
  },
];

let failed = 0;
for (const c of cases) {
  const ok = c.assert(run(c.file));
  if (!ok) failed++;
  console.log(`${ok ? "PASS" : "FAIL"} — ${c.desc} (${c.file})`);
}
console.log(`${cases.length - failed}/${cases.length} fixture cases passed`);
if (failed > 0) process.exitCode = 1;
