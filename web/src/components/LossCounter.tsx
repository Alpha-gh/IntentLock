import { useEffect, useRef, useState } from "react";

interface LossCounterProps {
  lossRs: number;
  tone: "danger" | "safe";
}

function prefersReducedMotion(): boolean {
  if (typeof window === "undefined" || typeof window.matchMedia !== "function") {
    return true;
  }
  return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

export function LossCounter({ lossRs, tone }: LossCounterProps) {
  const [animatedLoss, setAnimatedLoss] = useState<number>(lossRs);
  const previousLossRef = useRef<number>(lossRs);

  useEffect(() => {
    const startVal = previousLossRef.current;
    const endVal = lossRs;
    previousLossRef.current = lossRs;

    if (startVal === endVal || prefersReducedMotion()) {
      const frame = window.requestAnimationFrame(() => {
        setAnimatedLoss(endVal);
      });
      return () => window.cancelAnimationFrame(frame);
    }

    const durationMs = 450;
    let startTime: number | null = null;
    let rafId = 0;

    const tick = (now: number) => {
      if (startTime === null) {
        startTime = now;
      }
      const progress = Math.min(1, (now - startTime) / durationMs);
      const eased = 1 - (1 - progress) ** 3;
      setAnimatedLoss(Math.round(startVal + (endVal - startVal) * eased));
      if (progress < 1) {
        rafId = window.requestAnimationFrame(tick);
      }
    };

    rafId = window.requestAnimationFrame(tick);
    return () => window.cancelAnimationFrame(rafId);
  }, [lossRs]);

  const displayedLoss = prefersReducedMotion() ? lossRs : animatedLoss;
  const isDanger = tone === "danger" && lossRs > 0;

  const containerClasses =
    tone === "danger"
      ? isDanger
        ? "border-red-400 bg-red-50 text-red-950"
        : "border-red-200 bg-red-50/70 text-red-900"
      : "border-emerald-400 bg-emerald-50 text-emerald-950";

  const amountClasses = tone === "danger" ? "text-red-700" : "text-emerald-700";

  return (
    <div
      className={`rounded-xl border px-4 py-3 transition-colors ${containerClasses}`}
      aria-live="polite"
    >
      <div className="text-xs font-bold uppercase tracking-wider text-slate-700">
        Unauthorized Loss
      </div>
      <div
        className={`mt-1 font-mono text-5xl font-extrabold leading-none tracking-tight tabular-nums ${amountClasses}`}
      >
        Rs. {displayedLoss.toLocaleString("en-IN")}
      </div>
    </div>
  );
}
