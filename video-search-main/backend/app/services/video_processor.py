import subprocess
import uuid
from pathlib import Path
from sqlalchemy.orm import Session

from app.db.models import Video, Frame, EmbeddingMetadata
from app.services.embedding_generator import get_embedding_generator
from app.services.vector_store import get_vector_store


class VideoProcessor:
    """
    Handles video frame extraction using a two-pass FFmpeg strategy:
      Pass 1 — scene detection (semantically rich keyframes)
      Pass 2 — uniform 1fps (ensures every second is covered)
    Results are merged, deduplicated within a 0.5s window, and sorted.
    """

    def __init__(self, db: Session):
        self.db = db
        self.frames_dir = Path("data/frames")
        self.frames_dir.mkdir(parents=True, exist_ok=True)

    # ── public ────────────────────────────────────────────────────────────────

    def extract_frames(self, video_id: str, video_path: str):
        try:
            video = self.db.query(Video).filter(Video.video_id == video_id).first()
            if not video:
                raise Exception(f"Video {video_id} not found in database")

            video.processing_status = "extracting_frames"
            self.db.commit()

            output_dir = self.frames_dir / video_id
            output_dir.mkdir(parents=True, exist_ok=True)
            fps = self._get_video_fps(video_path)

            # ── Pass 1: scene detection ───────────────────────────────────────
            # Uses PTS in filename (-frame_pts 1) so timestamp = frame_number / fps.
            scene_dir = output_dir / "scene"
            scene_dir.mkdir(exist_ok=True)
            scene_frames: list[tuple[float, Path]] = []

            try:
                subprocess.run(
                    [
                        "ffmpeg", "-i", video_path,
                        "-vf", "select='gt(scene,0.3)+gte(t-prev_selected_t,5)',scale=224:224",
                        "-fps_mode", "vfr",
                        "-frame_pts", "1",
                        "-y", str(scene_dir / "frame_%d.jpg"),
                    ],
                    capture_output=True, text=True, check=True,
                )
                for f in scene_dir.glob("frame_*.jpg"):
                    n = int(f.stem.split("_")[1])
                    scene_frames.append((round(n / fps, 3) if fps > 0 else 0.0, f))
            except subprocess.CalledProcessError as e:
                print(f"[{video_id}] Scene detection failed, continuing without it: "
                      f"{e.stderr[-300:]}")

            print(f"[{video_id}] Pass 1 (scene detection): {len(scene_frames)} frames")

            # ── Pass 2: uniform 1fps ──────────────────────────────────────────
            # Sequential filenames; frame N is at second (N-1).
            uniform_dir = output_dir / "uniform"
            uniform_dir.mkdir(exist_ok=True)
            uniform_frames: list[tuple[float, Path]] = []

            try:
                subprocess.run(
                    [
                        "ffmpeg", "-i", video_path,
                        "-vf", "fps=1,scale=224:224",
                        "-y", str(uniform_dir / "frame_%d.jpg"),
                    ],
                    capture_output=True, text=True, check=True,
                )
                for f in uniform_dir.glob("frame_*.jpg"):
                    n = int(f.stem.split("_")[1])
                    uniform_frames.append((float(n - 1), f))
            except subprocess.CalledProcessError as e:
                print(f"[{video_id}] Uniform 1fps extraction failed: {e.stderr[-300:]}")

            print(f"[{video_id}] Pass 2 (uniform 1fps):    {len(uniform_frames)} frames")

            if not scene_frames and not uniform_frames:
                raise Exception("No frames could be extracted from the video")

            # ── Merge + deduplicate ───────────────────────────────────────────
            # Sort all frames by timestamp, then drop any frame within 0.5 s of
            # the previously kept frame (greedy forward pass).
            all_frames = sorted(scene_frames + uniform_frames, key=lambda x: x[0])

            deduped: list[tuple[float, Path]] = []
            for ts, path in all_frames:
                if deduped and (ts - deduped[-1][0]) < 0.5:
                    continue
                deduped.append((ts, path))

            print(f"[{video_id}] After dedup: {len(deduped)} frames "
                  f"(merged from {len(all_frames)})")

            # ── Build Frame objects ───────────────────────────────────────────
            frames = [
                Frame(
                    frame_id=str(uuid.uuid4()),
                    video_id=video_id,
                    timestamp_seconds=ts,
                    frame_path=str(path),
                )
                for ts, path in deduped
            ]

            # ── Batch-generate CLIP embeddings ────────────────────────────────
            print(f"[{video_id}] Generating embeddings for {len(frames)} frames...")
            embedding_generator = get_embedding_generator()
            vector_store = get_vector_store()

            batch_embeddings = embedding_generator.generate_image_embeddings_batch(
                [f.frame_path for f in frames], batch_size=32
            )

            embedding_metadata_list = []
            for frame, embedding in zip(frames, batch_embeddings):
                if len(embedding) != 512:
                    raise Exception(f"Expected 512-dim embedding, got {len(embedding)}")
                faiss_index = vector_store.add_embedding(
                    embedding=embedding,
                    frame_id=frame.frame_id,
                    video_id=video_id,
                    timestamp=frame.timestamp_seconds,
                )
                embedding_metadata_list.append(
                    EmbeddingMetadata(
                        frame_id=frame.frame_id,
                        video_id=video_id,
                        faiss_index=faiss_index,
                    )
                )

            print(f"[{video_id}] Generated {len(embedding_metadata_list)} embeddings")

            vector_store.save_to_disk()
            self.db.bulk_save_objects(frames)
            self.db.bulk_save_objects(embedding_metadata_list)
            self.db.commit()

            video.processing_status = "complete"
            self.db.commit()

            print(f"[{video_id}] Processing complete — {len(frames)} frames indexed")

        except subprocess.CalledProcessError as e:
            error_msg = f"FFmpeg error: {e.stderr[-500:]}"
            print(f"[{video_id}] {error_msg}")
            self._mark_failed(video_id, error_msg)
            raise Exception(error_msg)

        except Exception as e:
            print(f"[{video_id}] Frame extraction failed: {e}")
            self._mark_failed(video_id, str(e))
            raise

    # ── private ───────────────────────────────────────────────────────────────

    def _get_video_fps(self, video_path: str) -> float:
        try:
            result = subprocess.run(
                [
                    "ffprobe", "-v", "error",
                    "-select_streams", "v:0",
                    "-show_entries", "stream=r_frame_rate",
                    "-of", "default=noprint_wrappers=1:nokey=1",
                    video_path,
                ],
                capture_output=True, text=True, check=True,
            )
            fps_str = result.stdout.strip()
            if "/" in fps_str:
                num, den = fps_str.split("/")
                return float(num) / float(den)
            return float(fps_str)
        except Exception as e:
            print(f"Warning: could not get FPS, defaulting to 30: {e}")
            return 30.0

    def _mark_failed(self, video_id: str, error_message: str):
        try:
            video = self.db.query(Video).filter(Video.video_id == video_id).first()
            if video:
                video.processing_status = "failed"
                self.db.commit()
        except Exception as e:
            print(f"Error marking video as failed: {e}")
