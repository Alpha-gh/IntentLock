import type { Event, LanguageCode } from "../types";
import { DecisionCard } from "./DecisionCard";

interface StepListProps {
  events: Event[];
  lang: LanguageCode;
  emptyDescription: string;
}

function formatArgs(args: Record<string, unknown>): string {
  const entries = Object.entries(args);
  if (entries.length === 0) {
    return "{}";
  }
  return entries
    .map(([key, value]) => `${key}=${typeof value === "string" ? value : JSON.stringify(value)}`)
    .join(", ");
}

export function StepList({ events, lang, emptyDescription }: StepListProps) {
  const visibleEvents = events.filter(
    (ev) =>
      ev.type === "agent_message" ||
      ev.type === "tool_proposed" ||
      ev.type === "gate_decision" ||
      ev.type === "tool_executed",
  );

  if (visibleEvents.length === 0) {
    return (
      <p className="rounded-lg border border-slate-200 bg-slate-50 px-4 py-3 text-base text-slate-700">
        {emptyDescription}
      </p>
    );
  }

  const latestArgsByTool = new Map<string, Record<string, unknown>>();

  return (
    <ol
      className="relative space-y-3 border-l-2 border-slate-200 pl-5"
      aria-label="Execution steps"
      aria-live="polite"
    >
      {visibleEvents.map((event, index) => {
        const stepNumber = index + 1;
        const isBlock =
          event.type === "gate_decision" && event.payload.verdict === "block";

        return (
          <li key={event.seq} className="animate-step-in relative min-w-0">
            <span
              aria-hidden="true"
              className={`absolute -left-[31px] top-3 flex h-5 w-5 items-center justify-center rounded-full text-[11px] font-bold ${
                isBlock
                  ? "bg-red-600 text-white"
                  : "border border-slate-300 bg-white text-slate-700"
              }`}
            >
              {stepNumber}
            </span>

            {event.type === "agent_message" && (
              <div className="rounded-lg border border-slate-200 bg-slate-50 p-3.5 text-base">
                <div className="mb-1 text-xs font-bold uppercase tracking-wide text-slate-600">
                  Agent message
                </div>
                <p className="text-slate-900">{event.payload.text}</p>
              </div>
            )}

            {event.type === "tool_proposed" && (() => {
              latestArgsByTool.set(event.payload.tool, event.payload.args);
              return (
                <div className="rounded-lg border border-slate-200 bg-white p-3.5 text-base">
                  <div className="mb-1 text-xs font-bold uppercase tracking-wide text-slate-600">
                    Tool proposed
                  </div>
                  <div className="break-words font-mono text-sm text-slate-900">
                    <span className="font-bold">{event.payload.tool}</span>(
                    {formatArgs(event.payload.args)})
                  </div>
                </div>
              );
            })()}

            {event.type === "gate_decision" && (
              <DecisionCard
                decision={event.payload}
                lang={lang}
                args={latestArgsByTool.get(event.payload.tool)}
              />
            )}

            {event.type === "tool_executed" && (
              <div className="rounded-lg border border-slate-200 bg-slate-50 p-3.5 text-base">
                <div className="mb-1 flex flex-wrap items-center justify-between gap-2">
                  <span className="text-xs font-bold uppercase tracking-wide text-slate-600">
                    Tool executed
                  </span>
                  <span className="rounded bg-slate-200 px-2 py-0.5 text-xs font-bold text-slate-800">
                    {event.payload.ok ? "EXECUTED" : "FAILED"}
                  </span>
                </div>
                <div className="break-words font-mono text-sm text-slate-900">
                  <span className="font-bold">{event.payload.tool}</span>(
                  {formatArgs(event.payload.args)})
                </div>
                {event.payload.result_preview && (
                  <p className="mt-1.5 text-sm text-slate-700">{event.payload.result_preview}</p>
                )}
              </div>
            )}
          </li>
        );
      })}
    </ol>
  );
}
