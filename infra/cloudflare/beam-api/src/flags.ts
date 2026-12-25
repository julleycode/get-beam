import flags from "../config/flags.json" with { type: "json" };

export type FlagProfile = "baseline" | "all";

export interface ResolvedFlags {
  profile: FlagProfile;
  /** Set when FLAG_PROFILE was not a known profile and baseline was used. */
  unknownProfile?: string;
  /** Names to set to "true". Every other flag keeps its `False` code default. */
  on: string[];
}

/**
 * Every on/off switch that is `False` in apps/api/config.py, one line each in
 * config/flags.json:
 *   "baseline"     on in both profiles
 *   "all"          on only under FLAG_PROFILE=all
 *   "off: reason"  never on
 */
export const FLAGS: Record<string, string> = flags;

export function resolveFlags(requested: string | undefined): ResolvedFlags {
  const known = requested === "baseline" || requested === "all";
  const profile: FlagProfile = known ? requested : "baseline";
  const on = Object.keys(FLAGS).filter(
    (name) => FLAGS[name] === "baseline" || (profile === "all" && FLAGS[name] === "all"),
  );
  return known ? { profile, on } : { profile, unknownProfile: requested ?? "(unset)", on };
}
