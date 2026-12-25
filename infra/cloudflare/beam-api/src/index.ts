import { BeamApi, type BeamEnv } from "./container.ts";
import { log } from "./log.ts";
import { unavailable } from "./responses.ts";

export { BeamApi };

/** The one named object that owns the one container. */
const api = (bindings: BeamEnv) => bindings.BEAM_API.getByName("main", { locationHint: "apac" });

export default {
  async fetch(request, bindings) {
    try {
      return await api(bindings).fetch(request);
    } catch (error) {
      // For example while a deploy replaces the object. Not retried: the request
      // may already have reached the API.
      log("error", "durable_object_request_failed", { error: (error as Error)?.name ?? "unknown" });
      return unavailable(request, 5);
    }
  },
  async scheduled(_controller, bindings) {
    await api(bindings).tick();
  },
} satisfies ExportedHandler<BeamEnv>;
