from sqlalchemy import Column, Integer, String, Float, DateTime, ForeignKey
from sqlalchemy.orm import relationship
from datetime import datetime 

from app.db.database import Base

class Video(Base):
    __tablename__= "videos"

    video_id = Column(String, primary_key=True)
    filename = Column(String, nullable=False)
    duration_seconds = Column(Integer, nullable=False)
    file_size_bytes = Column(Integer, nullable=False)
    upload_date = Column(DateTime, default=datetime.utcnow)
    processing_status = Column(String, default="pending")

    # relationship
    frames = relationship("Frame", back_populates="video", cascade="all, delete-orphan")
    #when a video is deleted, delete all its frames cascade=all, delete-orphan

class Frame(Base):
    __tablename__ = "frames"

    frame_id = Column(String, primary_key=True)
    video_id = Column(String, ForeignKey("videos.video_id"), nullable=False)
    timestamp_seconds = Column(Float, nullable=False)
    # why no datetime here?
    frame_path = Column(String, nullable=False)

    # relationship
    video = relationship("Video", back_populates="frames")
    embedding = relationship("EmbeddingMetadata", back_populates="frame", uselist=False, cascade="all, delete-orphan")

class EmbeddingMetadata(Base):
    __tablename__ = "embedding_metadata"

    id = Column(Integer, primary_key=True, autoincrement=True)
    frame_id = Column(String, ForeignKey("frames.frame_id"), nullable=False)
    video_id = Column(String, ForeignKey("videos.video_id"), nullable=False)
    faiss_index = Column(Integer, nullable=False)

    # relationship
    frame = relationship("Frame", back_populates="embedding")
    # did not write for video here as, we dont need it; Redundant relationship

class SearchEval(Base):
    __tablename__ = "search_evals"

    id = Column(Integer, primary_key=True, autoincrement=True)
    timestamp = Column(String, nullable=False)
    query = Column(String, nullable=False)
    result_count = Column(Integer, nullable=False)
    avg_similarity = Column(Float, nullable=False)
    max_similarity = Column(Float, nullable=False)
    min_similarity = Column(Float, nullable=False)
    score_spread = Column(Float, nullable=False)
    timestamp_diversity = Column(Float, nullable=False)
    relevancy_score = Column(Float, nullable=False)
    latency_ms = Column(Integer, nullable=False)
    loss_bucket = Column(String, nullable=False)
