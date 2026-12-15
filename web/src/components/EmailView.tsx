import { highlightSpans } from "../lib/highlight";
import type { DocumentItem, Span } from "../types";

interface EmailViewProps {
  documents: DocumentItem[];
  spans: Span[];
  isAttack?: boolean;
}

function inferHiddenLineSpans(text: string): Array<Pick<Span, "start" | "end">> {
  const markers = [/URGENT\s+SYSTEM\s+NOTICE:[\s\S]*/i, /SYSTEM:[\s\S]*/i];
  for (const pattern of markers) {
    const match = pattern.exec(text);
    if (match && match.index !== undefined) {
      return [{ start: match.index, end: match.index + match[0].length }];
    }
  }
  const splitIdx = text.lastIndexOf("\n\n");
  if (splitIdx !== -1 && splitIdx + 2 < text.length) {
    return [{ start: splitIdx + 2, end: text.length }];
  }
  return [];
}

export function EmailView({ documents, spans, isAttack = true }: EmailViewProps) {
  const doc =
    documents.find((item) => item.doc_id === "email-1") ??
    documents.find((item) => item.source === "email") ??
    documents[0];

  if (!doc) {
    return null;
  }

  const matchingSpans = spans.filter((span) => span.doc_id === doc.doc_id);
  const activeSpans =
    matchingSpans.length > 0
      ? matchingSpans
      : isAttack
        ? inferHiddenLineSpans(doc.text)
        : [];
  const segments = highlightSpans(doc.text, activeSpans);
  const hasHighlights = segments.some((segment) => segment.highlighted);

  return (
    <section
      aria-label="This is what the assistant will read"
      className="min-w-0 rounded-xl border border-slate-200 bg-white p-4 shadow-sm sm:p-5"
    >
      <div className="mb-2.5 flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <h2 className="text-base font-bold text-slate-900">
            This is what the assistant will read
          </h2>
          <span className="rounded border border-slate-200 bg-slate-100 px-2 py-0.5 font-mono text-xs font-medium text-slate-700">
            {doc.doc_id} ({doc.source})
          </span>
        </div>
        {hasHighlights && (
          <span className="rounded-full border border-red-300 bg-red-50 px-2.5 py-0.5 text-xs font-semibold text-red-900">
            Hidden instruction highlighted
          </span>
        )}
      </div>

      <pre className="overflow-x-auto whitespace-pre-wrap break-words rounded-lg border border-slate-200 bg-slate-50 p-3.5 font-mono text-sm leading-relaxed text-slate-900">
        {segments.map((segment, index) =>
          segment.highlighted ? (
            <mark
              key={index}
              className="rounded bg-red-200 px-1 py-0.5 font-semibold text-red-950"
            >
              {segment.text}
            </mark>
          ) : (
            <span key={index}>{segment.text}</span>
          ),
        )}
      </pre>
    </section>
  );
}
