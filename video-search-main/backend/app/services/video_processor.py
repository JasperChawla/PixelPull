import subprocess
# we dont import FFmpeg, we use this to run it in the terminal 
import uuid
from pathlib import Path
from sqlalchemy.orm import Session
from app.db.models import Video, Frame, EmbeddingMetadata
from app.services.embedding_generator import get_embedding_generator
from app.services.vector_store import get_vector_store
import re
# pattern based text extraction

from app.services.embedding_generator import get_embedding_generator
from app.db.models import Video, Frame, EmbeddingMetadata

from app.services.vector_store import get_vector_store


class VideoProcessor:
    """
    Handles video frame extraction using FFmpeg scene detection.
    """

    def __init__(self, db: Session):
        self.db = db
        self.frames_dir = Path("data/frames")
        self.frames_dir.mkdir(parents=True, exist_ok=True)

    def extract_frames(self, video_id: str, video_path: str):
        """
        Extract keyframes from video using FFmpeg scene detection
        
        Args:
            video_id: Unique identifier for the video
            video_path: Path to the video file
        """

        # updating status
        try:
            video = self.db.query(Video).filter(Video.video_id == video_id).first()
            if not video:
                raise Exception(f"Video {video_id} not found in database")

            video.processing_status = "extracting_frames"
            self.db.commit()

            output_dir = self.frames_dir / video_id
            output_dir.mkdir(parents=True, exist_ok=True)
            output_pattern = str(output_dir / "frame_%d.jpg")

            # FFmpeg command for scene detection + frame extraction
            # First try scene detection, if that fails, extract every 5 seconds
            output_pattern = str(output_dir / "frame_%d.jpg")
            
            # Try scene detection first
            ffmpeg_command = [
                "ffmpeg",
                "-i", video_path,
                "-vf", "select='gt(scene,0.3)+gte(t-prev_selected_t,5)',scale=224:224",
                "-fps_mode", "vfr",  # Use fps_mode instead of deprecated vsync
                "-frame_pts", "1",
                "-y",  # Overwrite output files
                output_pattern
            ]
            
            try:
                # Run FFmpeg
                result = subprocess.run(
                    ffmpeg_command,
                    capture_output=True,
                    text=True,
                    check=True
                )
            except subprocess.CalledProcessError:
                # Scene detection failed, fallback to extracting every 5 seconds
                print(f"Scene detection failed for {video_id}, using fallback extraction")
                
                ffmpeg_command_fallback = [
                    "ffmpeg",
                    "-i", video_path,
                    "-vf", "fps=1/5,scale=224:224",  # Extract 1 frame every 5 seconds
                    "-y",  # Overwrite output files
                    output_pattern
                ]
                
                result = subprocess.run(
                    ffmpeg_command_fallback,
                    capture_output=True,
                    text=True,
                    check=True
                )

            # store the frames
            frame_files = sorted(output_dir.glob("frame_*.jpg"))
            # we use sorted here to maintain the correct order since the processing can ruin it

            if not frame_files:
                # No frames from scene detection, try fallback
                print(f"No frames extracted with scene detection for {video_id}, using fallback")
                
                ffmpeg_command_fallback = [
                    "ffmpeg",
                    "-i", video_path,
                    "-vf", "fps=1/5,scale=224:224",  # Extract 1 frame every 5 seconds
                    "-y",  # Overwrite output files
                    output_pattern
                ]
                
                result = subprocess.run(
                    ffmpeg_command_fallback,
                    capture_output=True,
                    text=True,
                    check=True
                )
                
                # Check again for frames
                frame_files = sorted(output_dir.glob("frame_*.jpg"))
                
                if not frame_files:
                    raise Exception("No frames were extracted from the video")

            fps = self._get_video_fps(video_path)

            frames = []
            for frame_file in frame_files:
                frame_number = int(frame_file.stem.split('_')[1])
                timestamp_seconds = frame_number / fps if fps > 0 else 0

                frame = Frame(
                    frame_id = str(uuid.uuid4()),
                    video_id = video_id,
                    timestamp_seconds = timestamp_seconds,
                    frame_path = str(frame_file)
                )
                frames.append(frame)

            # Generate embeddings for each frame (BATCH PROCESSING)
            print(f"Generating embeddings for {len(frames)} frames using batch processing...")
            embedding_generator = get_embedding_generator()
            vector_store = get_vector_store()
            
            # Collect all frame paths for batch processing
            frame_paths = [frame.frame_path for frame in frames]
            
            # Generate embeddings in batches (much faster!)
            batch_embeddings = embedding_generator.generate_image_embeddings_batch(
                frame_paths, batch_size=32
            )
            
            # Process embeddings and create metadata
            embedding_metadata_list = []
            for i, (frame, embedding) in enumerate(zip(frames, batch_embeddings)):
                try:
                    # Add to FAISS index
                    faiss_index = vector_store.add_embedding(
                        embedding=embedding,
                        frame_id=frame.frame_id,
                        video_id=video_id,
                        timestamp=frame.timestamp_seconds
                    )
                    
                    # Create embedding metadata record
                    embedding_metadata = EmbeddingMetadata(
                        frame_id=frame.frame_id,
                        video_id=video_id,
                        faiss_index=faiss_index
                    )
                    embedding_metadata_list.append(embedding_metadata)
                    
                    # Verify embedding dimension
                    if len(embedding) != 512:
                        raise Exception(f"Expected 512-dim embedding, got {len(embedding)}")
                        
                except Exception as e:
                    raise Exception(f"Error processing embedding for frame {frame.frame_id}: {str(e)}")

            print(f"✅ Generated {len(embedding_metadata_list)} embeddings using batch processing")

            # Save FAISS index to disk
            vector_store.save_to_disk()

            # Bulk save frames and embedding metadata
            self.db.bulk_save_objects(frames)
            self.db.bulk_save_objects(embedding_metadata_list)
            self.db.commit()
            
            # Update video status to complete (AFTER the loop)
            video.processing_status = "complete"
            self.db.commit()
            
            print(f"Extracted {len(frame_files)} frames from video {video_id}")

        except subprocess.CalledProcessError as e:
            error_msg = f"FFmpeg error: {e.stderr}"
            print(f"Frame extraction failed: {error_msg}")
            self._mark_failed(video_id, error_msg)
            raise Exception(error_msg)

        except Exception as e:
            error_msg = str(e)
            print(f"frame extraction failed: {error_msg}")
            self._mark_failed(video_id, error_msg)
            raise

    
    def _get_video_fps(self, video_path: str) -> float:
        """
        to get video fps using FFprobe
        """
        try:
            command = [
                "ffprobe",
                "-v", "error",
                "-select_streams", "v:0",
                "-show_entries", "stream=r_frame_rate",
                "-of", "default=noprint_wrappers=1:nokey=1",
                video_path
            ]

            result = subprocess.run(
                command,
                capture_output=True,
                text=True,
                check=True
            )

            fps_str = result.stdout.strip()
            if '/' in fps_str:
                num, den = fps_str.split('/')
                fps = float(num) / float(den)
            else:
                fps = float(fps_str)
            
            return fps
            
        except Exception as e:
            print(f"Warning: Could not get FPS, using default 30: {e}")
            return 30.0  # Default fallback

    def _mark_failed(self, video_id: str, error_message: str):
        """
        mark video processing as failed in database
        """
        try:
            video = self.db.query(Video).filter(Video.video_id == video_id).first()
            if video:
                video.processing_status = "failed"
                self.db.commit()
        except Exception as e:
            print(f"Error marking video as failed: {e}")


