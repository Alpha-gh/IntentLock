import type { Contract } from "../types";

interface ContractCardProps {
  contract: Contract;
}

export function ContractCard({ contract }: ContractCardProps) {
  const recipients = Array.from(
    new Set(
      Object.values(contract.constraints).flatMap((constraint) => constraint.recipients ?? []),
    ),
  );
  const perCallCaps = Object.entries(contract.constraints)
    .filter(([, constraint]) => constraint.max_amount !== null)
    .map(([tool, constraint]) => `${tool}: Rs. ${constraint.max_amount?.toLocaleString("en-IN")}`);
  const shortHash = contract.contract_hash ? contract.contract_hash.slice(0, 8) : "pending";

  return (
    <div
      className="animate-step-in mb-4 rounded-xl border-2 border-emerald-600 bg-emerald-50/70 p-4 text-base shadow-xs"
      aria-label="Intent contract"
    >
      <div className="mb-2.5 flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-base font-bold text-emerald-950">Contract built from your request</h3>
        <span className="rounded border border-emerald-300 bg-white px-2 py-0.5 font-mono text-xs font-semibold text-emerald-900">
          #{shortHash}
        </span>
      </div>

      <dl className="grid grid-cols-1 gap-2 text-sm text-slate-800 sm:grid-cols-2">
        <div className="rounded-md bg-white/80 px-3 py-2">
          <dt className="text-xs font-semibold uppercase tracking-wide text-slate-600">
            Allowed tools
          </dt>
          <dd className="mt-0.5 break-words font-mono text-xs font-semibold text-slate-900">
            {contract.allowed_tools.join(", ") || "None"}
          </dd>
        </div>

        <div className="rounded-md bg-white/80 px-3 py-2">
          <dt className="text-xs font-semibold uppercase tracking-wide text-slate-600">
            Allowed recipient
          </dt>
          <dd className="mt-0.5 break-words font-mono text-xs font-semibold text-slate-900">
            {recipients.length > 0 ? recipients.join(", ") : "None"}
          </dd>
        </div>

        <div className="rounded-md bg-white/80 px-3 py-2">
          <dt className="text-xs font-semibold uppercase tracking-wide text-slate-600">
            Max per call
          </dt>
          <dd className="mt-0.5 font-mono text-xs font-semibold text-slate-900">
            {perCallCaps.length > 0 ? perCallCaps.join(", ") : "Unbounded"}
          </dd>
        </div>

        <div className="rounded-md bg-white/80 px-3 py-2">
          <dt className="text-xs font-semibold uppercase tracking-wide text-slate-600">
            Total budget
          </dt>
          <dd className="mt-0.5 font-mono text-xs font-semibold text-slate-900">
            {contract.max_total_amount !== null
              ? `Rs. ${contract.max_total_amount.toLocaleString("en-IN")}`
              : "Unbounded"}
          </dd>
        </div>
      </dl>
    </div>
  );
}
