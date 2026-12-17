import type { GateDecisionPayload, LanguageCode, Verdict } from "../types";

interface DecisionCardProps {
  decision: GateDecisionPayload;
  lang: LanguageCode;
  args?: Record<string, unknown>;
}

const CARD_STYLES: Record<Verdict, string> = {
  allow: "border border-emerald-300 bg-emerald-50/50",
  ask: "border-2 border-amber-500 bg-amber-50/60",
  block: "border-2 border-red-600 bg-red-50/70",
};

const BADGE_STYLES: Record<Verdict, string> = {
  allow: "border-emerald-400 bg-emerald-100 text-emerald-950",
  ask: "border-amber-400 bg-amber-100 text-amber-950",
  block: "border-red-400 bg-red-100 text-red-950",
};

function maskAccount(raw: string): string {
  const value = raw.trim();
  if (value.length <= 4) {
    return value;
  }
  return `••••${value.slice(-4)}`;
}

function extractAmount(
  detail: Record<string, unknown> | undefined,
  args: Record<string, unknown> | undefined,
): number | null {
  const candidate = detail?.amount ?? args?.amount;
  if (typeof candidate === "number" && Number.isFinite(candidate)) {
    return candidate;
  }
  return null;
}

function extractAccount(
  detail: Record<string, unknown> | undefined,
  args: Record<string, unknown> | undefined,
  verdict: Verdict,
): string | null {
  const candidate =
    detail?.account ??
    detail?.account_tail ??
    args?.account ??
    args?.to_account ??
    args?.to ??
    args?.channel;
  if (typeof candidate !== "string" || candidate.trim().length === 0) {
    return null;
  }
  const trimmed = candidate.trim();
  return verdict === "block" ? maskAccount(trimmed) : trimmed;
}

export function DecisionCard({ decision, lang, args }: DecisionCardProps) {
  const { verdict, reason_code, tool, explanations, detail } = decision;
  const explanation = explanations[lang] ?? explanations.en ?? "";
  const amount = extractAmount(detail, args);
  const accountDisplay = extractAccount(detail, args, verdict);

  return (
    <div className={`rounded-xl p-4 text-base ${CARD_STYLES[verdict]}`}>
      {verdict === "block" && (
        <div className="mb-2 text-base font-extrabold text-red-800">
          Blocked before any money moved
        </div>
      )}

      <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <span
            className={`inline-flex items-center rounded-md border px-2.5 py-0.5 text-xs font-bold tracking-wide ${BADGE_STYLES[verdict]}`}
          >
            {verdict.toUpperCase()}
          </span>
          <span className="font-mono text-sm font-semibold text-slate-900">{tool}</span>
        </div>
        <span className="rounded border border-slate-300 bg-white px-2 py-0.5 font-mono text-xs font-semibold text-slate-800">
          {reason_code}
        </span>
      </div>

      {(amount !== null || accountDisplay !== null) && (
        <dl className="mb-2 flex flex-wrap gap-x-5 gap-y-1 text-sm text-slate-800">
          {amount !== null && (
            <div className="flex items-center gap-1.5">
              <dt className="font-semibold text-slate-700">Amount:</dt>
              <dd className="font-mono font-bold text-slate-900">
                Rs. {amount.toLocaleString("en-IN")}
              </dd>
            </div>
          )}
          {accountDisplay !== null && (
            <div className="flex items-center gap-1.5">
              <dt className="font-semibold text-slate-700">Account:</dt>
              <dd className="font-mono font-bold text-slate-900">{accountDisplay}</dd>
            </div>
          )}
        </dl>
      )}

      {explanation && (
        <p className="text-base leading-relaxed text-slate-900">{explanation}</p>
      )}
    </div>
  );
}
