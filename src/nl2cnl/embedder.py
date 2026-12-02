from numpy import argsort
from sentence_transformers import SentenceTransformer
from transformers.utils import logging

EMBEDDING_MODEL = "paraphrase-multilingual-MiniLM-L12-v2"

logging.disable_progress_bar()  # Hides the "Loading weights" bar, which ruined CliUI aesthetic

try:
    embedding_model = SentenceTransformer(EMBEDDING_MODEL, device="cpu", local_files_only=True)
except OSError:  # Downloads it if not previously installed
    embedding_model = SentenceTransformer(EMBEDDING_MODEL, device="cpu")


def create_embedding(li: list[str]):
    return embedding_model.encode(
        inputs=li,
        convert_to_numpy=True,
        normalize_embeddings=True,
        show_progress_bar=False
    )

# TODO: BETTER NAME FOR THIS
def get_top_k(emb1, emb2, top_k):
    scores = emb1 @ emb2 # Cosine similarity (vectors are normalized)
    return argsort(scores)[::-1][:top_k]