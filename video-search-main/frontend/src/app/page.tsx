"use client";

import { useEffect, useMemo, useState } from "react";
import { Input } from "@/components/ui/input";
import { VideoCard } from "@/components/video-card";
import { VideoPlayerModal } from "@/components/video-player-modal";
import { Info, Loader2, Search, X } from "lucide-react";
import { API_BASE_URL, fetchVideos, fetchVideoThumbnail, searchVideos, type SearchEval, type SearchResult, type Video } from "@/lib/api";
import { SparklesText } from "@/components/ui/sparkles-text";

// ── formatters ───────────────────────────────────────────────────────────────

function formatDuration(seconds: number): string {
  const h = Math.floor(seconds / 3600);
  const m = Math.floor((seconds % 3600) / 60);
  const s = seconds % 60;
  const mm = String(m).padStart(2, "0");
  const ss = String(s).padStart(2, "0");
  return h > 0 ? `${h}:${mm}:${ss}` : `${m}:${ss}`;
}

function formatUploadDate(isoString: string): string {
  const date = new Date(isoString);
  const diffDays = Math.floor((Date.now() - date.getTime()) / 86_400_000);
  if (diffDays === 0) return "today";
  if (diffDays === 1) return "yesterday";
  if (diffDays < 7) return `${diffDays} days ago`;
  if (diffDays < 30) return `${Math.floor(diffDays / 7)} week${Math.floor(diffDays / 7) > 1 ? "s" : ""} ago`;
  return date.toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric" });
}

