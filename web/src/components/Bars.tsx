export interface BarItem {
  label: string;
  value: number;
  displayValue: string;
  tone?: "danger" | "warn" | "info" | "safe";
}

interface BarsProps {
  title: string;
  items: BarItem[];
  maxValue?: number;
}

const BAR_COLORS: Record<NonNullable<BarItem["tone"]>, string> = {
  danger: "#dc2626",
  warn: "#d97706",
  info: "#2563eb",
  safe: "#059669",
};

export function Bars({ title, items, maxValue = 100 }: BarsProps) {
  const rowHeight = 36;
  const labelWidth = 128;
  const chartWidth = 220;
  const valueWidth = 68;
  const totalWidth = labelWidth + chartWidth + valueWidth;
  const totalHeight = Math.max(items.length * rowHeight + 8, 44);
  const safeMax = maxValue > 0 ? maxValue : 1;

  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
      <h3 className="mb-3 text-sm font-bold text-slate-900">{title}</h3>
      <svg
        viewBox={`0 0 ${totalWidth} ${totalHeight}`}
        className="w-full overflow-visible"
        role="img"
        aria-label={title}
      >
        <title>{title}</title>
        {items.map((item, idx) => {
          const y = idx * rowHeight + 6;
          const clamped = Math.max(0, Math.min(safeMax, item.value));
          const barW = (clamped / safeMax) * chartWidth;
          const fill = BAR_COLORS[item.tone ?? "info"];

          return (
            <g key={item.label} transform={`translate(0, ${y})`}>
              <text
                x={0}
                y={16}
                className="fill-slate-700 text-[12px] font-medium"
              >
                {item.label}
              </text>
              <rect
                x={labelWidth}
                y={4}
                width={chartWidth}
                height={18}
                rx={4}
                fill="#f1f5f9"
              />
              <rect
                x={labelWidth}
                y={4}
                width={barW}
                height={18}
                rx={4}
                fill={fill}
              />
              <text
                x={labelWidth + chartWidth + 8}
                y={17}
                className="fill-slate-900 font-mono text-[12px] font-semibold"
              >
                {item.displayValue}
              </text>
            </g>
          );
        })}
      </svg>
    </div>
  );
}
