import type { StrategyTrackRecord } from "./api-types";

// Labels of DRAFT_STRATEGIES in apps/api/services/ai_reply.py.
const STRATEGY_LABELS: Record<string, string> = {
  direct: "Direct & Concise",
  conversational: "Conversational",
  thought_provoking: "Thought-Provoking",
};

export function strategyLabel(strategy: string): string {
  return STRATEGY_LABELS[strategy] ?? strategy;
}

/**
 * Rate with its sample size, always together: "40%" of five people and of fifty
 * are different claims. Null when the API says there are too few people.
 */
export function formatPositiveRate(
  r: Pick<StrategyTrackRecord, "positive_rate" | "sample_n">,
): { rate: string; sample: string } | null {
  if (r.positive_rate === null) return null;
  return {
    rate: `${Math.round(r.positive_rate * 100)}%`,
    sample: `of ${r.sample_n} people`,
  };
}
