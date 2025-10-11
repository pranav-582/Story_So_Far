from typing import List
from sentence_transformers import SentenceTransformer
from langchain.docstore.document import Document
from tokenizer import process_document


def create_embeddings(doc_chunks: List[Document]) -> List:
    """
    Create embeddings from Document chunks using BAAI/bge-base-en-v1.5 model.
    
    Args:
        doc_chunks: List of Document objects from tokenizer (output of text_splitter.split_documents)
        
    Returns:
        List of embeddings (numpy arrays)
    """
    model = SentenceTransformer("BAAI/bge-base-en-v1.5")
    texts = [doc.page_content for doc in doc_chunks]
    embeddings = model.encode(texts, convert_to_numpy=True)
    return list(embeddings)


