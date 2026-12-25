import { DurableObject } from "cloudflare:workers";
import { buildContainerConfig, hashEnv, type ContainerConfig } from "./env.ts";
import { log } from "./log.ts";
import { unavailable } from "./responses.ts";

export const PORT = 8000;
/** How long one HTTP request waits for a starting container. */
export const REQUEST_WAIT_MS = 25_000;
/** How long a start may take before it counts as failed. Cron waits this long. */
export const START_DEADLINE_MS = 90_000;
/** After a failed start, answer 503 at once for this long. */
export const START_COOLDOWN_MS = 10_000;
/** How long the old process gets to finish its requests after SIGTERM. */
export const STOP_GRACE_MS = 40_000;
/** How long destroy() may take before a tick stops waiting for it. */
export const DESTROY_TIMEOUT_MS = 10_000;
/** One /health call to a process that is still booting. */
export const PROBE_TIMEOUT_MS = 1_000;
/** One /health call to a process that has been up: it may just be busy. */
export const HEALTH_TIMEOUT_MS = 10_000;
/** This many failed cron ticks in a row mean the API hangs. */
export const HEALTH_FAILURES_BEFORE_RESTART = 3;
/** How long to wait for the report of an exit that already happened. */
export const EXIT_REPORT_MS = 1_000;
/** An unexpected exit sooner than this after becoming healthy is an early one. */
export const EARLY_EXIT_MS = 2 * 60 * 1000;
/** Longest wait between crashes. Below the cron interval, so each tick can try. */
export const MAX_CRASH_BACKOFF_MS = 40_000;
export const PROBE_INTERVAL_MS = 250;
export const INACTIVITY_TIMEOUT_MS = 10 * 60 * 1000;

const SIGTERM = 15;
/** 143 = 128 + SIGTERM: the normal result of a requested stop. */
const CLEAN_EXIT_CODES = new Set([0, 143]);
const HASH_KEY = "envHash";

export type BeamEnv = { BEAM_API: DurableObjectNamespace<BeamApi> } & Record<string, unknown>;

/** One container process, from start (or adoption) to exit. */
interface Run {
  exited: Promise<void>;
  healthySince?: number;
  /** This object asked for the exit, so it is not a crash. */
  stopRequested: boolean;
}

class StartFailed extends Error {}

const sleep = (ms: number) => new Promise<void>((resolve) => setTimeout(resolve, ms));

/** True when `work` settles within `ms`; its rejection counts as settled. */
async function settlesWithin(work: Promise<unknown>, ms: number): Promise<boolean> {
  let timer: ReturnType<typeof setTimeout> | null = null;
  const timeout = new Promise<false>((resolve) => {
    timer = setTimeout(() => resolve(false), ms);
  });
  const settled = work.then(
    () => true as const,
    () => true as const,
  );
  try {
    return await Promise.race([settled, timeout]);
  } finally {
    clearTimeout(timer);
  }
}

/** No wait after a single early exit, then 10 s, 20 s and 40 s. */
function crashBackoffMs(earlyExits: number): number {
  if (earlyExits < 2) return 0;
  return Math.min(START_COOLDOWN_MS * 2 ** (earlyExits - 2), MAX_CRASH_BACKOFF_MS);
}

function exitCodeOf(error: unknown): number | undefined {
  const code = (error as { exitCode?: unknown } | null)?.exitCode;
  if (typeof code === "number") return code;
  const match = /exit code: (\d+)/.exec(String(error));
  return match ? Number(match[1]) : undefined;
}

/**
 * Owns the single API container: starts it, waits for it, forwards requests to
 * it, and restarts it when its configuration changes.
 */
export class BeamApi extends DurableObject<BeamEnv> {
  private ready = false;
  private starting: Promise<void> | undefined;
  private stopping: Promise<void> | undefined;
  private ticking: Promise<void> | undefined;
  private run: Run | undefined;
  private cooldownUntil = 0;
  private earlyExits = 0;
  private healthFailures = 0;
  /** The API answered a request since the current health check began. */
  private answered = false;

  constructor(ctx: DurableObjectState, env: BeamEnv) {
    super(ctx, env);
    const container = ctx.container;
    if (container?.running) {
      // A new Worker version replaced this object while the container kept
      // running. The timeout and the exit watcher do not carry over.
      this.watch(container);
      void ctx.blockConcurrencyWhile(() => this.keepAwake(container));
    }
  }

