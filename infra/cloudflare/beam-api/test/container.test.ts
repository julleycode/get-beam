import { createHash } from "node:crypto";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import worker from "../src/index.ts";
import { INACTIVITY_TIMEOUT_MS, START_COOLDOWN_MS, STOP_GRACE_MS } from "../src/container.ts";
import { advance, bindings, Host, REQUIRED } from "./fake-container.ts";

let logs: string[];

beforeEach(() => {
  vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout", "Date"] });
  // The real digest runs on another thread, which fake time cannot wait for.
  vi.spyOn(crypto.subtle, "digest").mockImplementation(async (_algorithm, data) => {
    const bytes = createHash("sha256").update(data as Uint8Array).digest();
    return new Uint8Array(bytes).buffer;
  });
  logs = [];
  for (const level of ["info", "error"] as const) {
    vi.spyOn(console, level).mockImplementation((line: string) => {
      logs.push(`${level} ${line}`);
    });
  }
});

afterEach(() => {
  // No log line may ever carry a value.
  for (const value of Object.values(REQUIRED)) expect(logs.join("\n")).not.toContain(value);
  vi.restoreAllMocks();
  vi.useRealTimers();
});

const get = (path = "/api/v1/sites") => new Request(`https://api.getbeam.fyi${path}`);

/** Whether `work` has settled, without waiting for it. */
async function settled(work: Promise<unknown>): Promise<boolean> {
  let done = false;
  void work.then(() => (done = true));
  await advance(0);
  return done;
}

describe("starting", () => {
  it("starts once for many concurrent requests and forwards them all", async () => {
    const host = new Host();
    host.container.healthyAfterMs = 6_000;
    const requests = [1, 2, 3, 4, 5].map((n) => host.api.fetch(get(`/r${n}`)));
    await advance(7_000);
    const statuses = (await Promise.all(requests)).map((r) => r.status);
    expect(statuses).toEqual([200, 200, 200, 200, 200]);
    expect(host.container.starts).toHaveLength(1);
    expect(host.container.forwarded).toHaveLength(5);
  });

  it("starts with internet access, the resolved environment and a 10 minute idle timeout", async () => {
    const host = new Host();
    const request = host.api.fetch(get());
    await advance(1_000);
    await request;
    const options = host.container.starts[0]!;
    expect(options.enableInternet).toBe(true);
    expect(options.env).toMatchObject({
      ...REQUIRED,
      REDIS_URL: "redis://localhost:6379/0",
      DB_CREATE_ALL_ON_BOOT: "false",
      AGENT_DETECTION_ENABLED: "true",
    });
    expect(host.container.timeouts).toEqual([INACTIVITY_TIMEOUT_MS]);
  });

  it("answers 503 with Retry-After after 25 s while the start carries on", async () => {
    const host = new Host();
    host.container.healthyAfterMs = 40_000;
    const first = host.api.fetch(get());
    await advance(24_500);
    expect(await settled(first)).toBe(false);
    await advance(1_000);
    const response = await first;
    expect(response.status).toBe(503);
    expect(response.headers.get("Retry-After")).toBe("10");
    expect(host.container.forwarded).toHaveLength(0);

    const second = host.api.fetch(get());
    await advance(16_000);
    expect((await second).status).toBe(200);
    expect(host.container.starts).toHaveLength(1);
  });

  it("does not start again during the cooldown after a failed start", async () => {
    const host = new Host();
    host.container.healthyAfterMs = Number.POSITIVE_INFINITY;
    const request = host.api.fetch(get());
    await advance(1_000);
    host.container.exitWith(1);
    await advance(500);
    expect((await request).status).toBe(503);

    for (let i = 0; i < 20; i++) {
      const response = host.api.fetch(get());
      expect(await settled(response)).toBe(true);
      expect((await response).status).toBe(503);
    }
    expect(host.container.starts).toHaveLength(1);

    await advance(START_COOLDOWN_MS);
    host.container.healthyAfterMs = 0;
    const later = host.api.fetch(get());
    await advance(500);
    expect((await later).status).toBe(200);
    expect(host.container.starts).toHaveLength(2);
  });

  it("destroys a container that never becomes healthy", async () => {
    const host = new Host();
    host.container.healthyAfterMs = Number.POSITIVE_INFINITY;
    const tick = host.api.tick();
    await advance(91_000);
    await tick;
    expect(host.container.destroyed).toBe(1);
    expect(logs.join("\n")).toContain("not healthy in time");
  });

  it.each(Object.keys(REQUIRED))("does not start without %s and names it", async (name) => {
    const host = new Host(bindings({ [name]: "" }));
    const request = host.api.fetch(get());
    await advance(100);
    expect((await request).status).toBe(503);
    await host.api.tick();
    expect(host.container.starts).toHaveLength(0);
    expect(logs.join("\n")).toContain(`"required_names_missing","names":["${name}"]`);
  });
});

