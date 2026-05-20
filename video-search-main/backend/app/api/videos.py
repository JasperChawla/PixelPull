from fastapi import APIRouter, UploadFile, File, HTTPException, Depends, BackgroundTasks
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
import cv2
import uuid
import os
import shutil
import time
from pathlib import Path
from datetime import datetime
from pydantic import BaseModel
from typing import Optional

from app.db.database import SessionLocal
from app.db.models import Video, Frame, SearchEval
from app.services.video_processor import VideoProcessor
from app.services.embedding_generator import get_embedding_generator
from app.services.vector_store import get_vector_store

router = APIRouter(prefix="/api/videos", tags=["videos"])

# ── Request/Response models ───────────────────────────────────────────────────

class SearchRequest(BaseModel):
    query: str
    video_id: Optional[str] = None
    max_results: Optional[int] = 10

class SearchResult(BaseModel):
    frame_id: str
    video_id: str
    timestamp: float
    similarity_score: float
    thumbnail_url: str

class SearchEvalData(BaseModel):
    avg_similarity: float
    max_similarity: float
    min_similarity: float
    score_spread: float
    timestamp_diversity: float
    relevancy_score: float
    latency_ms: int
    loss_bucket: str
    result_count: int

class SearchResponse(BaseModel):
    query: str
    results: list[SearchResult]
    total_results: int
    eval: SearchEvalData
    pipeline: str

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

# ── Eval helpers ──────────────────────────────────────────────────────────────

def assign_loss_bucket(result_count: int, avg_similarity: float, timestamp_diversity: float, latency_ms: int) -> str:
    if result_count == 0:
        return "no_results"
    if avg_similarity < 0.20:
        return "low_confidence"
    if timestamp_diversity < 0.15:
        return "clustering"
    if latency_ms > 3000:
        return "latency"
    return "ok"


def compute_search_eval(results: list, latency_ms: int) -> SearchEvalData:
    """
    Scores reflect the final RRF-fused reranked results when the full pipeline
    runs, or original CLIP scores when the reranker falls back.
    """
    result_count = len(results)

    if result_count == 0:
        return SearchEvalData(
            avg_similarity=0.0,
            max_similarity=0.0,
            min_similarity=0.0,
            score_spread=0.0,
            timestamp_diversity=0.0,
            relevancy_score=0.0,
            latency_ms=latency_ms,
            loss_bucket="no_results",
            result_count=0,
        )

    scores = [r.similarity_score for r in results]
    avg_similarity = sum(scores) / len(scores)
    max_similarity = max(scores)
    min_similarity = min(scores)
    score_spread = max_similarity - min_similarity

    timestamps = [r.timestamp for r in results]
    ts_range = max(timestamps) - min(timestamps)
    timestamp_diversity = min(ts_range / 100.0, 1.0)
    if ts_range < 3:
        timestamp_diversity = min(timestamp_diversity, 0.1)

    relevancy_score = min(
        (avg_similarity * 0.5) + (score_spread * 0.3) + (timestamp_diversity * 0.2),
        1.0
    )

    loss_bucket = assign_loss_bucket(result_count, avg_similarity, timestamp_diversity, latency_ms)

    return SearchEvalData(
        avg_similarity=avg_similarity,
        max_similarity=max_similarity,
        min_similarity=min_similarity,
        score_spread=score_spread,
        timestamp_diversity=timestamp_diversity,
        relevancy_score=relevancy_score,
        latency_ms=latency_ms,
        loss_bucket=loss_bucket,
        result_count=result_count,
    )


def store_search_eval_background(query: str, eval_data: SearchEvalData):
    db = SessionLocal()
    try:
        record = SearchEval(
            timestamp=datetime.utcnow().isoformat(),
            query=query,
            result_count=eval_data.result_count,
            avg_similarity=eval_data.avg_similarity,
            max_similarity=eval_data.max_similarity,
            min_similarity=eval_data.min_similarity,
            score_spread=eval_data.score_spread,
            timestamp_diversity=eval_data.timestamp_diversity,
            relevancy_score=eval_data.relevancy_score,
            latency_ms=eval_data.latency_ms,
            loss_bucket=eval_data.loss_bucket,
        )
        db.add(record)
        db.commit()
    except Exception as e:
        print(f"Failed to store search eval: {e}")
    finally:
        db.close()

# ── Retrieval helpers ─────────────────────────────────────────────────────────

