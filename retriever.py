import streamlit as st
import numpy as np
from tokenizer import process_document
from embedder import create_embeddings
from sentence_transformers import SentenceTransformer

def cosine_similarity(a, b):
    # a: (N, D), b: (D,)
    a_norm = a / np.linalg.norm(a, axis=1, keepdims=True)
    b_norm = b / np.linalg.norm(b)
    return np.dot(a_norm, b_norm)

def retrieve_top_chunks(query, doc_chunks, embeddings, top_k=5):
    # Embed the query
    model = SentenceTransformer("BAAI/bge-base-en-v1.5")
    query_emb = model.encode([query], convert_to_numpy=True)[0]
    # Compute similarities
    scores = cosine_similarity(np.array(embeddings), query_emb)
    # Get top k indices
    top_indices = np.argsort(scores)[-top_k:][::-1]
    # Return top chunks and scores
    return [(doc_chunks[i], scores[i]) for i in top_indices]