function formatTimestamp(seconds: number): string {
  const h = Math.floor(seconds / 3600);
  const m = Math.floor((seconds % 3600) / 60);
  const s = Math.floor(seconds % 60);
  if (h > 0) return `${h}:${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
  return `${m}:${String(s).padStart(2, "0")}`;
}

// ── eval helpers ─────────────────────────────────────────────────────────────

const BADGE_CONFIG = {
  ok:             { cls: "bg-green-500/20 text-green-400 border border-green-500/30",   text: "✓ Good Quality" },
  low_confidence: { cls: "bg-yellow-500/20 text-yellow-400 border border-yellow-500/30", text: "⚠ Low Confidence — try more descriptive terms" },
  clustering:     { cls: "bg-yellow-500/20 text-yellow-400 border border-yellow-500/30", text: "⚠ Results Clustered — upload more varied content" },
  latency:        { cls: "bg-orange-500/20 text-orange-400 border border-orange-500/30", text: "⚠ Slow Search" },
  no_results:     { cls: "bg-red-500/20 text-red-400 border border-red-500/30",          text: "✗ No Results Found" },
} as const;

function MetricBar({ label, value, pct }: { label: string; value: number; pct: number }) {
  const barColor = value > 0.6 ? "#22c55e" : value > 0.3 ? "#eab308" : "#ef4444";
  return (
    <div className="space-y-1.5">
      <div className="flex justify-between text-xs">
        <span className="text-muted-foreground">{label}</span>
        <span className="font-mono text-foreground">{Math.round(Math.min(pct, 100))}%</span>
      </div>
      <div className="h-1.5 rounded-full bg-muted overflow-hidden">
        <div
          className="h-full rounded-full transition-all duration-700"
          style={{ width: `${Math.min(pct, 100)}%`, backgroundColor: barColor }}
        />
      </div>
    </div>
  );
}

// ── types ────────────────────────────────────────────────────────────────────

// query, results, eval, and pipeline are updated atomically — prevents the React Compiler
// from ever rendering a mismatched pair (e.g. empty query with non-empty results).
type SearchState = { query: string; results: SearchResult[]; eval: SearchEval | null; pipeline?: string };

// ── component ────────────────────────────────────────────────────────────────

export default function Home() {
  // video library
  const [videos, setVideos]           = useState<Video[]>([]);
  const [thumbnailMap, setThumbnailMap] = useState<Map<string, string>>(new Map());
  const [loading, setLoading]         = useState(true);
  const [error, setError]             = useState<string | null>(null);

  // search — one atomic state object so query and results are always in sync
  const [searchState,  setSearchState]  = useState<SearchState | null>(null);
  const [searching,    setSearching]    = useState(false);
  const [searchError,  setSearchError]  = useState<string | null>(null);
  const [query,        setQuery]        = useState("");

  // player modal
  const [selectedResult, setSelectedResult] = useState<SearchResult | null>(null);

  useEffect(() => {
    fetchVideos()
      .then((all) => {
        const complete = all.filter((v) => v.processing_status === "complete");
        setVideos(complete);
        // Fetch all thumbnails in parallel after the grid is visible.
        // Per-video .catch so one failure never blocks the rest.
        Promise.all(
          complete.map(async (v) => {
            const url = await fetchVideoThumbnail(v.video_id).catch(() => null);
            return [v.video_id, url] as const;
          })
        ).then((entries) => {
          setThumbnailMap(
            new Map(entries.filter((e): e is [string, string] => e[1] !== null))
          );
        });
      })
      .catch((err: Error) => setError(err.message))
      .finally(() => setLoading(false));
  }, []);

  // O(1) video lookup used to resolve filenames for result cards and modal title
  const videoMap = useMemo(
    () => new Map<string, Video>(videos.map((v) => [v.video_id, v])),
    [videos]
  );

  const handleSearch = async (q: string) => {
    const trimmed = q.trim();
    if (!trimmed) return;
    setSearching(true);
    setSearchError(null);
    try {
      const response = await searchVideos(trimmed);
      // Single setState call — query, results, eval, and pipeline land in the same render.
      setSearchState({ query: trimmed, results: response.results, eval: response.eval ?? null, pipeline: response.pipeline });
    } catch (err) {
      setSearchError(err instanceof Error ? err.message : "Search failed");
      setSearchState(null);
    } finally {
      setSearching(false);
    }
  };

  const clearSearch = () => {
    setQuery("");
    setSearchState(null);
    setSearchError(null);
  };

  const isSearchMode = searching || searchState !== null;

  return (
    <div className="p-8 max-w-7xl mx-auto space-y-12">

      {/* ── HEADER + SEARCH BAR ─────────────────────────────────────────── */}
      <div className="flex flex-col items-center justify-center space-y-6 mt-12 mb-8">
        <SparklesText
          text="PixelPull"
          className="text-5xl tracking-tight"
          colors={{ first: "#C20017", second: "#ff4d4d" }}
          sparklesCount={10}
        />

        <div className="relative w-full max-w-2xl">
          <button
            onClick={() => handleSearch(query)}
            className="absolute left-4 top-1/2 -translate-y-1/2 cursor-pointer"
            aria-label="Search"
          >
            <Search className="h-5 w-5 text-muted-foreground hover:text-foreground transition-colors" />
          </button>

          <Input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={(e) => { if (e.key === "Enter") handleSearch(query); }}
            placeholder="Search your video library..."
            className="pl-12 pr-12 h-14 text-lg bg-secondary/50 border-transparent shadow-sm focus-visible:ring-2 focus-visible:ring-[#C20017]/50 focus-visible:border-[#C20017] focus-visible:shadow-[0_0_24px_rgba(194,0,23,0.18)]"
          />

          {query && (
            <button
              onClick={clearSearch}
              className="absolute right-4 top-1/2 -translate-y-1/2 cursor-pointer"
              aria-label="Clear search"
            >
              <X className="h-5 w-5 text-muted-foreground hover:text-foreground transition-colors" />
            </button>
          )}
        </div>
      </div>

      {/* ── SEARCHING SPINNER ───────────────────────────────────────────── */}
      {searching && (
        <div className="flex items-center gap-3 text-muted-foreground">
          <Loader2 className="h-5 w-5 animate-spin" />
          <span className="text-sm">Searching…</span>
        </div>
      )}

      {/* ── SEARCH ERROR ────────────────────────────────────────────────── */}
      {searchError && (
        <p className="text-destructive text-sm">Search failed: {searchError}</p>
      )}

      {/* ── SEARCH RESULTS ──────────────────────────────────────────────── */}
      {!searching && searchState !== null && (
        <div className="space-y-4">

          <div className="flex items-baseline gap-4 flex-wrap">
            <h2 className="text-xl font-semibold tracking-tight">
              Results for{" "}
              <span className="text-primary">&ldquo;{searchState.query}&rdquo;</span>
            </h2>
            <span className="text-sm text-muted-foreground">
              {searchState.results.length}{" "}
              {searchState.results.length === 1 ? "frame" : "frames"} found
            </span>
          </div>

          {/* ── EVAL PANEL ──────────────────────────────────────────────── */}
          {searchState.eval && (
            <div className="rounded-lg border bg-card p-4 space-y-3">
              <div className="flex items-center justify-between flex-wrap gap-2">
                <div className="flex items-center gap-1.5 text-sm font-medium">
                  <Info className="h-4 w-4 text-muted-foreground" />
                  Search Quality Report
                </div>
                <div className="flex items-center gap-3 flex-wrap">
                  <span className="text-xs text-muted-foreground font-mono">
                    ⚡ {searchState.eval.latency_ms}ms
                  </span>
                  <span className={`text-xs px-2 py-0.5 rounded-full ${BADGE_CONFIG[searchState.eval.loss_bucket].cls}`}>
                    {BADGE_CONFIG[searchState.eval.loss_bucket].text}
                  </span>
                </div>
              </div>
              <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
                <MetricBar
                  label="Result Relevancy"
                  value={searchState.eval.relevancy_score}
                  pct={searchState.eval.relevancy_score * 100}
                />
                <MetricBar
                  label="Score Confidence"
                  value={searchState.eval.avg_similarity}
                  pct={searchState.eval.avg_similarity * 100}
                />
                <MetricBar
                  label="Score Spread"
                  value={Math.min(searchState.eval.score_spread * 3, 1)}
                  pct={searchState.eval.score_spread * 3 * 100}
                />
                <MetricBar
                  label="Timestamp Diversity"
                  value={searchState.eval.timestamp_diversity}
                  pct={searchState.eval.timestamp_diversity * 100}
                />
              </div>
              {searchState.pipeline && (
                <p className="text-xs text-muted-foreground/60 font-mono border-t border-border/50 pt-2">
                  Pipeline: {searchState.pipeline.replace(/ → top\d+$/, "")}
                </p>
              )}
            </div>
          )}

          {/* empty state */}
          {searchState.results.length === 0 && (
            <div className="flex flex-col items-center justify-center py-24 text-center">
              <Search className="h-12 w-12 text-muted-foreground/30 mb-4" />
              <p className="text-muted-foreground">
                No frames found for{" "}
                <span className="font-medium text-foreground">
                  &ldquo;{searchState.query}&rdquo;
                </span>
                .
              </p>
              <p className="text-sm text-muted-foreground mt-1">
                Try a different search term.
              </p>
            </div>
          )}

          {/* results grid */}
          {searchState.results.length > 0 && (
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4">
              {searchState.results.map((result) => {
                const video       = videoMap.get(result.video_id);
                const thumbnailUrl = `${API_BASE_URL}${result.thumbnail_url}`;
                const matchPercent = Math.round(result.similarity_score * 100);

                return (
                  <button
                    key={result.frame_id}
                    onClick={() => setSelectedResult(result)}
                    className="group text-left rounded-lg border border-muted bg-card overflow-hidden hover:border-[#C20017]/60 hover:shadow-[0_0_20px_rgba(194,0,23,0.22)] transition-all duration-200 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                  >
                    <div className="aspect-video relative bg-muted overflow-hidden">
                      <img
                        src={thumbnailUrl}
                        alt={`Frame at ${formatTimestamp(result.timestamp)}`}
                        className="w-full h-full object-cover transition-transform duration-200 group-hover:scale-105"
                      />
                      <div className="absolute bottom-2 right-2 bg-black/70 text-white text-xs px-1.5 py-0.5 rounded font-mono">
                        {formatTimestamp(result.timestamp)}
                      </div>
                    </div>

                    <div className="p-3 space-y-0.5">
                      <p className="text-sm font-medium line-clamp-1 leading-snug">
                        {video
                          ? video.filename.replace(/\.mp4$/i, "")
                          : result.video_id}
                      </p>
                      <p className="text-xs text-muted-foreground">
                        {matchPercent}% match
                      </p>
                    </div>
                  </button>
                );
              })}
            </div>
          )}
        </div>
      )}

      {/* ── RECENT VIDEOS ───────────────────────────────────────────────── */}
      {!isSearchMode && (
        <div className="space-y-6">
          <h2 className="text-xl font-semibold tracking-tight">Recent Videos</h2>

          {loading && (
            <div className="flex items-center gap-3 text-muted-foreground">
              <Loader2 className="h-4 w-4 animate-spin" />
              <span className="text-sm">Loading videos…</span>
            </div>
          )}

          {error && (
            <p className="text-destructive text-sm">Failed to load videos: {error}</p>
          )}

          {!loading && !error && videos.length === 0 && (
            <p className="text-muted-foreground text-sm">
              No videos uploaded yet.{" "}
              <a href="/upload" className="underline hover:text-foreground transition-colors">
                Upload one to get started.
              </a>
            </p>
          )}

          {!loading && !error && videos.length > 0 && (
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
              {videos.map((video) => (
                <VideoCard
                  key={video.video_id}
                  title={video.filename.replace(/\.mp4$/i, "")}
                  duration={formatDuration(video.duration_seconds)}
                  uploadDate={formatUploadDate(video.upload_date)}
                  author="Ready"
                  thumbnailUrl={thumbnailMap.get(video.video_id)}
                />
              ))}
            </div>
          )}
        </div>
      )}

      {/* ── VIDEO PLAYER MODAL ──────────────────────────────────────────── */}
      <VideoPlayerModal
        result={selectedResult}
        videoFilename={
          selectedResult
            ? (videoMap.get(selectedResult.video_id)?.filename.replace(/\.mp4$/i, "") ?? selectedResult.video_id)
            : ""
        }
        onClose={() => setSelectedResult(null)}
      />

    </div>
  );
}
