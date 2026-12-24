// Reads one JSON document on stdin and prints one value for lib-account.sh.
// Exits 1 without printing anything when the value is not there.
//   token                 the credential in `wrangler auth token --json`
//   zone-account <zone>   account id of the single active zone with that name
//   subdomain             the account's workers.dev subdomain
import { readFileSync } from "node:fs";

function pick(command, zone) {
  const data = JSON.parse(readFileSync(0, "utf8"));
  if (command === "token") return data.token;
  if (data.success !== true) return undefined;
  if (command === "subdomain") return data.result?.subdomain;
  if (command === "zone-account") {
    const matches = data.result.filter((z) => z.name === zone && z.status === "active");
    return matches.length === 1 ? matches[0].account?.id : undefined;
  }
  return undefined;
}

let value;
try {
  value = pick(process.argv[2], process.argv[3]);
} catch {
  // Not JSON: fall through to the failure exit.
}
if (typeof value !== "string" || value === "") process.exit(1);
process.stdout.write(value);
