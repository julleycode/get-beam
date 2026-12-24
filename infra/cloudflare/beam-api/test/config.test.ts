import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import names from "../config/env-names.json" with { type: "json" };
import { parseJsonc } from "../scripts/jsonc.mjs";
import { buildContainerConfig, hashEnv } from "../src/env.ts";
import { FLAGS, resolveFlags } from "../src/flags.ts";
import { bindings, REQUIRED } from "./fake-container.ts";

const config = parseJsonc(readFileSync(new URL("../wrangler.jsonc", import.meta.url), "utf8"));

const BASELINE = [
  "AGENT_DETECTION_ENABLED",
  "AGENT_FETCH_BEACON_ENABLED",
  "AGENT_GATEWAY_ENABLED",
  "AGENT_MARKER_ENABLED",
  "COMPANY_GRAPH_ENABLED",
  "CONNECTION_NUDGE_ENABLED",
  "ENABLE_OSINT_SCAN",
  "LOCATION_REVEAL_ENABLED",
  "REFERRALS_ENABLED",
  "REQUEST_LOG_ENABLED",
  "TINYFISH_ENRICHMENT_ENABLED",
];

describe("flag profiles", () => {
  it("baseline is exactly the eleven flags that were on in production", () => {
    expect(resolveFlags("baseline").on.sort()).toEqual(BASELINE);
  });

  it("all adds every flag not marked off", () => {
    const { on } = resolveFlags("all");
    expect(on).toEqual(expect.arrayContaining(BASELINE));
    expect(on).toContain("DAILY_DIGEST_ENABLED");
    const off = Object.keys(FLAGS).filter((name) => !on.includes(name));
    expect(off.every((name) => /^off: \S/.test(FLAGS[name]!))).toBe(true);
    expect(off).toContain("MOCK_EXTERNAL_APIS");
  });

  it.each(["ALL", "", "everything", undefined])("falls back to baseline for %j", (value) => {
    const flags = resolveFlags(value);
    expect(flags.profile).toBe("baseline");
    expect(flags.unknownProfile).toBeDefined();
    expect(flags.on.sort()).toEqual(BASELINE);
  });

  it("every value is one of the three forms", () => {
    const bad = Object.entries(FLAGS).filter(([, v]) => !/^(baseline|all|off: \S.*)$/.test(v));
    expect(bad).toEqual([]);
  });
});

describe("container environment", () => {
  it("always uses the private Redis and never creates tables", () => {
    const { env } = buildContainerConfig(
      bindings({ REDIS_URL: "redis://old-host:6379", DB_CREATE_ALL_ON_BOOT: "true" }),
    );
    expect(env["REDIS_URL"]).toBe("redis://localhost:6379/0");
    expect(env["DB_CREATE_ALL_ON_BOOT"]).toBe("false");
  });

  it("never forwards excluded, worker-only or unlisted names, and reports the unlisted", () => {
    const excluded = {
      CELERY_BROKER_URL: "x",
      CLICKHOUSE_PASSWORD: "x",
      RAILWAY_GIT_COMMIT_SHA: "x",
      FORWARDED_ALLOW_IPS: "*",
      MOCK_EXTERNAL_APIS: "true",
      SOMETHING_NEW: "x",
      BEAM_API: { getByName: () => {} },
    };
    const result = buildContainerConfig(bindings(excluded));
    for (const name of [...Object.keys(excluded), "FLAG_PROFILE", "SERVICE_STATE"]) {
      expect(result.env).not.toHaveProperty(name);
    }
    expect(result.unlisted).toEqual(["SOMETHING_NEW"]);
    expect(result.ignoredFlags).toEqual(["MOCK_EXTERNAL_APIS"]);
  });

  it("ignores a flag binding: only the profile decides", () => {
    const result = buildContainerConfig(bindings({ DAILY_DIGEST_ENABLED: "true" }));
    expect(result.env).not.toHaveProperty("DAILY_DIGEST_ENABLED");
    expect(result.ignoredFlags).toEqual(["DAILY_DIGEST_ENABLED"]);
  });

  it("forwards an empty var, which can switch a feature off, but not an empty secret", () => {
    const { env } = buildContainerConfig(
      bindings({ RESOLVE_ALL_US_DOMAINS: "", SENDGRID_API_KEY: "" }),
    );
    expect(env["RESOLVE_ALL_US_DOMAINS"]).toBe("");
    expect(env).not.toHaveProperty("SENDGRID_API_KEY");
  });

  it("reports required names that are missing or blank", () => {
    expect(buildContainerConfig(bindings()).missing).toEqual([]);
    expect(buildContainerConfig(bindings({ ENCRYPTION_KEY: "  " })).missing).toEqual([
      "ENCRYPTION_KEY",
    ]);
    expect(buildContainerConfig({}).missing.sort()).toEqual(Object.keys(REQUIRED).sort());
  });

  it("hash ignores key order and changes with any value", async () => {
    const a = await hashEnv({ A: "1", B: "2" });
    expect(await hashEnv({ B: "2", A: "1" })).toBe(a);
    expect(await hashEnv({ A: "1", B: "3" })).not.toBe(a);
    expect(await hashEnv({ A: "1", B: "2", C: "" })).not.toBe(a);
  });

  it("the committed names fit Cloudflare's limits", () => {
    expect(names.secrets.length).toBeLessThanOrEqual(100); // per `secret bulk` call
    const boundVars = Object.keys(config.vars).length;
    expect(names.secrets.length + boundVars).toBeLessThanOrEqual(128); // per Worker
  });
});

describe("wrangler.jsonc", () => {
  it("runs one always-reachable APAC instance and attaches no domain", () => {
    expect(config.containers).toEqual([
      {
        class_name: "BeamApi",
        image: "./Dockerfile",
        image_build_context: "../../..",
        instance_type: "standard-1",
        max_instances: 1,
        scheduling_policy: "default",
        constraints: { regions: ["APAC"] },
      },
    ]);
    expect(config.triggers).toEqual({ crons: ["* * * * *"] });
    expect(config.workers_dev).toBe(true);
    expect(config.preview_urls).toBe(false);
    for (const key of ["route", "routes", "account_id"]) expect(config).not.toHaveProperty(key);
  });

  it("does not record request URLs", () => {
    expect(config.observability.logs.invocation_logs).toBe(false);
  });

  it("starts with the safe profile and binds only known names", () => {
    expect(config.vars.FLAG_PROFILE).toBe("baseline");
    expect(config.vars.SERVICE_STATE).toBe("run");
    const known = [...names.vars, ...names.workerOnly];
    expect(Object.keys(config.vars).filter((name) => !known.includes(name))).toEqual([]);
    const result = buildContainerConfig({ ...REQUIRED, ...config.vars });
    expect(result).toMatchObject({ missing: [], unlisted: [], ignoredFlags: [] });
    expect(result.env["INGEST_CF_PEER_CHECK_MODE"]).toBe("off");
  });
});
