#!/usr/bin/env python3
"""
Debug script to check why search returns no results
"""
import os
os.environ['KMP_DUPLICATE_LIB_OK'] = 'TRUE'

from app.services.embedding_generator import get_embedding_generator
from app.services.vector_store import get_vector_store
from app.db.database import SessionLocal
from app.db.models import Video, Frame, EmbeddingMetadata

def debug_search():
    print("🔍 Debugging search functionality...")
    
    db = SessionLocal()
    try:
        # Check database contents
        print("\n📊 Database Status:")
        video_count = db.query(Video).count()
        frame_count = db.query(Frame).count()
        embedding_count = db.query(EmbeddingMetadata).count()
        
        print(f"  Videos: {video_count}")
        print(f"  Frames: {frame_count}")
        print(f"  Embeddings: {embedding_count}")
        
        # Check completed videos
        completed_videos = db.query(Video).filter(Video.processing_status == "complete").all()
        print(f"  Completed videos: {len(completed_videos)}")
        
        for video in completed_videos:
            print(f"    - {video.filename} ({video.video_id[:8]}...)")
        
        # Check embedding metadata details
        print("\n🔍 Embedding Metadata Sample:")
        embeddings = db.query(EmbeddingMetadata).limit(5).all()
        for emb in embeddings:
            print(f"  ID: {emb.id}, Frame: {emb.frame_id[:8]}..., Video: {emb.video_id[:8]}..., FAISS: {emb.faiss_index}")
        
        # Check FAISS index
        print("\n📦 FAISS Index Status:")
        vector_store = get_vector_store()
        print(f"  Total vectors: {vector_store.index.ntotal}")
        print(f"  Dimension: {vector_store.dimension}")
        
        # Test search with very low threshold
        print("\n🔍 Testing Search with Low Threshold:")
        generator = get_embedding_generator()
        query = "coffee beans"
        embedding = generator.generate_text_embedding(query)
        print(f"  Query embedding shape: {embedding.shape}")
        
        # Search with very low threshold
        results = vector_store.search(
            query_embedding=embedding,
            k=10,
            min_similarity=0.0,  # No threshold
            db=db
        )
        print(f"  Results with 0.0 threshold: {len(results)}")
        
        if results:
            print("  Top results:")
            for i, result in enumerate(results[:3]):
                print(f"    {i+1}. Similarity: {result['similarity_score']:.4f}, "
                      f"Frame: {result['frame_id'][:8]}..., "
                      f"Video: {result['video_id'][:8]}...")
        
        # Test with different queries
        test_queries = ["person", "object", "scene", "video"]
        print(f"\n🧪 Testing Different Queries:")
        for test_query in test_queries:
            test_embedding = generator.generate_text_embedding(test_query)
            test_results = vector_store.search(
                query_embedding=test_embedding,
                k=5,
                min_similarity=0.0,
                db=db
            )
            print(f"  '{test_query}': {len(test_results)} results")
            if test_results:
                print(f"    Best similarity: {test_results[0]['similarity_score']:.4f}")
        
    except Exception as e:
        print(f"❌ Debug failed: {e}")
        import traceback
        traceback.print_exc()
    finally:
        db.close()

if __name__ == "__main__":
    debug_search()