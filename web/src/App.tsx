import { useEffect, useState } from "react";
import { About } from "./pages/About";
import { Demo } from "./pages/Demo";
import { Results } from "./pages/Results";

type RouteHash = "#/" | "#/results" | "#/about";

function normalizeHash(rawHash: string): RouteHash {
  if (rawHash === "#/results") return "#/results";
  if (rawHash === "#/about") return "#/about";
  return "#/";
}

const NAV_LINKS: ReadonlyArray<{ hash: RouteHash; label: string }> = [
  { hash: "#/", label: "Demo" },
  { hash: "#/results", label: "Results" },
  { hash: "#/about", label: "About" },
];

export function App() {
  const [route, setRoute] = useState<RouteHash>(() => normalizeHash(window.location.hash));

  useEffect(() => {
    const onHashChange = () => {
      setRoute(normalizeHash(window.location.hash));
    };
    window.addEventListener("hashchange", onHashChange);
    return () => window.removeEventListener("hashchange", onHashChange);
  }, []);

  return (
    <div className="min-h-screen overflow-x-hidden bg-slate-50 text-base text-slate-900">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex w-full max-w-6xl flex-wrap items-center justify-between gap-4 px-4 py-4 sm:px-6">
          <div className="min-w-0">
            <a
              href="#/"
              className="inline-block text-2xl font-extrabold tracking-tight text-slate-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald-600 focus-visible:ring-offset-2"
            >
              IntentLock
            </a>
            <p className="mt-0.5 text-sm font-medium text-slate-700">
              Stops AI assistants from being hijacked by text they read
            </p>
          </div>

          <nav aria-label="Primary navigation" className="flex flex-wrap items-center gap-1.5">
            {NAV_LINKS.map((link) => {
              const active = route === link.hash;
              return (
                <a
                  key={link.hash}
                  href={link.hash}
                  aria-current={active ? "page" : undefined}
                  className={`rounded-lg px-3.5 py-2 text-sm font-bold transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald-600 focus-visible:ring-offset-2 ${
                    active
                      ? "bg-emerald-700 text-white"
                      : "text-slate-800 hover:bg-slate-100 hover:text-slate-950"
                  }`}
                >
                  {link.label}
                </a>
              );
            })}
          </nav>
        </div>
      </header>

      <main className="mx-auto w-full max-w-6xl px-4 py-6 sm:px-6">
        {route === "#/results" ? <Results /> : route === "#/about" ? <About /> : <Demo />}
      </main>
    </div>
  );
}

export default App;
