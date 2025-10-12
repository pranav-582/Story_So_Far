import streamlit as st
import numpy as np
from sentence_transformers import SentenceTransformer
from langchain.docstore.document import Document
from typing import List, Tuple
from db_manager import PgVectorDB


def retrieve_top_chunks(query: str, session_id: str, top_k: int = 5) -> List[Tuple[Document, float]]:
    """
    Retrieve top-k most similar chunks using pgvector database search.
    
    Args:
        query: User's query string
        session_id: Current session ID to limit search scope
        top_k: Number of top results to return
        
    Returns:
        List of tuples (Document, similarity_score)
    """
    # Embed the query
    model = SentenceTransformer("BAAI/bge-base-en-v1.5")
    query_emb = model.encode([query], convert_to_numpy=True)[0]
    
    # Convert to list for database query
    query_embedding_list = query_emb.tolist()
    
    # Search using pgvector
    db = PgVectorDB()
    results = db.search_similar_chunks_pgvector(query_embedding_list, session_id, top_k)
    db.close()
    
    # Convert results to Document objects
    retrieved_chunks = []
    for result in results:
        chunk_text = result['chunk_text']
        metadata = result['metadata'] if result['metadata'] else {}
        similarity = result['similarity']
        
        doc = Document(page_content=chunk_text, metadata=metadata)
        retrieved_chunks.append((doc, similarity))
    
    return retrieved_chunks

