import { describe, expect, it } from "vitest";
import { formatPositiveRate } from "./engage-track-record";

describe("formatPositiveRate", () => {
  it("always shows the sample size next to the rate", () => {
    expect(formatPositiveRate({ positive_rate: 2 / 3, sample_size: 3 })).toBe(
      "67% of 3 people",
    );
    expect(formatPositiveRate({ positive_rate: 1, sample_size: 1 })).toBe(
      "100% of 1 person",
    );
  });

  it("separates an unknown rate from a measured zero", () => {
    expect(formatPositiveRate({ positive_rate: null, sample_size: 1 })).toBe(
      "Not enough data",
    );
    expect(formatPositiveRate({ positive_rate: 0, sample_size: 4 })).toBe(
      "0% of 4 people",
    );
  });
});
