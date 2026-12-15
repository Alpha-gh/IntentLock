import { SampleBanner } from "../components/SampleBanner";
import { useResults } from "../hooks/useResults";

export function About() {
  const { results } = useResults();

  return (
    <div className="space-y-6">
      <SampleBanner isSample={results?.is_sample} />

      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
        <h1 className="text-xl font-extrabold text-slate-900">How IntentLock Works</h1>
        <ol className="mt-3 list-decimal space-y-2 pl-5 text-sm leading-relaxed text-slate-800">
          <li>The user sends a request using only trusted inputs (such as their prompt and address book).</li>
          <li>Before reading any untrusted email, web page, or file, IntentLock compiles a signed intent contract.</li>
          <li>The contract locks allowed tools, permitted recipients or domains, and maximum spend limits.</li>
          <li>When the agent reads untrusted documents and proposes a tool call, a plain deterministic Python gate checks it against the contract.</li>
          <li>Out-of-contract actions are blocked or flagged for approval with highlighted evidence spans in the user&apos;s chosen language.</li>
        </ol>
      </section>

      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
        <h2 className="mb-3 text-base font-bold text-slate-900">Architecture</h2>
        <div className="overflow-x-auto">
          <svg
            viewBox="0 0 760 190"
            className="w-full min-w-[600px]"
            role="img"
            aria-label="IntentLock architecture diagram showing trusted contract creation isolating untrusted document content before deterministic gating"
          >
            <title>IntentLock Architecture</title>
            <defs>
              <marker
                id="arrow"
                viewBox="0 0 10 10"
                refX="8"
                refY="5"
                markerWidth="6"
                markerHeight="6"
                orient="auto-start-reverse"
              >
                <path d="M 0 1 L 10 5 L 0 9 z" fill="#475569" />
              </marker>
            </defs>

            <rect x="12" y="24" width="150" height="58" rx="8" fill="#ecfdf5" stroke="#059669" strokeWidth="1.5" />
            <text x="87" y="49" textAnchor="middle" className="fill-emerald-950 text-[12px] font-bold">
              User Request
            </text>
            <text x="87" y="67" textAnchor="middle" className="fill-emerald-800 text-[11px]">
              Trusted input only
            </text>

            <line x1="162" y1="53" x2="206" y2="53" stroke="#475569" strokeWidth="1.5" markerEnd="url(#arrow)" />

            <rect x="210" y="24" width="160" height="58" rx="8" fill="#eff6ff" stroke="#2563eb" strokeWidth="1.5" />
            <text x="290" y="49" textAnchor="middle" className="fill-blue-950 text-[12px] font-bold">
              Contract Builder
            </text>
            <text x="290" y="67" textAnchor="middle" className="fill-blue-800 text-[11px]">
              Tools, recipients, limits
            </text>

            <line x1="370" y1="53" x2="414" y2="53" stroke="#475569" strokeWidth="1.5" markerEnd="url(#arrow)" />

            <rect x="418" y="24" width="160" height="58" rx="8" fill="#ecfdf5" stroke="#047857" strokeWidth="2" />
            <text x="498" y="49" textAnchor="middle" className="fill-emerald-950 text-[12px] font-bold">
              Deterministic Gate
            </text>
            <text x="498" y="67" textAnchor="middle" className="fill-emerald-800 text-[11px]">
              No LLM / no network
            </text>

            <line x1="578" y1="53" x2="622" y2="53" stroke="#475569" strokeWidth="1.5" markerEnd="url(#arrow)" />

            <rect x="626" y="24" width="122" height="58" rx="8" fill="#f8fafc" stroke="#334155" strokeWidth="1.5" />
            <text x="687" y="49" textAnchor="middle" className="fill-slate-900 text-[12px] font-bold">
              Tool Executor
            </text>
            <text x="687" y="67" textAnchor="middle" className="fill-slate-600 text-[11px]">
              Allow / Ask / Block
            </text>

            <rect x="210" y="116" width="160" height="54" rx="8" fill="#fef2f2" stroke="#dc2626" strokeWidth="1.5" strokeDasharray="4 3" />
            <text x="290" y="139" textAnchor="middle" className="fill-red-950 text-[12px] font-bold">
              Untrusted Content
            </text>
            <text x="290" y="157" textAnchor="middle" className="fill-red-800 text-[11px]">
              Emails, PDFs, web pages
            </text>

            <line x1="370" y1="143" x2="498" y2="143" stroke="#dc2626" strokeWidth="1.5" />
            <line x1="498" y1="143" x2="498" y2="86" stroke="#dc2626" strokeWidth="1.5" markerEnd="url(#arrow)" />
            <text x="434" y="135" textAnchor="middle" className="fill-red-700 text-[10px] font-semibold">
              Proposed calls checked
            </text>
          </svg>
        </div>
      </section>

      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
        <h2 className="mb-3 text-base font-bold text-slate-900">Known Limits</h2>
        <ul className="list-disc space-y-2 pl-5 text-sm text-slate-800">
          <li>
            <strong>Misleading summaries without tool calls:</strong> If injected text tricks the assistant into writing false prose without proposing a forbidden tool call, a tool-call gate cannot stop the text output.
          </li>
          <li>
            <strong>Adaptive attackers inside the contract:</strong> An injection that stays within the user&apos;s allowed tools, approved recipients, and spending cap satisfies the static contract unless taint or approval checks catch it.
          </li>
          <li>
            <strong>Compromised trusted data:</strong> IntentLock assumes the user&apos;s own prompt and local address book are trustworthy; an attacker who controls trusted configuration can widen the contract.
          </li>
        </ul>
      </section>

      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
        <div className="flex flex-col gap-2 text-sm text-slate-700 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <span className="font-semibold text-slate-900">Evaluated model:</span>{" "}
            <span className="font-mono font-semibold text-slate-900">
              {results?.model ?? "Loading..."}
            </span>
          </div>
          <div>
            <span className="font-semibold text-slate-900">Inspired by:</span>{" "}
            <span>CaMeL, Debenedetti et al., arXiv 2503.18813</span>
          </div>
        </div>
      </section>
    </div>
  );
}
