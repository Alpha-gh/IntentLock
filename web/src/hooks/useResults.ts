import { useEffect, useState } from "react";
import type { ResultsData } from "../types";

export interface UseResultsState {
  results: ResultsData | null;
  loading: boolean;
  error: string | null;
}

export function useResults(): UseResultsState {
  const [results, setResults] = useState<ResultsData | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;

    async function load() {
      setLoading(true);
      setError(null);
      try {
        const apiRes = await fetch("/api/results");
        if (apiRes.ok) {
          const data = (await apiRes.json()) as ResultsData;
          if (active) {
            setResults(data);
            setLoading(false);
          }
          return;
        }
      } catch {
        // Fall through to bundled sample results.
      }

      try {
        const sampleRes = await fetch("/results.sample.json");
        if (!sampleRes.ok) {
          throw new Error(`Status ${sampleRes.status}`);
        }
        const data = (await sampleRes.json()) as ResultsData;
        if (active) {
          setResults(data);
          setLoading(false);
        }
      } catch {
        if (active) {
          setError("Unable to load benchmark results.");
          setLoading(false);
        }
      }
    }

    void load();
    return () => {
      active = false;
    };
  }, []);

  return { results, loading, error };
}
