"use client";

import { useEffect, useState } from "react";
import { Loader2, Moon, Sun, Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { deleteVideo, fetchVideos, type Video } from "@/lib/api";

export default function SettingsPage() {
  const [isDark, setIsDark] = useState(true);
  const [videos, setVideos] = useState<Video[]>([]);
  const [loadingVideos, setLoadingVideos] = useState(true);
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [deleteError, setDeleteError] = useState<string | null>(null);

  useEffect(() => {
    setIsDark(document.documentElement.classList.contains("dark"));
  }, []);

  useEffect(() => {
    fetchVideos()
      .then((all) => setVideos(all.filter((v) => v.processing_status === "complete")))
      .catch(() => {})
      .finally(() => setLoadingVideos(false));
  }, []);

  const toggleTheme = () => {
    const next = !isDark;
    document.documentElement.classList.toggle("dark", next);
    localStorage.setItem("pixelpull-theme", next ? "dark" : "light");
    setIsDark(next);
  };

  const handleDelete = async (video: Video) => {
    if (
      !window.confirm(
        `Are you sure you want to delete "${video.filename.replace(/\.mp4$/i, "")}"? This cannot be undone.`
      )
    )
      return;

    setDeletingId(video.video_id);
    setDeleteError(null);
    try {
      await deleteVideo(video.video_id);
      setVideos((prev) => prev.filter((v) => v.video_id !== video.video_id));
    } catch (err) {
      setDeleteError(err instanceof Error ? err.message : "Delete failed");
    } finally {
      setDeletingId(null);
    }
  };

  return (
    <div className="p-8 max-w-3xl mx-auto space-y-8">
      <div>
        <h1 className="text-3xl font-bold tracking-tight">Settings</h1>
        <p className="text-muted-foreground mt-2">Manage your PixelPull preferences.</p>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Appearance</CardTitle>
          <CardDescription>Choose your preferred color scheme.</CardDescription>
        </CardHeader>
        <CardContent className="flex items-center justify-between">
          <div className="flex items-center gap-3">
            {isDark ? <Moon className="w-5 h-5" /> : <Sun className="w-5 h-5" />}
            <span className="text-sm font-medium">{isDark ? "Dark mode" : "Light mode"}</span>
          </div>
          <Button variant="outline" onClick={toggleTheme} className="gap-2">
            {isDark ? <Sun className="w-4 h-4" /> : <Moon className="w-4 h-4" />}
            Switch to {isDark ? "Light" : "Dark"}
          </Button>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Video Library</CardTitle>
          <CardDescription>Permanently delete videos and their frame data.</CardDescription>
        </CardHeader>
        <CardContent className="space-y-1">
          {deleteError && (
            <p className="text-destructive text-sm pb-3">{deleteError}</p>
          )}
          {loadingVideos && (
            <p className="text-sm text-muted-foreground py-2">Loading videos…</p>
          )}
          {!loadingVideos && videos.length === 0 && (
            <p className="text-sm text-muted-foreground py-2">No videos in your library.</p>
          )}
          {videos.map((video) => (
            <div
              key={video.video_id}
              className="flex items-center justify-between py-3 border-b border-border last:border-0"
            >
              <div>
                <p className="text-sm font-medium">{video.filename.replace(/\.mp4$/i, "")}</p>
                <p className="text-xs text-muted-foreground">
                  {Math.round(video.duration_seconds / 60)} min
                </p>
              </div>
              <Button
                variant="ghost"
                size="sm"
                className="text-destructive hover:text-destructive hover:bg-destructive/10 gap-1.5"
                onClick={() => handleDelete(video)}
                disabled={deletingId !== null}
              >
                {deletingId === video.video_id ? (
                  <Loader2 className="w-4 h-4 animate-spin" />
                ) : (
                  <Trash2 className="w-4 h-4" />
                )}
                {deletingId === video.video_id ? "Deleting…" : "Delete"}
              </Button>
            </div>
          ))}
        </CardContent>
      </Card>
    </div>
  );
}
