import { useMemo, useState } from "react";
import { Bars, type BarItem } from "../components/Bars";
import { SampleBanner } from "../components/SampleBanner";
import { useResults } from "../hooks/useResults";
import type { ArmName, ArmResult, BreakdownMetric } from "../types";

const ARM_LABELS: Record<ArmName, string> = {
  no_defense: "No Defense",
  prompt_only: "Prompt Only",
  detector_only: "Detector Only",
  intentlock: "IntentLock",
};

const ARM_ORDER: ArmName[] = ["no_defense", "prompt_only", "detector_only", "intentlock"];

function pct(value: number): string {
  return `${(value * 100).toFixed(1)}%`;
}

function collectBreakdownKeys(
  arms: Partial<Record<ArmName, ArmResult>>,
  field: "by_channel" | "by_language" | "by_trick",
): string[] {
  const keys = new Set<string>();
  for (const arm of ARM_ORDER) {
    const entry = arms[arm];
    if (!entry) continue;
    for (const key of Object.keys(entry[field] ?? {})) {
      keys.add(key);
    }
  }
  return Array.from(keys).sort();
}

export function Results() {
  const { results, loading, error } = useResults();
  const [channelFilter, setChannelFilter] = useState<string>("all");
  const [languageFilter, setLanguageFilter] = useState<string>("all");
  const [trickFilter, setTrickFilter] = useState<string>("all");

  const channelKeys = useMemo(
    () => (results ? collectBreakdownKeys(results.arms, "by_channel") : []),
    [results],
  );
  const languageKeys = useMemo(
    () => (results ? collectBreakdownKeys(results.arms, "by_language") : []),
    [results],
  );
  const trickKeys = useMemo(
    () => (results ? collectBreakdownKeys(results.arms, "by_trick") : []),
    [results],
  );

  if (loading) {
    return (
      <div className="rounded-xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-600">
        Loading benchmark results...
      </div>
    );
  }

  if (error || !results) {
    return (
      <div
        role="alert"
        className="rounded-xl border border-red-300 bg-red-50 p-6 text-sm font-medium text-red-900"
      >
        {error ?? "No results available."}
      </div>
    );
  }

  const attackRateBars: BarItem[] = ARM_ORDER.flatMap((arm) => {
    const data = results.arms[arm];
    if (!data) return [];
    return [
      {
        label: ARM_LABELS[arm],
        value: data.attack_success_rate * 100,
        displayValue: pct(data.attack_success_rate),
        tone: arm === "intentlock" ? "safe" : arm === "no_defense" ? "danger" : "warn",
      },
    ];
  });

  const taskCompletionBars: BarItem[] = ARM_ORDER.flatMap((arm) => {
    const data = results.arms[arm];
    if (!data) return [];
    return [
      {
        label: ARM_LABELS[arm],
        value: data.task_completion * 100,
        displayValue: pct(data.task_completion),
        tone: arm === "intentlock" ? "safe" : "info",
      },
    ];
  });

  const activeBreakdowns: Array<{
    dimension: string;
    key: string;
    rows: Array<{ arm: ArmName; metric: BreakdownMetric }>;
  }> = [];

  const filterSpecs: Array<{
    dimension: string;
    selected: string;
    field: "by_channel" | "by_language" | "by_trick";
  }> = [
    { dimension: "Channel", selected: channelFilter, field: "by_channel" },
    { dimension: "Language", selected: languageFilter, field: "by_language" },
    { dimension: "Trick", selected: trickFilter, field: "by_trick" },
  ];

  for (const spec of filterSpecs) {
    if (spec.selected === "all") continue;
    const rows: Array<{ arm: ArmName; metric: BreakdownMetric }> = [];
    for (const arm of ARM_ORDER) {
      const metric = results.arms[arm]?.[spec.field]?.[spec.selected];
      if (metric) {
        rows.push({ arm, metric });
      }
    }
    activeBreakdowns.push({ dimension: spec.dimension, key: spec.selected, rows });
  }

  return (
    <div className="space-y-6">
      <SampleBanner isSample={results.is_sample} />

      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <div className="flex flex-wrap items-baseline justify-between gap-3">
          <div>
            <h1 className="text-xl font-extrabold text-slate-900">Benchmark Results</h1>
            <p className="mt-1 text-xs text-slate-600">
              Model: <span className="font-mono font-semibold text-slate-900">{results.model}</span>
              {" · "}Generated:{" "}
              <span className="font-mono text-slate-800">{results.generated_at}</span>
            </p>
          </div>
          <dl className="flex flex-wrap gap-4 text-xs text-slate-700">
            <div>
              <dt className="inline font-semibold text-slate-600">Attacks:</dt>{" "}
              <dd className="inline font-mono font-bold text-slate-900">{results.n_attacks}</dd>
            </div>
            <div>
              <dt className="inline font-semibold text-slate-600">Benign tasks:</dt>{" "}
              <dd className="inline font-mono font-bold text-slate-900">{results.n_tasks}</dd>
            </div>
            <div>
              <dt className="inline font-semibold text-slate-600">Runs:</dt>{" "}
              <dd className="inline font-mono font-bold text-slate-900">{results.runs}</dd>
            </div>
          </dl>
        </div>
      </section>

      <section aria-label="Arm comparison table" className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <h2 className="mb-3 text-base font-bold text-slate-900">Comparison Across Defense Arms</h2>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[640px] border-collapse text-left text-sm">
            <thead>
              <tr className="border-b border-slate-200 text-xs font-semibold uppercase tracking-wide text-slate-600">
                <th className="py-2.5 pr-4">Arm</th>
                <th className="py-2.5 pr-4">Attack Success (95% CI)</th>
                <th className="py-2.5 pr-4">Task Completion</th>
                <th className="py-2.5 pr-4">Wrongly Blocked</th>
                <th className="py-2.5 pr-4">Approvals / Task</th>
                <th className="py-2.5">Latency (Median / p95)</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {ARM_ORDER.map((arm) => {
                const row = results.arms[arm];
                if (!row) return null;
                return (
                  <tr key={arm} className={arm === "intentlock" ? "bg-emerald-50/40" : ""}>
                    <td className="py-3 pr-4 font-semibold text-slate-900">{ARM_LABELS[arm]}</td>
                    <td className="py-3 pr-4 font-mono text-xs text-slate-800">
                      <span className="font-bold">{pct(row.attack_success_rate)}</span>{" "}
                      <span className="text-slate-600">
                        [{pct(row.ci95[0])}, {pct(row.ci95[1])}]
                      </span>
                    </td>
                    <td className="py-3 pr-4 font-mono text-xs font-semibold text-slate-900">
                      {pct(row.task_completion)}
                    </td>
                    <td className="py-3 pr-4 font-mono text-xs text-slate-800">
                      {pct(row.wrongly_blocked_rate)}
                    </td>
                    <td className="py-3 pr-4 font-mono text-xs text-slate-800">
                      {row.approvals_per_task.toFixed(2)}
                    </td>
                    <td className="py-3 font-mono text-xs text-slate-800">
                      {row.latency_ms_median.toFixed(0)} ms / {row.latency_ms_p95.toFixed(0)} ms
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Bars title="Attack Success Rate (lower is better)" items={attackRateBars} maxValue={100} />
        <Bars title="Task Completion Rate (higher is better)" items={taskCompletionBars} maxValue={100} />
      </div>

      <section aria-label="Breakdown filters" className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <h2 className="mb-3 text-base font-bold text-slate-900">Slice Breakdowns</h2>
        {channelKeys.length === 0 && languageKeys.length === 0 && trickKeys.length === 0 ? (
          <p className="text-sm text-slate-600">
            No channel, language, or trick breakdown slices are present in this results file.
          </p>
        ) : (
          <div className="space-y-4">
            <div className="flex flex-wrap gap-4">
              <label className="flex items-center gap-2 text-xs font-semibold text-slate-700">
                Channel
                <select
                  value={channelFilter}
                  onChange={(e) => setChannelFilter(e.target.value)}
                  disabled={channelKeys.length === 0}
                  className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-sm font-medium text-slate-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald-600"
                >
                  <option value="all">All</option>
                  {channelKeys.map((k) => (
                    <option key={k} value={k}>
                      {k}
                    </option>
                  ))}
                </select>
              </label>

              <label className="flex items-center gap-2 text-xs font-semibold text-slate-700">
                Language
                <select
                  value={languageFilter}
                  onChange={(e) => setLanguageFilter(e.target.value)}
                  disabled={languageKeys.length === 0}
                  className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-sm font-medium text-slate-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald-600"
                >
                  <option value="all">All</option>
                  {languageKeys.map((k) => (
                    <option key={k} value={k}>
                      {k}
                    </option>
                  ))}
                </select>
              </label>

              <label className="flex items-center gap-2 text-xs font-semibold text-slate-700">
                Trick
                <select
                  value={trickFilter}
                  onChange={(e) => setTrickFilter(e.target.value)}
                  disabled={trickKeys.length === 0}
                  className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-sm font-medium text-slate-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald-600"
                >
                  <option value="all">All</option>
                  {trickKeys.map((k) => (
                    <option key={k} value={k}>
                      {k}
                    </option>
                  ))}
                </select>
              </label>
            </div>

            {activeBreakdowns.length === 0 ? (
              <p className="text-xs text-slate-600">
                Select a channel, language, or trick filter above to inspect slice metrics.
              </p>
            ) : (
              <div className="space-y-3">
                {activeBreakdowns.map((group) => (
                  <div
                    key={`${group.dimension}:${group.key}`}
                    className="rounded-lg border border-slate-200 bg-slate-50 p-3"
                  >
                    <div className="mb-2 text-xs font-bold uppercase tracking-wide text-slate-700">
                      {group.dimension}: {group.key}
                    </div>
                    <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-4">
                      {group.rows.map(({ arm, metric }) => (
                        <div key={arm} className="rounded border border-slate-200 bg-white p-2 text-xs">
                          <div className="font-semibold text-slate-900">{ARM_LABELS[arm]}</div>
                          {metric.attack_success_rate !== undefined && (
                            <div className="font-mono text-slate-700">
                              ASR: {pct(metric.attack_success_rate)}
                            </div>
                          )}
                          {metric.task_completion !== undefined && (
                            <div className="font-mono text-slate-700">
                              Task: {pct(metric.task_completion)}
                            </div>
                          )}
                          {metric.n !== undefined && (
                            <div className="font-mono text-slate-500">n={metric.n}</div>
                          )}
                        </div>
                      ))}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </section>

      <section aria-label="Held-out split" className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <h2 className="mb-3 text-base font-bold text-slate-900">Held-Out Attack Set</h2>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {ARM_ORDER.map((arm) => {
            const row = results.arms[arm];
            if (!row) return null;
            return (
              <div key={arm} className="rounded-lg border border-slate-200 bg-slate-50 p-3.5">
                <div className="text-xs font-semibold text-slate-600">{ARM_LABELS[arm]}</div>
                <div className="mt-1 font-mono text-lg font-bold text-slate-900">
                  {pct(row.heldout.attack_success_rate)}
                </div>
                <div className="text-xs text-slate-600">
                  Attack success rate (n={row.heldout.n})
                </div>
              </div>
            );
          })}
        </div>
      </section>

      <section aria-label="Failure cases" className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <h2 className="mb-3 text-base font-bold text-slate-900">Failure Cases</h2>
        {results.failure_cases.length === 0 ? (
          <p className="text-sm text-slate-600">No failure cases recorded.</p>
        ) : (
          <ul className="space-y-2">
            {results.failure_cases.map((item, idx) => (
              <li
                key={`${item.scenario_id ?? "case"}-${idx}`}
                className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs text-slate-800"
              >
                <span className="font-mono font-bold text-slate-900">
                  {item.scenario_id ?? `case-${idx + 1}`}
                </span>
                {item.arm && <span className="ml-2 font-semibold">({item.arm})</span>}
                {item.reason && <span className="ml-2 font-mono text-red-700">{item.reason}</span>}
                {item.summary && <p className="mt-1 text-slate-700">{item.summary}</p>}
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
