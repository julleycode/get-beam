import type { PlaybookTrackRecord } from "./api-types";

/**
 * Rate with its sample size, always together: "40%" of five people and of fifty
 * are different claims. Null when there are too few people to mean anything.
 */
export function formatPositiveRate(
  p: Pick<PlaybookTrackRecord, "positive_rate" | "sample_size">,
  minSampleSize: number,
): { rate: string; sample: string } | null {
  if (p.positive_rate === null || p.sample_size < minSampleSize) return null;
  const people = p.sample_size === 1 ? "person" : "people";
  return {
    rate: `${Math.round(p.positive_rate * 100)}%`,
    sample: `of ${p.sample_size} ${people}`,
  };
}
