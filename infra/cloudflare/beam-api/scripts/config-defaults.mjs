/**
 * Default of every plain setting in apps/api/config.py, by environment name.
 * Understands the literals that file uses: strings (also several joined in
 * parentheses), numbers, True, False, None and one-line
 * lists of strings (as the JSON pydantic reads). Everything else is left out.
 * tests/unit/test_cloudflare_env_contract.py checks this against pydantic.
 */
export function readDefaults(source) {
  const defaults = {};
  const field = /^ {4}([a-z][a-z0-9_]*): [^=\n]+ = (\((?:\s*"[^"\n]*"(?:\s*#[^\n]*)?)+\s*\)|"[^"\n]*"|\[[^\]\n]*\]|[^\s#]+)/gm;
  for (const [, name, literal] of source.matchAll(field)) {
    const value = readLiteral(literal);
    if (value !== undefined) defaults[name.toUpperCase()] = value;
  }
  return defaults;
}

function readLiteral(literal) {
  if (literal.startsWith("(") || literal.startsWith('"')) {
    return [...literal.matchAll(/"([^"\n]*)"/g)].map(([, part]) => part).join("");
  }
  if (literal.startsWith("[")) return JSON.stringify(JSON.parse(literal));
  if (literal === "True") return "true";
  if (literal === "False") return "false";
  if (literal === "None") return "";
  const number = Number(literal.replaceAll("_", ""));
  return Number.isFinite(number) ? String(number) : undefined;
}
