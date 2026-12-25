import { setImmediate as realSetImmediate } from "node:timers";
import { vi } from "vitest";
import { BeamApi, type BeamEnv } from "../src/container.ts";

export interface Forwarded {
  url: string;
  init: Request;
}

/** Waits `ms` (forever for Infinity), or rejects when `signal` aborts. */
function delay(ms: number, signal: AbortSignal): Promise<void> {
  if (ms === 0) return Promise.resolve();
  return new Promise((resolve, reject) => {
    if (Number.isFinite(ms)) setTimeout(resolve, ms);
    signal.addEventListener("abort", () => reject(new Error("aborted")), { once: true });
  });
}

/** Behaves like `ctx.container` with the `default` scheduling policy. */
export class FakeContainer {
  running = false;
  starts: Array<{ enableInternet?: boolean; env?: Record<string, string> }> = [];
  signals: number[] = [];
  destroyed = 0;
  timeouts: number[] = [];
  forwarded: Forwarded[] = [];
  /** Milliseconds from start() to the first healthy answer. */
  healthyAfterMs = 0;
  /** Milliseconds from SIGTERM to exit; Infinity ignores the signal. */
  drainMs = 0;
  /** Milliseconds a listening process takes to answer /health; Infinity hangs. */
  healthDelayMs = 0;
  healthProbes = 0;
  respond: (url: string, init: Request) => Promise<Response> = async () => new Response("ok");
  private startedAt = 0;
  private settle: ((error?: Error) => void) | undefined;
  private exit: Promise<void> = Promise.resolve();

  start(options: { enableInternet?: boolean; env?: Record<string, string> }): void {
    if (this.running) throw new Error("already running");
    this.running = true;
    this.startedAt = Date.now();
    this.starts.push(options);
    this.exit = new Promise((resolve, reject) => {
      this.settle = (error) => (error ? reject(error) : resolve());
    });
    this.exit.catch(() => {});
  }

  monitor(): Promise<void> {
    return this.exit;
  }

  exitWith(code: number): void {
    this.running = false;
    this.settle?.(
      code === 0
        ? undefined
        : Object.assign(new Error(`Container exited with unexpected exit code: ${code}`), {
            exitCode: code,
          }),
    );
  }

  signal(signo: number): void {
    this.signals.push(signo);
    if (Number.isFinite(this.drainMs)) setTimeout(() => this.exitWith(143), this.drainMs);
  }

  async destroy(): Promise<void> {
    this.destroyed += 1;
    this.running = false;
    this.settle?.();
  }

  async setInactivityTimeout(ms: number): Promise<void> {
    this.timeouts.push(ms);
  }

  getTcpPort(port: number) {
    if (port !== 8000) throw new Error(`unexpected port ${port}`);
    return {
      fetch: async (url: string, init: Request): Promise<Response> => {
        if (!this.running) throw new Error("not running");
        if (url === "http://container/health") {
          if (Date.now() - this.startedAt < this.healthyAfterMs) throw new Error("not listening");
          this.healthProbes += 1;
          await delay(this.healthDelayMs, init.signal);
          return new Response("ok");
        }
        this.forwarded.push({ url, init });
        return this.respond(url, init);
      },
    };
  }
}

export const REQUIRED = {
  DATABASE_URL: "postgresql+asyncpg://db.example/beam",
  APP_SECRET_KEY: "app-secret-value",
  ENCRYPTION_KEY: "encryption-value",
  TOKEN_ENCRYPTION_KEY: "token-encryption-value",
};

export function bindings(extra: Record<string, unknown> = {}): Record<string, unknown> {
  return { SERVICE_STATE: "run", FLAG_PROFILE: "baseline", ...REQUIRED, ...extra };
}

/** One Durable Object with its storage; `redeploy` replaces the object only. */
export class Host {
  container = new FakeContainer();
  storage = new Map<string, unknown>();
  api!: BeamApi;

  constructor(vars: Record<string, unknown> = bindings()) {
    this.redeploy(vars);
  }

  redeploy(vars: Record<string, unknown>): void {
    const ctx = {
      container: this.container,
      storage: {
        get: async (key: string) => this.storage.get(key),
        put: async (key: string, value: unknown) => void this.storage.set(key, value),
      },
      waitUntil: () => {},
      blockConcurrencyWhile: (work: () => Promise<unknown>) => work(),
    };
    this.api = new BeamApi(ctx as unknown as DurableObjectState, vars as unknown as BeamEnv);
  }
}

/** Advance fake time in small steps, draining promise callbacks in between. */
export async function advance(ms: number): Promise<void> {
  const step = 50;
  for (let elapsed = 0; elapsed < ms; elapsed += step) {
    await new Promise((resolve) => realSetImmediate(resolve));
    await vi.advanceTimersByTimeAsync(Math.min(step, ms - elapsed));
  }
  await new Promise((resolve) => realSetImmediate(resolve));
}
