import names from "../config/env-names.json" with { type: "json" };
import { FLAGS, resolveFlags } from "./flags.ts";

/** Values the container always gets, whatever is bound to the Worker. */
export const FORCED: Record<string, string> = {
  REDIS_URL: "redis://localhost:6379/0",
  DB_CREATE_ALL_ON_BOOT: "false",
};

export interface ContainerConfig {
  env: Record<string, string>;
  /** Required names with no value. The container must not start. */
  missing: string[];
  /** String bindings that are set but not forwarded because nothing lists them. */
  unlisted: string[];
  /** Flag bindings that are ignored because FLAG_PROFILE decides flags. */
  ignoredFlags: string[];
  profile: string;
  unknownProfile?: string;
}

function isNotForwarded(name: string): boolean {
  return Object.keys(names.notForwarded).some((entry) =>
    entry.endsWith("*") ? name.startsWith(entry.slice(0, -1)) : name === entry,
  );
}

/** Build the container environment from the Worker's bindings. Pure. */
export function buildContainerConfig(bindings: Record<string, unknown>): ContainerConfig {
  const secrets = new Set(names.secrets);
  const vars = new Set(names.vars);
  const workerOnly = new Set(names.workerOnly);
  const env: Record<string, string> = {};
  const unlisted: string[] = [];
  const ignoredFlags: string[] = [];

  for (const [name, value] of Object.entries(bindings)) {
    if (typeof value !== "string") continue;
    if (name in FLAGS) ignoredFlags.push(name);
    else if (secrets.has(name)) {
      // An empty secret means "not configured", which is the app's own default.
      if (value !== "") env[name] = value;
    } else if (vars.has(name)) env[name] = value;
    else if (!workerOnly.has(name) && !isNotForwarded(name)) unlisted.push(name);
  }

  const requested = bindings["FLAG_PROFILE"];
  const flags = resolveFlags(typeof requested === "string" ? requested : undefined);
  for (const name of flags.on) env[name] = "true";
  Object.assign(env, FORCED);

  return {
    env,
    missing: names.required.filter((name) => !env[name]?.trim()),
    unlisted: unlisted.sort(),
    ignoredFlags: ignoredFlags.sort(),
    profile: flags.profile,
    ...(flags.unknownProfile === undefined ? {} : { unknownProfile: flags.unknownProfile }),
  };
}

/** SHA-256 of the environment, independent of key order. */
export async function hashEnv(env: Record<string, string>): Promise<string> {
  const sorted = Object.keys(env)
    .sort()
    .map((name) => [name, env[name]]);
  const digest = await crypto.subtle.digest(
    "SHA-256",
    new TextEncoder().encode(JSON.stringify(sorted)),
  );
  return [...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, "0")).join("");
}
