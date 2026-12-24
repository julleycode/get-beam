import type { PlaybookTrackRecord } from "./api-types";

/**
 * Rate with its sample size, always together: "100%" from one person and from
 * fifty are different claims. No identified contact means no rate, not 0%.
 */
export function formatPositiveRate(
  p: Pick<PlaybookTrackRecord, "positive_rate" | "sample_size">,
): string {
  if (p.positive_rate === null) return "Not enough data";
  const people = p.sample_size === 1 ? "person" : "people";
  return `${Math.round(p.positive_rate * 100)}% of ${p.sample_size} ${people}`;
}
