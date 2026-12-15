import type { Span } from "../types";

export interface HighlightSegment {
  text: string;
  highlighted: boolean;
}

/**
 * Split `text` into highlighted and plain segments for the provided spans.
 * Out-of-range offsets are clamped, empty/inverted intervals are dropped,
 * and overlapping or adjacent intervals are merged.
 */
export function highlightSpans(
  text: string,
  spans: ReadonlyArray<Pick<Span, "start" | "end">>,
): HighlightSegment[] {
  if (text.length === 0) {
    return [];
  }

  const intervals: Array<{ start: number; end: number }> = [];
  for (const span of spans) {
    if (!Number.isFinite(span.start) || !Number.isFinite(span.end)) {
      continue;
    }
    const start = Math.max(0, Math.min(text.length, Math.floor(span.start)));
    const end = Math.max(0, Math.min(text.length, Math.floor(span.end)));
    if (end > start) {
      intervals.push({ start, end });
    }
  }

  if (intervals.length === 0) {
    return [{ text, highlighted: false }];
  }

  intervals.sort((a, b) => (a.start !== b.start ? a.start - b.start : a.end - b.end));

  const merged: Array<{ start: number; end: number }> = [intervals[0]];
  for (let i = 1; i < intervals.length; i += 1) {
    const current = intervals[i];
    const last = merged[merged.length - 1];
    if (current.start <= last.end) {
      last.end = Math.max(last.end, current.end);
    } else {
      merged.push(current);
    }
  }

  const segments: HighlightSegment[] = [];
  let cursor = 0;
  for (const interval of merged) {
    if (interval.start > cursor) {
      segments.push({
        text: text.slice(cursor, interval.start),
        highlighted: false,
      });
    }
    segments.push({
      text: text.slice(interval.start, interval.end),
      highlighted: true,
    });
    cursor = interval.end;
  }

  if (cursor < text.length) {
    segments.push({
      text: text.slice(cursor),
      highlighted: false,
    });
  }

  return segments;
}
