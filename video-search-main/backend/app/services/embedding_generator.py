import torch
import numpy as np
from PIL import Image
from transformers import CLIPProcessor, CLIPModel
from typing import Union, List
import os

class EmbeddingGenerator:
    """
    generate semantic embeddings for images and text using CLIP model
    """

    def __init__(self):
        self.model_name = "openai/clip-vit-base-patch32"
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        print(f"Loading the CLIP model: {self.model_name}")
        print(f"using device: {self.device}")

        self.model = CLIPModel.from_pretrained(self.model_name)
        self.processor = CLIPProcessor.from_pretrained(self.model_name)

        self.model = self.model.to(self.device)
        self.model.eval()
        print("CLIP model loaded successfully")

    def generate_image_embeddings_batch(self, image_paths: List[str], batch_size: int = 32) -> List[np.ndarray]:
        """
        Generate normalized embeddings for multiple images in batches (much faster).
        
        Args:
            image_paths: List of paths to image files
            batch_size: Number of images to process at once (32-64 optimal)
            
        Returns:
            List of normalized embeddings as numpy arrays
        """
        all_embeddings = []
        
        for i in range(0, len(image_paths), batch_size):
            batch_paths = image_paths[i:i + batch_size]
            
            try:
                # Load batch of images
                batch_images = []
                for path in batch_paths:
                    if not os.path.exists(path):
                        raise FileNotFoundError(f"Image file not found: {path}")
                    image = Image.open(path).convert('RGB')
                    batch_images.append(image)
                
                # Process entire batch at once
                inputs = self.processor(images=batch_images, return_tensors="pt")
                inputs = {k: v.to(self.device) for k, v in inputs.items()}
                
                # Generate embeddings for entire batch
                with torch.no_grad():
                    image_features = self.model.get_image_features(**inputs)
                
                # Convert to numpy and normalize each embedding
                batch_embeddings = image_features.cpu().numpy()
                for embedding in batch_embeddings:
                    normalized_embedding = self._normalize_embedding(embedding)
                    all_embeddings.append(normalized_embedding)
                    
            except Exception as e:
                raise Exception(f"Error generating batch embeddings: {str(e)}")
        
        return all_embeddings

    def generate_image_embedding(self, image_path: Union[str, Image.Image]) -> np.ndarray:
        """
        Generate normalized 512-dimensional embedding for an image.
        """
        try:
            if isinstance(image_path, str):
                if not os.path.exists(image_path):
                    raise FileNotFoundError(f"Image file not found: {image_path}")
                image = Image.open(image_path).convert('RGB')
            else:
                image = image_path.convert('RGB')

            inputs = self.processor(images=image, return_tensors="pt")
            inputs = {k: v.to(self.device) for k, v in inputs.items()}

            with torch.no_grad():
                image_features = self.model.get_image_features(**inputs)

            embedding = image_features.cpu().numpy().flatten()
            normalized_embedding = self._normalize_embedding(embedding)

            return normalized_embedding

        except Exception as e:
            raise Exception(f"Error generating image embedding: {str(e)}")

    #generate embeddings for text (search side) (FAISS search)
    def generate_text_embedding(self, text: str) -> np.ndarray:
        """
        generate normalized 512-dimensional embedding for text
        """
        try:
            if not text or not text.strip():
                raise ValueError("Text cannot be empty")
            
            # Process text
            inputs = self.processor(text=[text], return_tensors="pt", padding=True)
            inputs = {k: v.to(self.device) for k, v in inputs.items()}
            
            # Generate embedding
            with torch.no_grad():
                text_features = self.model.get_text_features(**inputs)
            
            # Convert to numpy and normalize
            embedding = text_features.cpu().numpy().flatten()
            normalized_embedding = self._normalize_embedding(embedding)
            
            return normalized_embedding
            
        except Exception as e:
            raise Exception(f"Error generating text embedding: {str(e)}")
    
    def _normalize_embedding(self, embedding: np.ndarray) -> np.ndarray:
        """
        Normalize embedding to unit length for cosine similarity.
        
        Args:
            embedding: Raw embedding vector
            
        Returns:
            Normalized embedding (unit length)
        """
        norm = np.linalg.norm(embedding)
        if norm == 0:
            return embedding
        return embedding / norm
    
    def get_embedding_dimension(self) -> int:
        """
        Get the dimension of embeddings produced by this model.
        
        Returns:
            Embedding dimension (512 for CLIP ViT-B/32)
        """
        return 512
    
    def compute_similarity(self, embedding1: np.ndarray, embedding2: np.ndarray) -> float:
        """
        Compute cosine similarity between two normalized embeddings.

        Args:
            embedding1: First normalized embedding
            embedding2: Second normalized embedding

        Returns:
            Cosine similarity score (0.0 to 1.0)
        """
        # for normalized vectors, dot product = cosine similarity
        similarity = np.dot(embedding1, embedding2)
        return float(similarity)

    def rerank(self, query: str, frame_paths: list, original_scores: list, top_k: int = 10) -> list:
        """
        Rerank candidate frames by computing fresh exact cosine similarity scores.

        Takes the same CLIP model already loaded and re-encodes each frame from
        disk, giving a second independent ranking signal for RRF fusion.

        Args:
            query: The search query text
            frame_paths: Ordered list of frame file paths (matches search_results order)
            original_scores: Original CLIP similarity scores in the same order
            top_k: Maximum number of results to return

        Returns:
            List of (original_index, reranked_score) tuples sorted descending by score.
            original_index maps back to the position in frame_paths / search_results.
            Missing frame files are skipped with a warning; if ALL frames are missing
            the original top_k ordering is returned unchanged.
        """
        # Separate valid paths from missing ones — skip missing gracefully
        valid_pairs = []  # (original_index, path)
        for i, path in enumerate(frame_paths):
            if path and os.path.exists(path):
                valid_pairs.append((i, path))
            else:
                print(f"⚠️  Reranker: skipping missing frame [{i}]: {path!r}")

        if not valid_pairs:
            print("⚠️  Reranker: no valid frames found, returning original order")
            return [(i, original_scores[i]) for i in range(min(top_k, len(original_scores)))]

        valid_indices = [p[0] for p in valid_pairs]
        valid_file_paths = [p[1] for p in valid_pairs]

        # Fresh text embedding for the query
        text_embedding = self.generate_text_embedding(query)

        # Fresh image embeddings in one batch pass (GPU-efficient)
        image_embeddings = self.generate_image_embeddings_batch(valid_file_paths)

        # Exact cosine similarity — embeddings are already L2-normalised, so dot = cosine
        scored = []
        for original_i, img_emb in zip(valid_indices, image_embeddings):
            score = float(np.dot(text_embedding, img_emb))
            scored.append((original_i, score))

        scored.sort(key=lambda x: x[1], reverse=True)
        return scored[:top_k]


# Global instance (singleton pattern for efficiency)
_embedding_generator = None

def get_embedding_generator() -> EmbeddingGenerator:
    """
    Get global embedding generator instance (singleton).
    Loads model only once for efficiency.
    """
    global _embedding_generator
    if _embedding_generator is None:
        _embedding_generator = EmbeddingGenerator()
    return _embedding_generator
