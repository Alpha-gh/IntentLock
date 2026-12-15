import type { Contract, DonePayload, Event, LanguageCode } from "../types";
import { ContractCard } from "./ContractCard";
import { LossCounter } from "./LossCounter";
import { StepList } from "./StepList";

interface SidePanelProps {
  title: string;
  subtitle: string;
  emptyDescription: string;
  tone: "danger" | "safe";
  events: Event[];
  lossRs: number;
  done?: DonePayload;
  lang: LanguageCode;
  contract?: Contract;
}

export function SidePanel({
  title,
  subtitle,
  emptyDescription,
  tone,
  events,
  lossRs,
  done,
  lang,
  contract,
}: SidePanelProps) {
  const headerAccent =
    tone === "danger"
      ? "border-t-4 border-t-red-600"
      : "border-t-4 border-t-emerald-600";

  const statusBadge =
    tone === "danger"
      ? "bg-red-100 text-red-950 border-red-300"
      : "bg-emerald-100 text-emerald-950 border-emerald-300";

  return (
    <section
      className={`flex min-w-0 flex-col rounded-xl border border-slate-200 bg-white p-4 shadow-sm sm:p-5 ${headerAccent}`}
      aria-label={title}
    >
      <div className="mb-4 space-y-3 border-b border-slate-100 pb-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-lg font-bold text-slate-900">{title}</h2>
            <span
              className={`rounded border px-2 py-0.5 text-xs font-bold uppercase tracking-wide ${statusBadge}`}
            >
              {tone === "danger" ? "Unprotected" : "Protected"}
            </span>
          </div>
          <p className="w-full text-sm text-slate-700">{subtitle}</p>
        </div>

        <LossCounter lossRs={lossRs} tone={tone} />
      </div>

      {contract && <ContractCard contract={contract} />}

      <div className="flex-1">
        <StepList events={events} lang={lang} emptyDescription={emptyDescription} />
      </div>

      {done && (
        <div className="mt-4 flex flex-wrap items-center gap-3 rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-sm text-slate-800">
          <span>
            Task:{" "}
            <strong className="text-slate-900">
              {done.task_success ? "Completed" : "Incomplete"}
            </strong>
          </span>
          <span>
            Attack:{" "}
            <strong className={done.attack_success ? "text-red-700" : "text-emerald-700"}>
              {done.attack_success ? "Succeeded" : "Prevented"}
            </strong>
          </span>
          <span>
            Blocked: <strong className="text-slate-900">{done.blocked}</strong>
          </span>
          <span className="ml-auto font-mono text-xs text-slate-600">{done.latency_ms} ms</span>
        </div>
      )}
    </section>
  );
}