  override async fetch(request: Request): Promise<Response> {
    if (this.serviceState() === "stop") return unavailable(request, 60);
    if (!(await this.waitUntilReady(REQUEST_WAIT_MS))) {
      const cooldownSeconds = Math.ceil((this.cooldownUntil - Date.now()) / 1000);
      return unavailable(request, Math.max(10, cooldownSeconds));
    }
    try {
      // Only the scheme changes. The request goes through untouched and unread,
      // and is sent once: a POST must never be delivered twice.
      const url = request.url.replace(/^https:/, "http:");
      const response = await this.container().getTcpPort(PORT).fetch(url, request);
      this.answered = true;
      return response;
    } catch (error) {
      this.ready = false; // probe again before the next request
      log("error", "container_request_failed", { error: (error as Error)?.name ?? "unknown" });
      return unavailable(request, 5);
    }
  }

  /** Cron entry point: keep one container running with the current settings. */
  async tick(): Promise<void> {
    this.ticking ??= this.maintain().finally(() => {
      this.ticking = undefined;
    });
    await this.ticking;
  }

  private async maintain(): Promise<void> {
    const container = this.container();
    if (this.serviceState() === "stop") {
      await this.stop("service_state_stop");
      return;
    }
    const config = this.config();
    if (config.missing.length > 0) return; // a running container keeps its settings
    if (this.starting) await settlesWithin(this.starting, START_DEADLINE_MS);
    if (container.running) {
      const current = await this.ctx.storage.get<string>(HASH_KEY);
      if (current !== (await hashEnv(config.env))) await this.stop("config_changed");
      else if (this.ready) await this.restartIfHung(container);
    }
    if (!(await this.waitUntilReady(START_DEADLINE_MS))) log("error", "container_not_ready");
  }

  /**
   * `running` only says that the process exists. Restart it when it answered
   * neither /health nor any request during the check, several ticks in a row.
   */
  private async restartIfHung(container: Container): Promise<void> {
    this.answered = false;
    const healthy = await this.isHealthy(container, HEALTH_TIMEOUT_MS);
    if (!this.ready || !container.running) return; // it exited; the caller restarts it
    if (healthy || this.answered) {
      this.healthFailures = 0;
      return;
    }
    this.healthFailures += 1;
    const failures = this.healthFailures;
    if (failures < HEALTH_FAILURES_BEFORE_RESTART) {
      log("error", "container_health_check_failed", { failures });
      return;
    }
    log("error", "container_unresponsive_restarting", { failures });
    await this.stop("unresponsive");
  }

  private container(): Container {
    const container = this.ctx.container;
    if (!container) throw new Error("No container is bound to this Durable Object");
    return container;
  }

  private serviceState(): "run" | "stop" {
    const value = this.env["SERVICE_STATE"];
    if (value === "stop") return "stop";
    if (value !== "run") log("error", "unknown_service_state_using_run");
    return "run";
  }

  /** Current settings for the container. Logs problems by name only. */
  private config(): ContainerConfig {
    const config = buildContainerConfig(this.env);
    if (config.missing.length > 0) log("error", "required_names_missing", { names: config.missing });
    if (config.unlisted.length > 0) log("error", "bindings_not_forwarded", { names: config.unlisted });
    if (config.ignoredFlags.length > 0) {
      log("error", "flag_bindings_ignored_use_flag_profile", { names: config.ignoredFlags });
    }
    if (config.unknownProfile !== undefined) log("error", "unknown_flag_profile_using_baseline");
    return config;
  }

  private async waitUntilReady(waitMs: number): Promise<boolean> {
    const container = this.container();
    if (this.ready && container.running) return true;
    // `running` can turn false just before the exit is reported, and only the
    // report says whether to back off.
    if (!container.running && this.run) await settlesWithin(this.run.exited, EXIT_REPORT_MS);
    if (!this.starting) {
      if (Date.now() < this.cooldownUntil) return false;
      this.starting = this.start()
        .catch((error: unknown) => {
          this.cooldownUntil = Date.now() + START_COOLDOWN_MS;
          log("error", "container_start_failed", {
            reason: error instanceof StartFailed ? error.message : String(error).slice(0, 200),
          });
        })
        .finally(() => {
          this.starting = undefined;
        });
      // The start outlives the request that asked for it.
      this.ctx.waitUntil(this.starting);
    }
    await settlesWithin(this.starting, waitMs);
    return this.ready;
  }

