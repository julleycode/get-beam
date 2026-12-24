import { spawnSync } from "node:child_process";
import {
  chmodSync,
  cpSync,
  existsSync,
  mkdirSync,
  mkdtempSync,
  readdirSync,
  readFileSync,
  rmSync,
  symlinkSync,
  writeFileSync,
} from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import names from "../config/env-names.json" with { type: "json" };

/** Set to an older bash (macOS ships 3.2) to run the same tests with it. */
const BASH = process.env["TEST_BASH"] ?? "bash";
const PACKAGE = fileURLToPath(new URL("..", import.meta.url));
const CONFIG_PY = join(PACKAGE, "../../../apps/api/config.py");

const TOKEN = "SENTINEL-TOKEN-7f3a";
const ACCOUNT = "SENTINEL-ACCOUNT-91bc";
const secretOf = (name: string) => `SENTINEL-VALUE-${name}`;

const ZONE = { name: "getbeam.fyi", status: "active", account: { id: ACCOUNT } };

let root: string;
let dir: string;
let bin: string;
let calls: string;

function stub(name: string, body: string): void {
  const path = join(bin, name);
  writeFileSync(path, `#!/bin/sh\n${body}\n`);
  chmodSync(path, 0o755);
}

function respond({ zones = [ZONE] as unknown[], railway = {} as Record<string, string> } = {}) {
  writeFileSync(join(root, "zones.json"), JSON.stringify({ success: true, result: zones }));
  writeFileSync(join(root, "railway.json"), JSON.stringify(railway));
}

beforeEach(() => {
  root = mkdtempSync(join(tmpdir(), "beam-scripts-"));
  // Same layout as the repository, because the scripts read ../../../../apps/api.
  dir = join(root, "repo/infra/cloudflare/beam-api");
  bin = join(root, "bin");
  calls = join(root, "calls");
  mkdirSync(dir, { recursive: true });
  mkdirSync(bin);
  mkdirSync(calls);
  mkdirSync(join(root, "repo/apps/api"), { recursive: true });
  mkdirSync(join(root, "tmp"));
  cpSync(CONFIG_PY, join(root, "repo/apps/api/config.py"));
  for (const entry of ["scripts", "config", "wrangler.jsonc"]) {
    cpSync(join(PACKAGE, entry), join(dir, entry), { recursive: true });
  }
  symlinkSync(process.execPath, join(bin, "node"));
  respond();

  stub("curl", `echo "$*" >> ${calls}/curl.args; cat > ${calls}/curl.stdin; cat ${root}/zones.json`);
  stub("railway", `echo "$*" >> ${calls}/railway.args; cat ${root}/railway.json`);
  stub(
    "wrangler",
    `case "$1" in
      auth) [ -f ${root}/logged-out ] && exit 1; echo '{"type":"oauth","token":"${TOKEN}"}' ;;
      secret) echo "$*" >> ${calls}/wrangler.args; cat > ${calls}/bulk.json ;;
      *) echo "$*" >> ${calls}/wrangler.args; echo "\${CLOUDFLARE_ACCOUNT_ID:-none}" > ${calls}/account ;;
    esac`,
  );
});

afterEach(() => rmSync(root, { recursive: true, force: true }));

function run(script: string, args: string[] = [], extra: Record<string, string> = {}) {
  const result = spawnSync(BASH, [join(dir, "scripts", script), ...args], {
    encoding: "utf8",
    env: {
      PATH: `${bin}:/usr/local/bin:/usr/bin:/bin`,
      TMPDIR: join(root, "tmp"),
      HOME: join(root, "tmp"),
      WRANGLER_BIN: join(bin, "wrangler"),
      ...extra,
    },
  });
  const output = result.stdout + result.stderr;
  // Whatever happened: no token, account id or value in the output or on disk.
  expect(output).not.toContain("SENTINEL");
  expect(readdirSync(join(root, "tmp"))).toEqual([]);
  return { code: result.status, output };
}

const called = (file: string) =>
  existsSync(join(calls, file)) ? readFileSync(join(calls, file), "utf8") : "";

describe("account check", () => {
  it("exports the owner of the zone and keeps the token out of argv", () => {
    const { code } = run("deploy.sh", ["--migrations-applied"]);
    expect(code).toBe(0);
    expect(called("account").trim()).toBe(ACCOUNT);
    expect(called("curl.stdin")).toContain(`Bearer ${TOKEN}`);
    expect(called("curl.args")).not.toContain(TOKEN);
    expect(called("curl.args")).toContain("zones?name=getbeam.fyi&status=active");
  });

  it("prefers CLOUDFLARE_API_TOKEN", () => {
    run("deploy.sh", ["--migrations-applied"], { CLOUDFLARE_API_TOKEN: "SENTINEL-CI" });
    expect(called("curl.stdin")).toContain("Bearer SENTINEL-CI");
  });

  it.each([
    ["no zone", []],
    ["two zones", [ZONE, ZONE]],
    ["an inactive zone", [{ ...ZONE, status: "pending" }]],
    ["another zone", [{ ...ZONE, name: "example.com" }]],
  ])("refuses a login with %s", (_label, zones) => {
    respond({ zones, railway: { DATABASE_URL: secretOf("DATABASE_URL") } });
    for (const [script, arg] of [
      ["deploy.sh", "--migrations-applied"],
      ["copy-secrets.sh", "--apply"],
    ] as const) {
      const { code, output } = run(script, [arg]);
      expect(code).toBe(1);
      expect(output).toContain("wrong account");
    }
    expect(called("wrangler.args")).toBe("");
  });

  it("asks for a login when there is none", () => {
    writeFileSync(join(root, "logged-out"), "");
    const { code, output } = run("deploy.sh", ["--migrations-applied"]);
    expect(code).toBe(1);
    expect(output).toContain("not logged in to Cloudflare");
  });
});

