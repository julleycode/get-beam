// Exits 1 when a wrangler.jsonc contains a route, a routes list or an account
// id, at the top level or in any named environment.
import { readFileSync } from "node:fs";
import { parseJsonc } from "./jsonc.mjs";

const FORBIDDEN = ["route", "routes", "account_id"];
const { env: environments = {}, ...top } = parseJsonc(readFileSync(process.argv[2], "utf8"));
const scopes = [top, ...Object.values(environments)];
const found = FORBIDDEN.filter((key) => scopes.some((scope) => key in scope));
if (found.length > 0) {
  console.error(`Not allowed in wrangler.jsonc: ${found.join(", ")}`);
  process.exit(1);
}