def reciprocal_rank_fusion(rankings: list, k: int = 60) -> list:
    """
    Combine multiple ranked lists using Reciprocal Rank Fusion.

    Each item receives 1/(k + rank + 1) from each list it appears in.
    Items appearing in multiple lists naturally accumulate higher scores.

    Args:
        rankings: list of ranked lists, each containing (item_id, score) tuples
                  in rank order (index 0 = best)
        k: RRF constant (default 60 from the original Cormack et al. paper)

    Returns:
        Merged list of (item_id, rrf_score) sorted by rrf_score descending
    """
    scores = {}
    for ranking in rankings:
        for rank, (item_id, _) in enumerate(ranking):
            if item_id not in scores:
                scores[item_id] = 0.0
            scores[item_id] += 1.0 / (k + rank + 1)
    return sorted(scores.items(), key=lambda x: x[1], reverse=True)

# ── Constants ─────────────────────────────────────────────────────────────────

MAX_FILE_SIZE = 5 * 1024 * 1024 * 1024 # 5Gb in Bytes
MIN_DURATION = 0 # 0mins
MAX_DURATION = 90 * 60 # 90mins
UPLOAD_DIR = Path("data/videos")

# Create upload directory if it dosnt exist
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

# ── Endpoints ─────────────────────────────────────────────────────────────────

@router.post("/upload")
async def upload_video(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    db: Session = Depends(get_db)
    # automatically manage the db life cycle using fastAPI
):

    # validate file format
    if not file.filename.lower().endswith('.mp4'):
        raise HTTPException(
            status_code = 400,
            detail="Invalid file format. Only MP4 files are accepted."
        )

    """
    we cant verify the file size before as:
    the file arrives as a stream, there is no given file size before
    the server starts receiving bytes only after the request begins
    so we need to accept it before checking for its size
    """

    # generate video id
    video_id = str(uuid.uuid4())
    temp_path = UPLOAD_DIR / f"{video_id}.mp4"
    # this is not division this is for appending the unique path
    # temp path becasue we might have to delete the video, it hasnt been stored and passed all the checks yet

    file_size = 0
    try:
        with open(temp_path, "wb") as buffer:
            while chunk := await file.read(1024*1024):
                file_size += len(chunk)

                if file_size > MAX_FILE_SIZE:
                    buffer.close()
                    os.remove(temp_path)
                    raise HTTPException(
                        status_code=413,
                        detail=f"File too large. Maximum size is 5GB"
                    )

                buffer.write(chunk)
        # File is now fully written and closed

    except Exception as e:
        if temp_path.exists():
            os.remove(temp_path)
        raise HTTPException(status_code=500, detail=f"Error saving file: {str(e)}")

    try:
        cap = cv2.VideoCapture(str(temp_path))

        if not cap.isOpened():
            os.remove(temp_path)
            raise HTTPException(
                status_code = 400,
                detail="Invalid video file. Could not read video"
            )

        fps = cap.get(cv2.CAP_PROP_FPS)
        frame_count = cap.get(cv2.CAP_PROP_FRAME_COUNT)
        duration_seconds = int(frame_count / fps) if fps > 0 else 0

        cap.release()

    except Exception as e:
        if temp_path.exists():
            os.remove(temp_path)
        raise HTTPException(
            status_code = 400,
            detail=f"Error reading video metadata: {str(e)}"
        )


    if duration_seconds < MIN_DURATION or duration_seconds > MAX_DURATION:
        os.remove(temp_path)
        raise HTTPException(
            status_code=400,
            detail=f"Invalid video duration. Must be between 0 and 90 minutes. Got {duration_seconds // 60} minutes."
        )

    try:
        video = Video(
            video_id=video_id,
            filename = file.filename,
            duration_seconds = duration_seconds,
            file_size_bytes=file_size,
            upload_date=datetime.utcnow(),
            processing_status="pending"
        )

        db.add(video)
        db.commit()
        db.refresh(video)

    except Exception as e:
        os.remove(temp_path)
        raise HTTPException(
            status_code=500,
            detail=f"Error saving to database: {str(e)}"
        )

    # trigger background processing
    background_tasks.add_task(
        process_video_background,
        video_id=video_id,
        video_path=str(temp_path)
    )

    return {
        "video_id": video_id,
        "filename": file.filename,
        "duration_seconds": duration_seconds,
        "file_size_bytes": file_size,
        "status": "pending",
        "message": "Video uploaded successfully. Processing will begin shortly."
    }


