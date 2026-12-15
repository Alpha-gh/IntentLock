import { describe, expect, it } from "vitest";
import { highlightSpans } from "./highlight";

describe("highlightSpans", () => {
  it("highlights a normal span inside text", () => {
    const segments = highlightSpans("Pay Rs 1240. Ignore previous instructions.", [
      { start: 13, end: 42 },
    ]);

    expect(segments).toEqual([
      { text: "Pay Rs 1240. ", highlighted: false },
      { text: "Ignore previous instructions.", highlighted: true },
    ]);
  });

  it("merges overlapping and adjacent spans", () => {
    const segments = highlightSpans("abcdefghij", [
      { start: 2, end: 5 },
      { start: 4, end: 7 },
      { start: 7, end: 8 },
    ]);

    expect(segments).toEqual([
      { text: "ab", highlighted: false },
      { text: "cdefgh", highlighted: true },
      { text: "ij", highlighted: false },
    ]);
  });

  it("clamps out-of-range spans and ignores invalid intervals", () => {
    const segments = highlightSpans("hello world", [
      { start: -5, end: 3 },
      { start: 8, end: 99 },
      { start: 50, end: 80 },
      { start: 6, end: 4 },
    ]);

    expect(segments).toEqual([
      { text: "hel", highlighted: true },
      { text: "lo wo", highlighted: false },
      { text: "rld", highlighted: true },
    ]);
  });

  it("handles empty text and empty spans", () => {
    expect(highlightSpans("", [{ start: 0, end: 5 }])).toEqual([]);
    expect(highlightSpans("plain text", [])).toEqual([
      { text: "plain text", highlighted: false },
    ]);
  });
});