describe("forwarding", () => {
  async function ready(): Promise<Host> {
    const host = new Host();
    const tick = host.api.tick();
    await advance(1_000);
    await tick;
    return host;
  }

  it("changes only the scheme and passes the same unread request", async () => {
    const host = await ready();
    const request = new Request("https://api.getbeam.fyi/a%20b/?email=x%40y.z&https:=1", {
      method: "POST",
      body: "raw-bytes",
      headers: { "CF-Connecting-IP": "203.0.113.9", "X-Signature": "abc" },
      redirect: "manual",
    });
    await host.api.fetch(request);
    const { url, init } = host.container.forwarded[0]!;
    expect(url).toBe("http://api.getbeam.fyi/a%20b/?email=x%40y.z&https:=1");
    expect(init).toBe(request); // method, headers, body and redirect mode as they came
    expect(init.redirect).toBe("manual");
    expect(init.bodyUsed).toBe(false);
  });

  it("returns a redirect from the API as it is", async () => {
    const host = await ready();
    const redirect = new Response(null, { status: 307, headers: { Location: "http://x/y/" } });
    host.container.respond = async () => redirect;
    expect(await host.api.fetch(get())).toBe(redirect);
  });

  it("never sends a POST twice when the connection fails", async () => {
    const host = await ready();
    host.container.respond = async () => {
      throw new TypeError("connection lost to secret-host");
    };
    const post = new Request("https://api.getbeam.fyi/api/v1/x", { method: "POST", body: "1" });
    const response = await host.api.fetch(post);
    expect(response.status).toBe(503);
    expect(response.headers.get("Retry-After")).toBe("5");
    expect(await response.text()).not.toContain("secret-host");
    expect(host.container.forwarded).toHaveLength(1);
    expect(host.container.starts).toHaveLength(1);
  });

  it("returns 503 when the Durable Object call itself fails", async () => {
    const calls: unknown[][] = [];
    const env = {
      BEAM_API: {
        getByName: (...args: unknown[]) => {
          calls.push(args);
          return {
            fetch: async () => {
              throw new Error("object reset");
            },
          };
        },
      },
    };
    const response = await worker.fetch!(get() as never, env as never, {} as never);
    expect(response.status).toBe(503);
    expect(calls).toEqual([["main", { locationHint: "apac" }]]);
  });
});

describe("503 responses", () => {
  const stopped = () => new Host(bindings({ SERVICE_STATE: "stop" })).api;

  it("mirror Origin on the ingest path only", async () => {
    const headers = { Origin: "https://shop.example" };
    const ingest = await stopped().fetch(
      new Request("https://api.getbeam.fyi/api/v1/events/ingest?email=a%40b.c", { headers }),
    );
    expect(ingest.headers.get("Access-Control-Allow-Origin")).toBe("https://shop.example");
    expect(ingest.headers.get("Access-Control-Allow-Credentials")).toBe("true");
    expect(await ingest.text()).not.toContain("email");

    const other = await stopped().fetch(new Request("https://api.getbeam.fyi/x", { headers }));
    expect(other.headers.get("Access-Control-Allow-Origin")).toBeNull();
    expect(JSON.stringify([...other.headers]) + (await other.text())).not.toContain("shop.example");
  });
});