def process_video_background(video_id: str, video_path: str):
    """
    Background task to process video (extract frames).
    Runs after the upload response is sent to the user.
    """
    db = SessionLocal()
    try:
        processor = VideoProcessor(db)
        processor.extract_frames(video_id, video_path)
    except Exception as e:
        print(f"Background processing error: {e}")
    finally:
        db.close()

@router.get("")
async def list_videos(db: Session = Depends(get_db)):

    """
    Get all uploaded videos.
    Returns videos sorted by upload date (most recent first).
    """

    videos = db.query(Video).order_by(Video.upload_date.desc()).all()

    return {
        "videos": [
            {
                "video_id": v.video_id,
                "filename": v.filename,
                "duration_seconds": v.duration_seconds,
                "file_size_bytes": v.file_size_bytes,
                "upload_date": v.upload_date.isoformat(),
                "processing_status": v.processing_status
            }
            for v in videos
        ]
    }

@router.get("/eval/history")
async def get_eval_history(db: Session = Depends(get_db)):
    evals = (
        db.query(SearchEval)
        .order_by(SearchEval.id.desc())
        .limit(20)
        .all()
    )
    return {
        "evals": [
            {
                "id": e.id,
                "timestamp": e.timestamp,
                "query": e.query,
                "result_count": e.result_count,
                "avg_similarity": e.avg_similarity,
                "relevancy_score": e.relevancy_score,
                "latency_ms": e.latency_ms,
                "loss_bucket": e.loss_bucket,
            }
            for e in evals
        ]
    }

@router.delete("/{video_id}")
async def delete_video(
    video_id: str,
    db: Session = Depends(get_db)
):
    video = db.query(Video).filter(Video.video_id == video_id).first()
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")

    try:
        vector_store = get_vector_store()

        # Rebuild FAISS index without this video's embeddings, delete EmbeddingMetadata rows
        vector_store.remove_video_embeddings(video_id, db)

        # Bulk-delete Frame and Video rows (EmbeddingMetadata already gone)
        db.query(Frame).filter(Frame.video_id == video_id).delete(synchronize_session=False)
        db.query(Video).filter(Video.video_id == video_id).delete(synchronize_session=False)
        db.commit()

        # Persist the updated FAISS index
        vector_store.save_to_disk()

        # Remove frame images from disk
        frames_dir = Path("data/frames") / video_id
        if frames_dir.exists():
            shutil.rmtree(str(frames_dir))

        # Remove video file from disk
        video_path = Path("data/videos") / f"{video_id}.mp4"
        if video_path.exists():
            os.remove(str(video_path))

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to delete video: {str(e)}")

    return {"message": "Video deleted successfully"}


