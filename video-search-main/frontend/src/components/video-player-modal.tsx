"use client";

import { useEffect, useRef } from "react";
import { X } from "lucide-react";
import { API_BASE_URL, type SearchResult } from "@/lib/api";

function formatTimestamp(seconds: number): string {
  const h = Math.floor(seconds / 3600);
  const m = Math.floor((seconds % 3600) / 60);
  const s = Math.floor(seconds % 60);
  if (h > 0) return `${h}:${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
  return `${m}:${String(s).padStart(2, "0")}`;
}

interface VideoPlayerModalProps {
  result: SearchResult | null;
  videoFilename: string;
  onClose: () => void;
}

export function VideoPlayerModal({ result, videoFilename, onClose }: VideoPlayerModalProps) {
  const videoRef = useRef<HTMLVideoElement>(null);
  const closeButtonRef = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!result) return;

    closeButtonRef.current?.focus();

    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };

    document.addEventListener("keydown", handleKeyDown);
    return () => document.removeEventListener("keydown", handleKeyDown);
  }, [result, onClose]);

  const handleLoadedMetadata = () => {
    if (videoRef.current && result) {
      videoRef.current.currentTime = result.timestamp;
    }
  };

  if (!result) return null;

  const videoUrl = `${API_BASE_URL}/api/videos/${result.video_id}/stream`;
  const matchPercent = Math.round(result.similarity_score * 100);

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 p-4"
      onClick={onClose}
      role="presentation"
    >
      <div
        className="relative w-full max-w-4xl overflow-hidden rounded-xl bg-background shadow-2xl"
        onClick={(e) => e.stopPropagation()}
        role="dialog"
        aria-modal="true"
        aria-label={`Playing: ${videoFilename}`}
      >
        {/* ── HEADER ── */}
        <div className="flex items-start justify-between gap-4 border-b border-border px-4 py-3">
          <div className="min-w-0">
            <h2 className="line-clamp-1 text-base font-semibold">{videoFilename}</h2>
            <p className="mt-0.5 text-xs text-muted-foreground">
              Jumping to {formatTimestamp(result.timestamp)} · {matchPercent}% match
            </p>
          </div>
          <button
            ref={closeButtonRef}
            onClick={onClose}
            className="shrink-0 rounded-md p-1.5 text-muted-foreground transition-colors hover:bg-muted hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            aria-label="Close video player"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        {/* ── VIDEO ── */}
        <div className="bg-black">
          <video
            key={result.frame_id}
            ref={videoRef}
            src={videoUrl}
            controls
            autoPlay
            onLoadedMetadata={handleLoadedMetadata}
            className="max-h-[70vh] w-full"
          >
            Your browser does not support the video tag.
          </video>
        </div>
      </div>
    </div>
  );
}
