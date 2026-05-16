import faiss
import numpy as np
from pathlib import Path
from typing import List, Tuple, Optional
# inbuilt from python 3.9 onwards
from sqlalchemy.orm import Session
from sqlalchemy import func
from app.db.models import EmbeddingMetadata, Frame, Video
import pickle
# provides a way to serialize and deserialize Python object structures
import os

class VectorStore:
    """
    Manages FAISS vector index for semantic search of video frame embeddings.
    """

    def __init__(self):
        self.dimension = 512  # CLIP embedding dimension
        self.index = None
        # Removed metadata_map - using database instead!
        self.index_path = Path("data/faiss_index")
        self.index_path.mkdir(parents=True, exist_ok=True)
        
        # Initialize or load index
        self._initialize_index()

    def _initialize_index(self):
        """
        Initialize FAISS index or load from disk if exists.
        No more metadata pickle file - using database instead!
        """
        index_file = self.index_path / "vector_index.faiss"
        
        if index_file.exists():
            # Load existing index
            try:
                self.index = faiss.read_index(str(index_file))
                print(f"✅ Loaded FAISS index with {self.index.ntotal} vectors")
            except Exception as e:
                print(f"⚠️ Error loading index, creating new one: {e}")
                self._create_new_index()
        else:
            # Create new index
            self._create_new_index()

    def _create_new_index(self):
        """
        Create a new FAISS index.
        """
        self.index = faiss.IndexFlatIP(self.dimension)
        print("✅ Created new FAISS IndexFlatIP")

    def add_embedding(self, embedding: np.ndarray, frame_id: str, video_id: str, timestamp: float):
        """
        Add embeddings to the FAISS index and return the FAISS index position.
        """
        if len(embedding) != self.dimension:
            raise ValueError(f"Expected {self.dimension}-dimension embedding, instead got {len(embedding)}")

        embedding_2d = embedding.reshape(1, -1).astype(np.float32)
        faiss_index = self.index.ntotal  # Current size = new index position
        self.index.add(embedding_2d)
        
        return faiss_index

    
    def search(self, query_embedding: np.ndarray, k: int=10, 
               video_id: Optional[str] = None, min_similarity: float = 0.2, 
               db: Session = None) -> List[dict]:
        """
        Search for similar embeddings using database for metadata lookups.
        """

        if self.index.ntotal == 0:
            return []

        if len(query_embedding) != self.dimension:
            raise ValueError(f"expected {self.dimension}-dimension query, got {len(query_embedding)}")

        query_2d = query_embedding.reshape(1, -1).astype(np.float32)

        # Search more than k to allow for filtering
        search_k = min(k * 3, self.index.ntotal)
        similarities, indices = self.index.search(query_2d, search_k)
        
        # Get metadata from database instead of pickle file
        if db is None:
            raise ValueError("Database session required for search")
        
        # Get FAISS indices that passed similarity threshold
        valid_indices = []
        valid_similarities = []
        
        for similarity, faiss_idx in zip(similarities[0], indices[0]):
            if faiss_idx == -1:  # No more results
                break
            if similarity >= min_similarity:
                valid_indices.append(int(faiss_idx))
                valid_similarities.append(float(similarity))
        
        if not valid_indices:
            return []
        
        # Query database for metadata with Frame join to get timestamp
        query = db.query(EmbeddingMetadata, Frame.timestamp_seconds).join(
            Frame, EmbeddingMetadata.frame_id == Frame.frame_id
        ).filter(
            EmbeddingMetadata.faiss_index.in_(valid_indices)
        )
        
        # Filter by video if specified
        if video_id:
            query = query.filter(EmbeddingMetadata.video_id == video_id)
        
        embedding_records = query.all()
        
        # Create results with similarity scores
        results = []
        faiss_to_similarity = dict(zip(valid_indices, valid_similarities))
        
        for record, timestamp in embedding_records:
            similarity_score = faiss_to_similarity.get(record.faiss_index, 0.0)
            results.append({
                'frame_id': record.frame_id,
                'video_id': record.video_id,
                'timestamp': timestamp,
                'similarity_score': similarity_score,
                'faiss_index': record.faiss_index
            })
        
        # Sort by similarity score (descending)
        results.sort(key=lambda x: x['similarity_score'], reverse=True)
        
        return results[:k]

    def get_video_frame_count(self, video_id: str, db: Session) -> int:
        """
        Get number of frames indexed for a specific video using database query.
        
        Args:
            video_id: Video identifier
            db: Database session
            
        Returns:
            Number of frames for this video
        """
        return db.query(EmbeddingMetadata).filter(
            EmbeddingMetadata.video_id == video_id
        ).count()

    def remove_video_embeddings(self, video_id: str, db: Session):
        """
        Remove all embeddings for a specific video.
        Uses database to identify indices, then rebuilds FAISS index efficiently.
        """
        # Get FAISS indices for this video from database
        embedding_records = db.query(EmbeddingMetadata).filter(
            EmbeddingMetadata.video_id == video_id
        ).all()
        
        if not embedding_records:
            print(f"No embeddings found for video {video_id}")
            return
        
        # Get indices to remove
        indices_to_remove = {record.faiss_index for record in embedding_records}
        
        # Get all remaining embedding records from database
        remaining_records = db.query(EmbeddingMetadata).filter(
            ~EmbeddingMetadata.video_id.in_([video_id])
        ).order_by(EmbeddingMetadata.faiss_index).all()
        
        # Rebuild index with remaining embeddings
        embeddings_to_keep = []
        for record in remaining_records:
            if record.faiss_index < self.index.ntotal:
                embedding = self.index.reconstruct(record.faiss_index)
                embeddings_to_keep.append(embedding)
        
        # Create new index
        self._create_new_index()
        if embeddings_to_keep:
            embeddings_array = np.array(embeddings_to_keep).astype(np.float32)
            self.index.add(embeddings_array)
            
            # Update FAISS indices in database to match new positions
            for i, record in enumerate(remaining_records):
                record.faiss_index = i
        
        # Remove from database
        db.query(EmbeddingMetadata).filter(
            EmbeddingMetadata.video_id == video_id
        ).delete()
        db.commit()
        
        print(f"✅ Removed {len(indices_to_remove)} embeddings for video {video_id}")
    
    def save_to_disk(self):
        """
        Persist FAISS index to disk. No more metadata pickle file!
        """
        try:
            index_file = self.index_path / "vector_index.faiss"
            
            # Save FAISS index only
            faiss.write_index(self.index, str(index_file))
            
            print(f"✅ Saved FAISS index with {self.index.ntotal} vectors")
            
        except Exception as e:
            print(f"❌ Error saving FAISS index: {e}")
            raise
    
    def get_stats(self, db: Session) -> dict:
        """
        Get statistics about the vector store using database queries.
        
        Args:
            db: Database session
            
        Returns:
            Dictionary with index statistics
        """
        # Get video counts from database (much faster than looping)
        from sqlalchemy import func
        
        video_counts_query = db.query(
            EmbeddingMetadata.video_id,
            func.count(EmbeddingMetadata.id).label('count')
        ).group_by(EmbeddingMetadata.video_id).all()
        
        video_frame_counts = {
            video_id: count for video_id, count in video_counts_query
        }
        
        return {
            'total_vectors': self.index.ntotal,
            'dimension': self.dimension,
            'videos_indexed': len(video_frame_counts),
            'video_frame_counts': video_frame_counts
        }


# Global instance (singleton pattern)
_vector_store = None

def get_vector_store() -> VectorStore:
    """
    Get global vector store instance (singleton).
    """
    global _vector_store
    if _vector_store is None:
        _vector_store = VectorStore()
    return _vector_store