describe("deploy.sh", () => {
  it("refuses without --migrations-applied", () => {
    const { code, output } = run("deploy.sh");
    expect(code).toBe(1);
    expect(output).toContain("--migrations-applied");
    expect(called("wrangler.args")).toBe("");
  });

  it("deploys with an immediate rollout, and --stopped switches the service off", () => {
    run("deploy.sh", ["--migrations-applied"]);
    run("deploy.sh", ["--stopped", "--migrations-applied"]);
    expect(called("wrangler.args").trim().split("\n")).toEqual([
      "deploy --containers-rollout=immediate",
      "deploy --containers-rollout=immediate --var SERVICE_STATE:stop",
    ]);
  });

  it("--dry-run needs no login", () => {
    const { code } = run("deploy.sh", ["--dry-run"]);
    expect(code).toBe(0);
    expect(called("wrangler.args").trim()).toBe("deploy --containers-rollout=immediate --dry-run");
    expect(called("curl.args")).toBe("");
  });

  it.each(['"route": "x/*",', '"routes": [],', '"account_id": "x",', '"env": {"p": {"routes": []}},'])(
    "refuses a config with %s",
    (line) => {
      const path = join(dir, "wrangler.jsonc");
      writeFileSync(path, readFileSync(path, "utf8").replace("{\n", `{\n${line}\n`));
      const { code } = run("deploy.sh", ["--migrations-applied"]);
      expect(code).toBe(1);
      expect(called("wrangler.args")).toBe("");
    },
  );
});

describe("copy-secrets.sh", () => {
  const railway = {
    DATABASE_URL: secretOf("DATABASE_URL"),
    APP_SECRET_KEY: secretOf('quote " newline \n end'),
    SENDGRID_API_KEY: "",
    TIKTOK_BROWSER_COOKIES_B64: secretOf("x").repeat(400),
    API_BASE_URL: "https://api.getbeam.fyi",
    FRONTEND_URL: secretOf("other-frontend"),
    LEADPIPE_PULL_ENABLED: "False",
    GEMINI_TOOL_LOOP_TIMEOUT_S: "60",
    AGENT_DETECTION_ENABLED: "True",
    IDENTITY_COOP_ENABLED: "true",
    FARBLLED_GRAPH_WRITE_GUARD_ENABLED: "true",
    REDIS_URL: secretOf("REDIS_URL"),
    RAILWAY_PROJECT_ID: secretOf("RAILWAY"),
  };

  it("is a dry run by default: groups names, sends nothing", () => {
    respond({ railway });
    const { code, output } = run("copy-secrets.sh");
    expect(code).toBe(0);
    expect(called("bulk.json") + called("wrangler.args") + called("curl.args")).toBe("");
    const group = (title: string) => {
      const start = output.indexOf(title);
      expect(start).toBeGreaterThanOrEqual(0);
      return output.slice(start).split("\n\n")[0]!;
    };
    expect(group("Copied as secrets (2)")).toContain("DATABASE_URL");
    expect(group("Empty in Railway")).toContain("SENDGRID_API_KEY");
    expect(group("Over Cloudflare's 5 KB")).toContain("TIKTOK_BROWSER_COOKIES_B64");
    const config = group("Set in wrangler.jsonc");
    expect(config).toContain("API_BASE_URL (same)");
    expect(config).toContain("FRONTEND_URL (differs)");
    expect(config).toContain("LEADPIPE_PULL_ENABLED (differs)");
    expect(config).toContain("GEMINI_TOOL_LOOP_TIMEOUT_S (same)");
    const flags = group("Decided by FLAG_PROFILE");
    expect(flags).toContain("AGENT_DETECTION_ENABLED (same)");
    expect(flags).toContain("IDENTITY_COOP_ENABLED (differs)");
    expect(flags).toContain("FARBLLED_GRAPH_WRITE_GUARD_ENABLED (misspelled");
    expect(group("Excluded on purpose")).toContain("RAILWAY_PROJECT_ID");
    expect(group("Required but not in Railway")).toContain("TOKEN_ENCRYPTION_KEY");
    expect(output).not.toContain("UNCLASSIFIED");
  });

  it("--apply pipes exactly the non-empty secrets, unchanged", () => {
    respond({ railway });
    const { code } = run("copy-secrets.sh", [
      "--apply",
      "--service",
      "api",
      "--environment",
      "production",
    ]);
    expect(code).toBe(0);
    expect(JSON.parse(called("bulk.json"))).toEqual({
      DATABASE_URL: railway.DATABASE_URL,
      APP_SECRET_KEY: railway.APP_SECRET_KEY,
    });
    expect(called("wrangler.args").trim()).toBe("secret bulk");
    expect(called("railway.args").trim().split("\n")).toEqual([
      "variables --json --service api --environment production",
      "variables --json --service api --environment production",
    ]);
  });

  it("--apply refuses while a name is unclassified, and names it", () => {
    respond({ railway: { ...railway, BRAND_NEW_KEY: secretOf("NEW") } });
    expect(run("copy-secrets.sh").output).toMatch(/UNCLASSIFIED \(1\)\n {2}BRAND_NEW_KEY/);
    const { code, output } = run("copy-secrets.sh", ["--apply"]);
    expect(code).toBe(1);
    expect(output).toContain("Nothing was sent");
    expect(called("wrangler.args")).toBe("");
  });

  it("excludes the Railway names the API does not read", () => {
    const unused = [
      "BEAM_DEMO_PASSWORD",
      "BEAM_SITE_ID",
      "EXA_API_KEY",
      "JWT_SECRET",
      "LEADPIPE_DEFAULT_PIXEL_ID",
      "NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY",
      "PIXEL_BASE_URL",
    ];
    respond({ railway: Object.fromEntries(unused.map((n) => [n, secretOf(n)])) });
    const { code, output } = run("copy-secrets.sh");
    expect(code).toBe(0);
    expect(output).toContain(`Excluded on purpose (7)\n  ${unused.join("\n  ")}\n`);
    expect(output).not.toContain("UNCLASSIFIED");
  });

  it("fails without echoing the input when Railway returns something else", () => {
    writeFileSync(join(root, "railway.json"), `DATABASE_URL=${secretOf("DATABASE_URL")}`);
    for (const args of [[], ["--apply"]]) {
      const { code, output } = run("copy-secrets.sh", args);
      expect(code).toBe(1);
      expect(output).toContain("did not return JSON");
    }
    expect(called("wrangler.args")).toBe("");
  });

  it("every secret name can be sent", () => {
    respond({ railway: Object.fromEntries(names.secrets.map((n) => [n, secretOf(n)])) });
    expect(run("copy-secrets.sh", ["--apply"]).code).toBe(0);
    expect(Object.keys(JSON.parse(called("bulk.json"))).sort()).toEqual([...names.secrets].sort());
  });
});