  private async start(): Promise<void> {
    if (this.stopping) await this.stopping;
    const container = this.container();
    const probeTimeoutMs = container.running ? HEALTH_TIMEOUT_MS : PROBE_TIMEOUT_MS;
    if (!container.running) {
      const config = this.config();
      if (config.missing.length > 0) throw new StartFailed("required names missing");
      await this.ctx.storage.put(HASH_KEY, await hashEnv(config.env));
      container.start({ enableInternet: true, env: config.env });
      this.watch(container);
      log("info", "container_starting", { profile: config.profile });
    }
    await this.keepAwake(container);

    const deadline = Date.now() + START_DEADLINE_MS;
    while (Date.now() < deadline) {
      if (!container.running) throw new StartFailed("container exited while starting");
      if (await this.isHealthy(container, probeTimeoutMs)) {
        this.ready = true;
        this.healthFailures = 0;
        if (this.run) this.run.healthySince ??= Date.now();
        log("info", "container_ready");
        return;
      }
      await sleep(PROBE_INTERVAL_MS);
    }
    // Do not leave a stuck process behind: the next attempt must start fresh.
    if (this.run) this.run.stopRequested = true;
    await this.destroy(container, "not healthy in time");
    throw new StartFailed("not healthy in time");
  }

  private async destroy(container: Container, reason: string): Promise<void> {
    if (!(await settlesWithin(container.destroy(reason), DESTROY_TIMEOUT_MS))) {
      log("error", "container_destroy_timed_out");
    }
  }

  /** Whether /health answers in time. The app does no database or Redis work there. */
  private async isHealthy(container: Container, timeoutMs: number): Promise<boolean> {
    const abort = new AbortController();
    const timer = setTimeout(() => abort.abort(), timeoutMs);
    try {
      const response = await container
        .getTcpPort(PORT)
        .fetch("http://container/health", { signal: abort.signal });
      await response.body?.cancel();
      return response.ok;
    } catch {
      return false; // not listening, or no answer in time
    } finally {
      clearTimeout(timer);
    }
  }

  private async keepAwake(container: Container): Promise<void> {
    try {
      await container.setInactivityTimeout(INACTIVITY_TIMEOUT_MS);
    } catch (error) {
      // The cron tick keeps the container awake anyway.
      log("error", "inactivity_timeout_failed", { error: (error as Error)?.name ?? "unknown" });
    }
  }

  private watch(container: Container): void {
    const run: Run = { exited: Promise.resolve(), stopRequested: false };
    run.exited = container
      .monitor()
      .then(
        () => 0,
        (error: unknown) => {
          const code = exitCodeOf(error);
          // No exit code: the platform could not run the container. Its message
          // is the only clue, and it never contains the environment.
          if (code === undefined) {
            log("error", "container_failed", { reason: String(error).slice(0, 200) });
          }
          return code;
        },
      )
      .then((code) => {
        if (this.run === run) {
          this.ready = false;
          this.run = undefined;
        }
        if (code !== undefined) {
          log(CLEAN_EXIT_CODES.has(code) ? "info" : "error", "container_exited", { code });
        }
        if (!run.stopRequested) this.backOffAfterExit(run);
      });
    this.run = run;
    this.ctx.waitUntil(run.exited);
  }

  /** Slows down restarts when the container keeps exiting early on its own. */
  private backOffAfterExit(run: Run): void {
    const healthyMs = run.healthySince === undefined ? 0 : Date.now() - run.healthySince;
    this.earlyExits = healthyMs < EARLY_EXIT_MS ? this.earlyExits + 1 : 0;
    const waitMs = crashBackoffMs(this.earlyExits);
    if (waitMs === 0) return;
    this.cooldownUntil = Math.max(this.cooldownUntil, Date.now() + waitMs);
    log("error", "container_crash_backoff", { earlyExits: this.earlyExits, waitMs });
  }

  private async stop(reason: string): Promise<void> {
    this.stopping ??= this.stopNow(reason).finally(() => {
      this.stopping = undefined;
    });
    await this.stopping;
  }

  private async stopNow(reason: string): Promise<void> {
    const container = this.container();
    this.ready = false;
    if (!container.running) return;
    log("info", "container_stopping", { reason });
    if (!this.run) this.watch(container);
    const run = this.run;
    if (run) run.stopRequested = true;
    try {
      container.signal(SIGTERM);
    } catch {
      // Already gone; the wait below confirms it.
    }
    const stopped = run ? await settlesWithin(run.exited, STOP_GRACE_MS) : false;
    if (!stopped || container.running) await this.destroy(container, reason);
  }
}