@router.post("/search", response_model=SearchResponse)
async def search_videos(
    search_request: SearchRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db)
):
    """
    Search pipeline: CLIP text embedding → FAISS(k=20) → Reranker → RRF Fusion → top N.
    Falls back to plain CLIP ranking if reranking fails for any reason.
    Eval metrics reflect the final fused results.
    """

    # Validate query
    query = search_request.query.strip()
    if not query:
        raise HTTPException(status_code=400, detail="Query cannot be empty")

    if len(query) > 200:
        raise HTTPException(status_code=400, detail="Query too long (max 200 characters)")

    t_start = time.time()
    try:
        embedding_generator = get_embedding_generator()
        query_embedding = embedding_generator.generate_text_embedding(query)

        vector_store = get_vector_store()
        # Step 1 — Retrieve top 20 candidates from FAISS (wider pool for reranker)
        search_results = vector_store.search(
            query_embedding=query_embedding,
            k=20,
            video_id=search_request.video_id,
            min_similarity=0.15,
            db=db
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Search failed: {str(e)}")

    max_n = search_request.max_results
    pipeline = f"CLIP → FAISS(k=20) → top{max_n}"
    formatted_results = []

    if search_results:
        # Step 2 — Build signal 1: original CLIP similarity ranking
        clip_ranking = [(r['frame_id'], r['similarity_score']) for r in search_results]

        # Initialise fallback values before the try block so they're always in scope
        fused = clip_ranking
        reranked_score_map: dict = {}

        try:
            # Fetch frame paths from SQLite for the 20 candidates
            frame_ids = [r['frame_id'] for r in search_results]
            frames_db = db.query(Frame).filter(Frame.frame_id.in_(frame_ids)).all()
            frame_path_map = {f.frame_id: f.frame_path for f in frames_db}

            frame_paths = [frame_path_map.get(r['frame_id'], '') for r in search_results]
            original_scores = [r['similarity_score'] for r in search_results]

            # Step 3 — Rerank: re-encode each frame from disk, compute exact cosine similarity
            reranked_pairs = embedding_generator.rerank(
                query=query,
                frame_paths=frame_paths,
                original_scores=original_scores,
                top_k=len(search_results),
            )

            # Build signal 2: reranked ordering
            reranked_ranking = [
                (search_results[orig_idx]['frame_id'], reranked_score)
                for orig_idx, reranked_score in reranked_pairs
            ]
            reranked_score_map = {
                search_results[orig_idx]['frame_id']: reranked_score
                for orig_idx, reranked_score in reranked_pairs
            }

            # Step 4 — RRF: fuse both signals into a single ranking
            fused = reciprocal_rank_fusion([clip_ranking, reranked_ranking])
            pipeline = f"CLIP → FAISS(k=20) → Reranker → RRF Fusion → top{max_n}"

            print(
                f"🔄 Reranked {len(search_results)} candidates → "
                f"RRF fused {len(fused)} → returning top {max_n}"
            )

        except Exception as rerank_err:
            # Reranker failure must never break search — degrade gracefully
            print(f"⚠️  Reranker failed, falling back to CLIP ranking: {rerank_err}")
            # fused and reranked_score_map already set to safe fallback values above

        # Step 5 — Build final response from fused top-N, using reranked score where available
        frame_lookup = {r['frame_id']: r for r in search_results}
        for frame_id, _ in fused[:max_n]:
            r = frame_lookup.get(frame_id)
            if r is None:
                continue
            display_score = reranked_score_map.get(frame_id, r['similarity_score'])
            formatted_results.append(SearchResult(
                frame_id=r['frame_id'],
                video_id=r['video_id'],
                timestamp=r['timestamp'],
                similarity_score=display_score,
                thumbnail_url=f"/api/videos/frames/{r['frame_id']}/thumbnail",
            ))

    latency_ms = int((time.time() - t_start) * 1000)
    eval_data = compute_search_eval(formatted_results, latency_ms)

    # Persist eval to DB in the background — user doesn't wait for this
    background_tasks.add_task(store_search_eval_background, query, eval_data)

    return SearchResponse(
        query=query,
        results=formatted_results,
        total_results=len(formatted_results),
        eval=eval_data,
        pipeline=pipeline,
    )

@router.get("/frames/{frame_id}/thumbnail")
async def get_frame_thumbnail(
    frame_id: str,
    db: Session = Depends(get_db)
):
    """
    Serve frame thumbnail image.

    Args:
        frame_id: Frame identifier
        db: Database session

    Returns:
        Frame image file
    """

    # Get frame from database
    frame = db.query(Frame).filter(Frame.frame_id == frame_id).first()
    if not frame:
        raise HTTPException(status_code=404, detail="Frame not found")

    # Check if frame file exists
    frame_path = Path(frame.frame_path)
    if not frame_path.exists():
        raise HTTPException(status_code=404, detail="Frame file not found")

    # Return image file
    return FileResponse(
        path=str(frame_path),
        media_type="image/jpeg",
        filename=f"frame_{frame_id}.jpg"
    )

@router.get("/{video_id}/frames")
async def get_video_frames(
    video_id: str,
    db: Session = Depends(get_db)
):
    """
    Return all extracted frames for a video, ordered by timestamp.
    Used by the frontend to fetch a thumbnail for the video grid.
    """
    video = db.query(Video).filter(Video.video_id == video_id).first()
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")

    frames = (
        db.query(Frame)
        .filter(Frame.video_id == video_id)
        .order_by(Frame.timestamp_seconds)
        .all()
    )

    return {
        "frames": [
            {
                "frame_id": f.frame_id,
                "timestamp_seconds": f.timestamp_seconds,
                "thumbnail_url": f"/api/videos/frames/{f.frame_id}/thumbnail",
            }
            for f in frames
        ]
    }


@router.get("/{video_id}/stream")
async def stream_video(
    video_id: str,
    db: Session = Depends(get_db)
):
    """
    Stream video file for playback.

    Args:
        video_id: Video identifier
        db: Database session

    Returns:
        Video file stream
    """

    # Get video from database
    video = db.query(Video).filter(Video.video_id == video_id).first()
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")

    # Construct video file path
    video_path = Path("data/videos") / f"{video_id}.mp4"
    if not video_path.exists():
        raise HTTPException(status_code=404, detail="Video file not found")

    # Return video file
    return FileResponse(
        path=str(video_path),
        media_type="video/mp4",
        filename=f"{video.filename}"
    )
