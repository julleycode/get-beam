import { describe, expect, it } from "vitest";
import { formatPositiveRate } from "./engage-track-record";

describe("formatPositiveRate", () => {
  it("always gives the sample size with the rate", () => {
    expect(formatPositiveRate({ positive_rate: 0.4, sample_size: 30 }, 5)).toEqual({
      rate: "40%",
      sample: "of 30 people",
    });
  });

  it("gives no rate below the minimum sample, and one at it", () => {
    expect(formatPositiveRate({ positive_rate: 1, sample_size: 4 }, 5)).toBeNull();
    expect(formatPositiveRate({ positive_rate: 1, sample_size: 5 }, 5)?.rate).toBe("100%");
  });

  it("separates an unknown rate from a measured zero", () => {
    expect(formatPositiveRate({ positive_rate: null, sample_size: 9 }, 5)).toBeNull();
    expect(formatPositiveRate({ positive_rate: 0, sample_size: 9 }, 5)?.rate).toBe("0%");
  });
});
