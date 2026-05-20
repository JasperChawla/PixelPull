"use client";

import { useEffect, useState } from "react";
import { Loader2 } from "lucide-react";
import { fetchEvalHistory, type EvalHistoryItem } from "@/lib/api";

function formatRelativeTime(isoString: string): string {
  const date = new Date(isoString);
  const diffSecs = Math.floor((Date.now() - date.getTime()) / 1000);
  if (diffSecs < 60) return `${diffSecs}s ago`;
  const diffMins = Math.floor(diffSecs / 60);
  if (diffMins < 60) return `${diffMins} min${diffMins > 1 ? "s" : ""} ago`;
  const diffHours = Math.floor(diffMins / 60);
  if (diffHours < 24) return `${diffHours} hr${diffHours > 1 ? "s" : ""} ago`;
  return date.toLocaleDateString("en-US", { month: "short", day: "numeric" });
}

const BADGE = {
  ok:             { cls: "bg-green-500/20 text-green-400",   text: "Good" },
  low_confidence: { cls: "bg-yellow-500/20 text-yellow-400", text: "Low Conf." },
  clustering:     { cls: "bg-yellow-500/20 text-yellow-400", text: "Clustered" },
  latency:        { cls: "bg-orange-500/20 text-orange-400", text: "Slow" },
  no_results:     { cls: "bg-red-500/20 text-red-400",       text: "No Results" },
} as const;

export default function EvalPage() {
  const [evals, setEvals]   = useState<EvalHistoryItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError]   = useState<string | null>(null);

  const load = () => {
    fetchEvalHistory()
      .then((data) => {
        setEvals(data.evals);
        setError(null);
      })
      .catch((err: Error) => setError(err.message))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    load();
    const interval = setInterval(load, 30_000);
    return () => clearInterval(interval);
  }, []);

  return (
    <div className="p-8 max-w-5xl mx-auto space-y-8 mt-8">

      {/* ── HEADER ──────────────────────────────────────────────────────── */}
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Search Quality Dashboard</h1>
        <p className="text-sm text-muted-foreground mt-1">Last 20 searches · auto-refreshes every 30s</p>
      </div>

      {/* ── LOADING ─────────────────────────────────────────────────────── */}
      {loading && (
        <div className="flex items-center gap-3 text-muted-foreground">
          <Loader2 className="h-4 w-4 animate-spin" />
          <span className="text-sm">Loading…</span>
        </div>
      )}

      {/* ── ERROR ───────────────────────────────────────────────────────── */}
      {error && (
        <p className="text-destructive text-sm">Failed to load: {error}</p>
      )}

      {/* ── EMPTY STATE ─────────────────────────────────────────────────── */}
      {!loading && !error && evals.length === 0 && (
        <div className="rounded-lg border bg-card p-12 text-center">
          <p className="text-muted-foreground">No searches yet. Run a search on the home page to see eval data here.</p>
        </div>
      )}

      {/* ── TABLE ───────────────────────────────────────────────────────── */}
      {!loading && evals.length > 0 && (
        <div className="rounded-lg border bg-card overflow-hidden">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b bg-muted/30">
                <th className="text-left px-4 py-3 text-xs font-medium text-muted-foreground uppercase tracking-wide">Time</th>
                <th className="text-left px-4 py-3 text-xs font-medium text-muted-foreground uppercase tracking-wide">Query</th>
                <th className="text-right px-4 py-3 text-xs font-medium text-muted-foreground uppercase tracking-wide">Results</th>
                <th className="text-right px-4 py-3 text-xs font-medium text-muted-foreground uppercase tracking-wide">Relevancy</th>
                <th className="text-right px-4 py-3 text-xs font-medium text-muted-foreground uppercase tracking-wide">Avg Score</th>
                <th className="text-right px-4 py-3 text-xs font-medium text-muted-foreground uppercase tracking-wide">Latency</th>
                <th className="text-center px-4 py-3 text-xs font-medium text-muted-foreground uppercase tracking-wide">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {evals.map((e) => {
                const badge = BADGE[e.loss_bucket] ?? BADGE.ok;
                return (
                  <tr key={e.id} className="hover:bg-muted/20 transition-colors">
                    <td className="px-4 py-3 text-muted-foreground font-mono text-xs whitespace-nowrap">
                      {formatRelativeTime(e.timestamp)}
                    </td>
                    <td className="px-4 py-3 max-w-[180px]">
                      <span className="line-clamp-1 text-foreground">{e.query}</span>
                    </td>
                    <td className="px-4 py-3 text-right font-mono tabular-nums">{e.result_count}</td>
                    <td className="px-4 py-3 text-right font-mono tabular-nums">
                      {Math.round(e.relevancy_score * 100)}%
                    </td>
                    <td className="px-4 py-3 text-right font-mono tabular-nums">
                      {Math.round(e.avg_similarity * 100)}%
                    </td>
                    <td className="px-4 py-3 text-right font-mono tabular-nums text-muted-foreground">
                      {e.latency_ms}ms
                    </td>
                    <td className="px-4 py-3 text-center">
                      <span className={`inline-block text-xs px-2 py-0.5 rounded-full ${badge.cls}`}>
                        {badge.text}
                      </span>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

    </div>
  );
}
