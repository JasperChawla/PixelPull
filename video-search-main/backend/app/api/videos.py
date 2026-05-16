from fastapi import APIRouter, UploadFile, File, HTTPException, Depends, BackgroundTasks
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
import cv2
import uuid
import os
from pathlib import Path
from datetime import datetime
from pydantic import BaseModel
from typing import Optional

from app.db.database import SessionLocal
from app.db.models import Video, Frame
from app.services.video_processor import VideoProcessor
from app.services.embedding_generator import get_embedding_generator
from app.services.vector_store import get_vector_store

router = APIRouter(prefix="/api/videos", tags=["videos"])

# Request/Response models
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

class SearchResponse(BaseModel):
    query: str
    results: list[SearchResult]
    total_results: int

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

# constants 
MAX_FILE_SIZE = 5 * 1024 * 1024 * 1024 # 5Gb in Bytes
MIN_DURATION = 0 # 0mins
MAX_DURATION = 90 * 60 # 90mins
UPLOAD_DIR = Path("data/videos")

# Create upload directory if it dosnt exist
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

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

@router.post("/search", response_model=SearchResponse)
async def search_videos(
    search_request: SearchRequest,
    db: Session = Depends(get_db)
):
    """
    Search for video frames using natural language queries.
    
    Args:
        search_request: Search parameters including query text
        db: Database session
        
    Returns:
        Search results with frame thumbnails and timestamps
    """
    
    # Validate query
    query = search_request.query.strip()
    if not query:
        raise HTTPException(status_code=400, detail="Query cannot be empty")
    
    if len(query) > 200:
        raise HTTPException(status_code=400, detail="Query too long (max 200 characters)")
    
    try:
        # Generate text embedding using CLIP
        embedding_generator = get_embedding_generator()
        query_embedding = embedding_generator.generate_text_embedding(query)
        
        # Search FAISS index
        vector_store = get_vector_store()
        search_results = vector_store.search(
            query_embedding=query_embedding,
            k=search_request.max_results,
            video_id=search_request.video_id,
            min_similarity=0.15,  # Lower threshold for better results
            db=db
        )
        
        # Format results
        formatted_results = []
        for result in search_results:
            formatted_results.append(SearchResult(
                frame_id=result['frame_id'],
                video_id=result['video_id'],
                timestamp=result['timestamp'],
                similarity_score=result['similarity_score'],
                thumbnail_url=f"/api/videos/frames/{result['frame_id']}/thumbnail"
            ))
        
        return SearchResponse(
            query=query,
            results=formatted_results,
            total_results=len(formatted_results)
        )
        
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Search failed: {str(e)}"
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