// Sorts the output of `railway variables --json` (stdin) by what happens to each
// name on Cloudflare. Values are never printed, except as the JSON payload that
// `send` pipes straight into `wrangler secret bulk`.
//
//   report  list every group on stderr
//   check   report, and exit 1 if any name is unclassified
//   send    print the payload on stdout; refuse like `check`, without the report
import { readFileSync } from "node:fs";
import { readDefaults } from "./config-defaults.mjs";
import { parseJsonc } from "./jsonc.mjs";

const read = (path) => readFileSync(new URL(path, import.meta.url), "utf8");

/** Cloudflare's limit for one variable or secret. */
const MAX_VALUE_BYTES = 5 * 1024;

/** Same value to the app? "True", "true" and "1" are; so are "60" and "60.0". */
function normalise(value) {
  const text = String(value).trim();
  const lower = text.toLowerCase();
  if (["true", "1", "yes", "on"].includes(lower)) return "true";
  if (["false", "0", "no", "off"].includes(lower)) return "false";
  return text !== "" && Number.isFinite(Number(text)) ? String(Number(text)) : text;
}

function matches(entry, name) {
  return entry.endsWith("*") ? name.startsWith(entry.slice(0, -1)) : name === entry;
}

export function classify(railway, { names, flags, vars, defaults }) {
  const profile = vars.FLAG_PROFILE;
  const flagOn = (name) =>
    flags[name] === "baseline" || (profile === "all" && flags[name] === "all");
  const result = {
    copied: [],
    empty: [],
    tooLarge: [],
    config: [],
    flags: [],
    excluded: [],
    unclassified: [],
    payload: {},
  };
  const compare = (value, target) =>
    target !== undefined && normalise(value) === normalise(target) ? "same" : "differs";

  for (const name of Object.keys(railway).sort()) {
    const value = String(railway[name] ?? "");
    if (name in flags) {
      result.flags.push(`${name} (${compare(value || "false", String(flagOn(name)))})`);
    } else if (/^FARBLLED_/.test(name)) {
      result.flags.push(`${name} (misspelled, had no effect)`);
    } else if (names.secrets.includes(name)) {
      if (value === "") result.empty.push(name);
      else if (Buffer.byteLength(value) > MAX_VALUE_BYTES) result.tooLarge.push(name);
      else {
        result.copied.push(name);
        result.payload[name] = value;
      }
    } else if (names.vars.includes(name)) {
      result.config.push(`${name} (${compare(value, vars[name] ?? defaults[name])})`);
    } else if (
      names.workerOnly.includes(name) ||
      Object.keys(names.notForwarded).some((entry) => matches(entry, name))
    ) {
      result.excluded.push(name);
    } else result.unclassified.push(name);
  }
  return result;
}

function print(title, entries) {
  if (entries.length === 0) return;
  console.error(`\n${title} (${entries.length})`);
  for (const entry of entries) console.error(`  ${entry}`);
}

function main(mode) {
  let railway;
  try {
    railway = JSON.parse(readFileSync(0, "utf8"));
  } catch {
    // The parser's message can quote the input, so it is not shown.
    console.error("ERROR: Railway did not return JSON.");
    return 1;
  }
  const names = JSON.parse(read("../config/env-names.json"));
  const result = classify(railway, {
    names,
    flags: JSON.parse(read("../config/flags.json")),
    vars: parseJsonc(read("../wrangler.jsonc")).vars,
    defaults: readDefaults(read("../../../../apps/api/config.py")),
  });

  if (mode !== "send") {
    print("Copied as secrets", result.copied);
    print("Empty in Railway, not copied", result.empty);
    print("Over Cloudflare's 5 KB limit, NOT copied", result.tooLarge);
    print("Set in wrangler.jsonc or by the code default; add to its vars to override", result.config);
    print("Decided by FLAG_PROFILE", result.flags);
    print("Excluded on purpose", result.excluded);
    print("UNCLASSIFIED", result.unclassified);
    print(
      "Required but not in Railway",
      names.required.filter((name) => !(name in result.payload)),
    );
    console.error("");
  }
  if (mode !== "report" && result.unclassified.length > 0) {
    console.error("ERROR: add each unclassified name to config/env-names.json first. Nothing was sent.");
    return 1;
  }
  if (mode === "send") process.stdout.write(JSON.stringify(result.payload));
  return 0;
}

if (import.meta.main ?? process.argv[1]?.endsWith("filter-secrets.mjs")) {
  process.exitCode = main(process.argv[2]);
}
