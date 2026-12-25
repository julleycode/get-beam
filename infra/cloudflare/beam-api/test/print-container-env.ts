// Prints the container environment for a flag profile as NAME=value lines, built
// by the same code the Worker runs. Used by image-boot.sh with throwaway keys.
//   node test/print-container-env.ts baseline|all
import { readFileSync } from "node:fs";
import { parseJsonc } from "../scripts/jsonc.mjs";
import { buildContainerConfig } from "../src/env.ts";

const { vars } = parseJsonc(readFileSync(new URL("../wrangler.jsonc", import.meta.url), "utf8"));
const result = buildContainerConfig({
  ...vars,
  FLAG_PROFILE: process.argv[2],
  DATABASE_URL: process.env["DATABASE_URL"],
  APP_SECRET_KEY: "throwaway-app-secret",
  // Any valid Fernet key: base64 of 32 bytes. Nothing real uses these.
  ENCRYPTION_KEY: Buffer.alloc(32, 1).toString("base64url") + "=",
  TOKEN_ENCRYPTION_KEY: Buffer.alloc(32, 2).toString("base64url") + "=",
});
if (result.missing.length > 0 || result.unknownProfile !== undefined) {
  console.error(result.missing, result.unknownProfile);
  process.exit(1);
}
for (const [name, value] of Object.entries(result.env)) console.log(`${name}=${value}`);
