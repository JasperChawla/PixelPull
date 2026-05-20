export const API_BASE_URL = "http://127.0.0.1:8000";

export interface Video {
  video_id: string;
  filename: string;
  duration_seconds: number;
  file_size_bytes: number;
  upload_date: string;
  processing_status: "pending" | "extracting_frames" | "complete" | "failed";
}

export interface SearchResult {
  frame_id: string;
  video_id: string;
  timestamp: number;
  similarity_score: number;
  thumbnail_url: string;
}

export interface SearchEval {
  avg_similarity: number;
  max_similarity: number;
  min_similarity: number;
  score_spread: number;
  timestamp_diversity: number;
  relevancy_score: number;
  latency_ms: number;
  loss_bucket: "ok" | "low_confidence" | "clustering" | "latency" | "no_results";
  result_count: number;
}

export interface SearchResponse {
  query: string;
  results: SearchResult[];
  total_results: number;
  eval: SearchEval;
  pipeline?: string;
}

export interface UploadResponse {
  video_id: string;
  filename: string;
  duration_seconds: number;
  file_size_bytes: number;
  status: string;
  message: string;
}

export interface EvalHistoryItem {
  id: number;
  timestamp: string;
  query: string;
  result_count: number;
  avg_similarity: number;
  relevancy_score: number;
  latency_ms: number;
  loss_bucket: "ok" | "low_confidence" | "clustering" | "latency" | "no_results";
}

export interface EvalHistoryResponse {
  evals: EvalHistoryItem[];
}

export async function fetchVideos(): Promise<Video[]> {
  const res = await fetch(`${API_BASE_URL}/api/videos`);
  if (!res.ok) throw new Error(`Failed to fetch videos: ${res.status} ${res.statusText}`);
  const data = await res.json();
  return data.videos as Video[];
}

export async function fetchVideoThumbnail(videoId: string): Promise<string | null> {
  const res = await fetch(`${API_BASE_URL}/api/videos/${videoId}/frames`);
  if (!res.ok) return null;
  const data = await res.json() as { frames: Array<{ frame_id: string; thumbnail_url: string }> };
  if (data.frames.length === 0) return null;
  return `${API_BASE_URL}${data.frames[0].thumbnail_url}`;
}

export async function fetchVideoById(videoId: string): Promise<Video> {
  const videos = await fetchVideos();
  const video = videos.find((v) => v.video_id === videoId);
  if (!video) throw new Error(`Video ${videoId} not found`);
  return video;
}

export async function searchVideos(query: string, videoId?: string, maxResults = 10): Promise<SearchResponse> {
  const res = await fetch(`${API_BASE_URL}/api/videos/search`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ query, video_id: videoId ?? null, max_results: maxResults }),
  });
  if (!res.ok) throw new Error(`Search failed: ${res.status} ${res.statusText}`);
  return res.json() as Promise<SearchResponse>;
}

export async function fetchEvalHistory(): Promise<EvalHistoryResponse> {
  const res = await fetch(`${API_BASE_URL}/api/videos/eval/history`);
  if (!res.ok) throw new Error(`Failed to fetch eval history: ${res.status} ${res.statusText}`);
  return res.json() as Promise<EvalHistoryResponse>;
}

export async function deleteVideo(videoId: string): Promise<void> {
  const res = await fetch(`${API_BASE_URL}/api/videos/${videoId}`, {
    method: "DELETE",
  });
  if (!res.ok) {
    let message = `Delete failed: ${res.status} ${res.statusText}`;
    try {
      const body = await res.json() as { detail?: string };
      if (body.detail) message = body.detail;
    } catch { /* keep default */ }
    throw new Error(message);
  }
}

export function uploadVideo(
  file: File,
  onProgress: (percent: number) => void
): Promise<UploadResponse> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    const formData = new FormData();
    formData.append("file", file);

    xhr.upload.addEventListener("progress", (event) => {
      if (event.lengthComputable) {
        onProgress(Math.round((event.loaded / event.total) * 100));
      }
    });

    xhr.addEventListener("load", () => {
      if (xhr.status >= 200 && xhr.status < 300) {
        try {
          resolve(JSON.parse(xhr.responseText) as UploadResponse);
        } catch {
          reject(new Error("Invalid response from server"));
        }
        return;
      }
      let message = `Upload failed (HTTP ${xhr.status})`;
      try {
        const body = JSON.parse(xhr.responseText) as { detail?: string };
        if (body.detail) message = body.detail;
      } catch { /* keep default message */ }
      reject(new Error(message));
    });

    xhr.addEventListener("error", () => reject(new Error("Network error — check that the backend is running")));
    xhr.addEventListener("abort", () => reject(new Error("Upload was cancelled")));

    xhr.open("POST", `${API_BASE_URL}/api/videos/upload`);
    xhr.send(formData);
  });
}
