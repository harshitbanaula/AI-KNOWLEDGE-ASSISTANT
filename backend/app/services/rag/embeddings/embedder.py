"""
Wraps the HuggingFace embedding model. Loading a sentence-transformers
model is expensive (reads weights off disk/downloads them) — @lru_cache
means it happens exactly once per process, not once per request.
"""

import os

# Must be set before transformers/sentence_transformers are imported anywhere.
# Without this, transformers auto-detects TensorFlow and tries to load its
# TF integration layer — which crashes on machines with TensorFlow + Keras 3
# installed (a known upstream incompatibility, unrelated to our code).
os.environ.setdefault("USE_TF", "0")
os.environ.setdefault("USE_TORCH", "1")

from functools import lru_cache

from langchain_huggingface import HuggingFaceEmbeddings

from app.config.settings import settings


@lru_cache
def get_embedding_function() -> HuggingFaceEmbeddings:
    return HuggingFaceEmbeddings(
        model_name=settings.EMBEDDING_MODEL_NAME,
        model_kwargs={"device": "cpu"},
        encode_kwargs={"normalize_embeddings": True},
    )