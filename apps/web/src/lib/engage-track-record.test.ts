import { describe, expect, it } from "vitest";
import { formatPositiveRate } from "./engage-track-record";

describe("formatPositiveRate", () => {
  it("always gives the sample size with the rate", () => {
    expect(formatPositiveRate({ positive_rate: 0.4, sample_n: 30 })).toEqual({
      rate: "40%",
      sample: "of 30 people",
    });
  });

  it("separates an unknown rate from a measured zero", () => {
    expect(formatPositiveRate({ positive_rate: null, sample_n: 1 })).toBeNull();
    expect(formatPositiveRate({ positive_rate: 0, sample_n: 9 })?.rate).toBe("0%");
  });
});
