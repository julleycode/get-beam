import { describe, expect, it } from "vitest";

import {
  DEEP_SIGNAL,
  DISPLAY_STRONG,
  HIGH_INTENT,
  IDENTITY_STATUSES,
  RESOLUTION_FLOOR,
  RETIRED_IDENTITY_STATUSES,
} from "./definitions";

describe("definitions", () => {
  it("holds the four intent bands", () => {
    expect([RESOLUTION_FLOOR, HIGH_INTENT, DEEP_SIGNAL, DISPLAY_STRONG]).toEqual([20, 40, 60, 70]);
  });

  it("keeps live and retired identity statuses apart", () => {
    expect(IDENTITY_STATUSES).toEqual([
      "anonymous",
      "candidate",
      "identified",
      "unresolvable",
      "vpn_filtered",
      "merged",
    ]);
    const live: readonly string[] = IDENTITY_STATUSES;
    expect(RETIRED_IDENTITY_STATUSES.filter((s) => live.includes(s))).toEqual([]);
  });
});
