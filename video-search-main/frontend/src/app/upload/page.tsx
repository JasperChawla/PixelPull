"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { CheckCircle2, Loader2, XCircle } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Label } from "@/components/ui/label";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { FileUpload } from "@/components/file-upload";
import { uploadVideo, fetchVideoById } from "@/lib/api";

type Phase = "idle" | "uploading" | "processing" | "complete" | "failed";

export default function UploadPage() {
    const [selectedFile, setSelectedFile] = useState<File | null>(null);
    const [phase, setPhase] = useState<Phase>("idle");
    const [uploadProgress, setUploadProgress] = useState(0);
    const [videoId, setVideoId] = useState<string | null>(null);
    const [error, setError] = useState<string | null>(null);
    const [resetKey, setResetKey] = useState(0);
    const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);

    const stopPolling = () => {
        if (pollRef.current) {
            clearInterval(pollRef.current);
            pollRef.current = null;
        }
    };

    useEffect(() => () => stopPolling(), []);

    const startPolling = (id: string) => {
        pollRef.current = setInterval(async () => {
            try {
                const video = await fetchVideoById(id);
                if (video.processing_status === "complete") {
                    setPhase("complete");
                    stopPolling();
                } else if (video.processing_status === "failed") {
                    setPhase("failed");
                    setError("Video processing failed. The file may be corrupted or in an unsupported format.");
                    stopPolling();
                }
            } catch {
                // transient network error — keep polling
            }
        }, 3000);
    };

    const handleUpload = async () => {
        if (!selectedFile) return;
        setPhase("uploading");
        setUploadProgress(0);
        setError(null);
        try {
            const result = await uploadVideo(selectedFile, setUploadProgress);
            setVideoId(result.video_id);
            setPhase("processing");
            startPolling(result.video_id);
        } catch (err) {
            setPhase("failed");
            setError(err instanceof Error ? err.message : "Upload failed. Please try again.");
        }
    };

    const handleReset = () => {
        stopPolling();
        setSelectedFile(null);
        setPhase("idle");
        setUploadProgress(0);
        setVideoId(null);
        setError(null);
        setResetKey((k) => k + 1);
    };

    const isBusy = phase === "uploading" || phase === "processing";

    return (
        <div className="p-8 max-w-4xl mx-auto">
            <div className="mb-8">
                <h1 className="text-3xl font-bold tracking-tight">Upload Video</h1>
                <p className="text-muted-foreground mt-2">Add new content to your video library.</p>
            </div>

            {/* ── UPLOADING ── */}
            {phase === "uploading" && (
                <Card>
                    <CardContent className="pt-6 space-y-4">
                        <div className="flex items-center gap-3">
                            <Loader2 className="w-5 h-5 animate-spin text-primary shrink-0" />
                            <span className="font-medium truncate">Uploading {selectedFile?.name}…</span>
                        </div>
                        <div className="w-full bg-muted rounded-full h-2 overflow-hidden">
                            <div
                                className="bg-primary h-2 rounded-full transition-all duration-200"
                                style={{ width: `${uploadProgress}%` }}
                            />
                        </div>
                        <p className="text-sm text-muted-foreground">
                            {uploadProgress}% — do not close this tab
                        </p>
                    </CardContent>
                </Card>
            )}

            {/* ── PROCESSING ── */}
            {phase === "processing" && (
                <Card>
                    <CardContent className="pt-6 space-y-4">
                        <div className="flex items-center gap-3">
                            <Loader2 className="w-5 h-5 animate-spin text-primary shrink-0" />
                            <span className="font-medium">Processing video…</span>
                        </div>
                        <p className="text-sm text-muted-foreground">
                            Extracting frames and generating semantic embeddings with CLIP.
                            This may take a few minutes depending on video length.
                        </p>
                        <p className="text-xs text-muted-foreground/60">
                            Video ID: {videoId}
                        </p>
                    </CardContent>
                </Card>
            )}

            {/* ── COMPLETE ── */}
            {phase === "complete" && (
                <Card>
                    <CardContent className="pt-6 space-y-4">
                        <div className="flex items-center gap-3 text-green-500">
                            <CheckCircle2 className="w-6 h-6 shrink-0" />
                            <span className="font-semibold text-lg">Video is ready!</span>
                        </div>
                        <p className="text-sm text-muted-foreground">
                            Your video has been processed and is now searchable in your library.
                        </p>
                        <div className="flex gap-3 pt-2">
                            <Link href="/">
                                <Button>View in Library</Button>
                            </Link>
                            <Button variant="outline" onClick={handleReset}>
                                Upload Another
                            </Button>
                        </div>
                    </CardContent>
                </Card>
            )}

            {/* ── FAILED ── */}
            {phase === "failed" && (
                <Card>
                    <CardContent className="pt-6 space-y-4">
                        <div className="flex items-center gap-3 text-destructive">
                            <XCircle className="w-6 h-6 shrink-0" />
                            <span className="font-semibold text-lg">Something went wrong</span>
                        </div>
                        {error && (
                            <p className="text-sm text-destructive">{error}</p>
                        )}
                        <Button variant="outline" onClick={handleReset}>
                            Try Again
                        </Button>
                    </CardContent>
                </Card>
            )}

            {/* ── IDLE FORM ── */}
            {phase === "idle" && (
                <div className="grid gap-8">
                    <div className="space-y-4">
                        <h3 className="text-lg font-semibold">Video File</h3>
                        <FileUpload key={resetKey} onFileSelect={setSelectedFile} />
                    </div>

                    <Card>
                        <CardHeader>
                            <CardTitle>Video Details</CardTitle>
                            <CardDescription>Enter the metadata for your video.</CardDescription>
                        </CardHeader>
                        <CardContent className="space-y-6">
                            <div className="space-y-2">
                                <Label htmlFor="title">Name</Label>
                                <Input id="title" placeholder="Enter video name" />
                            </div>

                            <div className="space-y-2">
                                <Label htmlFor="description">Description</Label>
                                <Textarea
                                    id="description"
                                    placeholder="What is this video about?"
                                    className="min-h-[120px]"
                                />
                            </div>

                            <div className="pt-4 flex justify-end gap-4">
                                <Link href="/">
                                    <Button variant="outline">Cancel</Button>
                                </Link>
                                <Button
                                    onClick={handleUpload}
                                    disabled={!selectedFile || isBusy}
                                >
                                    Upload Video
                                </Button>
                            </div>
                        </CardContent>
                    </Card>
                </div>
            )}
        </div>
    );
}