describe("smoke.sh", () => {
  const curl = (status: string, preflight: string) =>
    stub(
      "curl",
      `echo "$*" >> ${calls}/curl.args
      case "$*" in
        *OPTIONS*) printf '${preflight}' ;;
        */health/ready*) printf 200 ;;
        *) printf ${status} ;;
      esac`,
    );
  const GOOD = "HTTP/2 200 \\r\\naccess-control-allow-origin: https://smoke-check.example\\r\\n\\r\\n";
  const env = { SMOKE_WAIT_SECONDS: "0" };

  it("passes on a healthy API and only reads", () => {
    curl("200", GOOD);
    const { code, output } = run("smoke.sh", ["https://api.example/"], env);
    expect(code).toBe(0);
    expect(output.match(/^ok /gm)).toHaveLength(5);
    expect(called("curl.args")).not.toMatch(/POST(?!$)(?! )|--data|https:\/\/api\.example\/\//m);
  });

  it("fails when the API never answers, or the preflight is wrong", () => {
    curl("503", GOOD);
    expect(run("smoke.sh", ["https://api.example"], env).code).toBe(1);
    curl("200", "HTTP/2 200 \\r\\n\\r\\n");
    expect(run("smoke.sh", ["https://api.example"], env).code).toBe(1);
  });

  it("needs a URL", () => {
    expect(run("smoke.sh").code).toBe(2);
  });
});

describe("ci-mask.sh", () => {
  it("masks the account id and host before saving the URL", () => {
    stub(
      "curl",
      `cat > /dev/null; case "$*" in *subdomain*) echo '{"success":true,"result":{"subdomain":"my-sub"}}' ;; *) cat ${root}/zones.json ;; esac`,
    );
    const file = join(root, "github-variables");
    const result = spawnSync(BASH, [join(dir, "scripts/ci-mask.sh")], {
      encoding: "utf8",
      env: {
        PATH: `${bin}:/usr/bin:/bin`,
        WRANGLER_BIN: join(bin, "wrangler"),
        CLOUDFLARE_API_TOKEN: TOKEN,
        GITHUB_ENV: file,
      },
    });
    expect(result.stdout).toBe(`::add-mask::${ACCOUNT}\n::add-mask::my-sub\n`);
    expect(result.stderr).not.toContain("SENTINEL");
    expect(readFileSync(file, "utf8")).toBe("BEAM_API_URL=https://beam-api.my-sub.workers.dev\n");
  });
});
