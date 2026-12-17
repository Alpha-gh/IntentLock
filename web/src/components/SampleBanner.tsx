interface SampleBannerProps {
  isSample?: boolean;
}

export function SampleBanner({ isSample }: SampleBannerProps) {
  if (!isSample) {
    return null;
  }

  return (
    <div
      role="status"
      className="rounded-lg border border-red-300 bg-red-600 px-4 py-2.5 text-center text-sm font-bold tracking-wide text-white shadow-sm"
    >
      SAMPLE DATA - not real results
    </div>
  );
}