describe("cron tick", () => {
  it("starts the container, then leaves a running one alone", async () => {
    const host = new Host();
    for (let i = 0; i < 3; i++) {
      const tick = host.api.tick();
      await advance(1_000);
      await tick;
    }
    expect(host.container.starts).toHaveLength(1);
    expect(host.container.signals).toEqual([]);
  });

  it("brings a crashed container back and reports the crash as an error", async () => {
    const host = new Host();
    const first = host.api.tick();
    await advance(1_000);
    await first;
    host.container.exitWith(137);
    await advance(50);
    expect(logs).toContain('error {"event":"container_exited","code":137}');
    const second = host.api.tick();
    await advance(1_000);
    await second;
    expect(host.container.starts).toHaveLength(2);
    expect(host.container.running).toBe(true);
  });

  it.each([0, 143])("logs exit code %i as a normal stop", async (code) => {
    const host = new Host();
    const tick = host.api.tick();
    await advance(1_000);
    await tick;
    host.container.exitWith(code);
    await advance(50);
    expect(logs).toContain(`info {"event":"container_exited","code":${code}}`);
    expect(logs.filter((line) => line.startsWith("error"))).toEqual([]);
  });

  it("restarts with the new environment when a setting changed", async () => {
    const host = new Host();
    const first = host.api.tick();
    await advance(1_000);
    await first;

    host.container.drainMs = 3_000;
    host.redeploy(bindings({ SENDGRID_API_KEY: "rotated" }));
    // A request alone must not restart it.
    const during = host.api.fetch(get());
    await advance(500);
    expect((await during).status).toBe(200);
    expect(host.container.signals).toEqual([]);

    const second = host.api.tick();
    await advance(1_000);
    // A request that arrives during the restart waits for the new process.
    const waiting = host.api.fetch(get("/during-restart"));
    await advance(5_000);
    await second;
    expect((await waiting).status).toBe(200);
    expect(host.container.signals).toEqual([15]);
    expect(host.container.destroyed).toBe(0);
    expect(host.container.starts).toHaveLength(2);
    expect(host.container.starts[1]!.env!["SENDGRID_API_KEY"]).toBe("rotated");
    expect(logs.join("\n")).not.toContain("rotated");
  });

  it("does not restart when a new version keeps the same settings", async () => {
    const host = new Host();
    const first = host.api.tick();
    await advance(1_000);
    await first;
    host.redeploy(bindings());
    expect(host.container.timeouts).toHaveLength(2); // set again by the constructor
    const second = host.api.tick();
    await advance(1_000);
    await second;
    expect(host.container.starts).toHaveLength(1);
  });

  it("destroys a container that ignores SIGTERM, then starts the new one", async () => {
    const host = new Host();
    const first = host.api.tick();
    await advance(1_000);
    await first;
    host.container.drainMs = Number.POSITIVE_INFINITY;
    host.redeploy(bindings({ FLAG_PROFILE: "all" }));
    const second = host.api.tick();
    await advance(STOP_GRACE_MS - 1_000);
    expect(host.container.destroyed).toBe(0);
    await advance(3_000);
    await second;
    expect(host.container.destroyed).toBe(1);
    expect(host.container.starts).toHaveLength(2);
    expect(host.container.starts[1]!.env!["DAILY_DIGEST_ENABLED"]).toBe("true");
  });

  it("stops the container and answers 503 when SERVICE_STATE is stop", async () => {
    const host = new Host();
    const first = host.api.tick();
    await advance(1_000);
    await first;
    host.redeploy(bindings({ SERVICE_STATE: "stop" }));
    const second = host.api.tick();
    await advance(1_000);
    await second;
    expect(host.container.running).toBe(false);
    expect((await host.api.fetch(get())).status).toBe(503);
    await host.api.tick();
    expect(host.container.starts).toHaveLength(1);
    expect(host.container.forwarded).toHaveLength(0);
  });

  it("keeps a running container when a required name disappears", async () => {
    const host = new Host();
    const first = host.api.tick();
    await advance(1_000);
    await first;
    host.redeploy(bindings({ DATABASE_URL: "" }));
    await host.api.tick();
    expect(host.container.running).toBe(true);
    expect(host.container.signals).toEqual([]);
  });
});
