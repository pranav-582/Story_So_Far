import requests
import json
import os
from typing import List, Dict
from dotenv import load_dotenv

load_dotenv()


class OfflineLLM:
    """Handler for Ollama offline LLM (Qwen 3 1.7B)."""
    
    def __init__(self, model_name: str = None, base_url: str = None):
        """
        Initialize Ollama LLM client.
        
        Args:
            model_name: Name of the Ollama model (default: from .env OLLAMA_MODEL)
            base_url: Ollama API base URL (default: from .env OLLAMA_BASE_URL)
        """
        self.model_name = model_name or os.getenv("OLLAMA_MODEL", "qwen3:1.7b")
        self.base_url = base_url or os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
        self.api_url = f"{self.base_url}/api/generate"
    
    def generate_response(self, query: str, context_chunks: List[Dict], stream: bool = False, conversation_history: str = None) -> str:
        """
        Generate response from LLM using user query and retrieved document chunks.
        
        Args:
            query: User's question/query
            context_chunks: List of retrieved document chunks with metadata
            stream: Whether to stream the response
            conversation_history: Optional conversation history for context
            
        Returns:
            Generated response from the LLM
        """
        # Build context from retrieved chunks
        context = self._build_context(context_chunks)
        
        # Create prompt with conversation history
        prompt = self._create_prompt(query, context, conversation_history)
        
        # Call Ollama API
        payload = {
            "model": self.model_name,
            "prompt": prompt,
            "stream": stream,
            "options": {
                "temperature": 0.7,
                "top_p": 0.9,
                "max_tokens": 1000
            }
        }
        
        try:
            response = requests.post(self.api_url, json=payload)
            response.raise_for_status()
            
            if stream:
                return self._handle_stream_response(response)
            else:
                result = response.json()
                raw_response = result.get("response", "")
                # Remove thinking tags
                cleaned_response = self._remove_thinking_tags(raw_response)
                return cleaned_response
        
        except requests.exceptions.RequestException as e:
            return f"Error connecting to Ollama: {str(e)}\n\nMake sure Ollama is running with: ollama serve"
    
    def generate_response_stream(self, query: str, context_chunks: List[Dict]):
        """
        Generate streaming response from LLM.
        
        Args:
            query: User's question/query
            context_chunks: List of retrieved document chunks
            
        Yields:
            Chunks of generated text
        """
        context = self._build_context(context_chunks)
        prompt = self._create_prompt(query, context)
        
        payload = {
            "model": self.model_name,
            "prompt": prompt,
            "stream": True,
            "options": {
                "temperature": 0.7,
                "top_p": 0.9,
                "max_tokens": 1000
            }
        }
        
        try:
            response = requests.post(self.api_url, json=payload, stream=True)
            response.raise_for_status()
            
            for line in response.iter_lines():
                if line:
                    json_response = json.loads(line)
                    if "response" in json_response:
                        yield json_response["response"]
        
        except requests.exceptions.RequestException as e:
            yield f"Error: {str(e)}"
    
    def _build_context(self, chunks: List[Dict]) -> str:
        """Build context string from retrieved chunks."""
        if not chunks:
            return "No relevant context found."
        
        context_parts = []
        for i, chunk in enumerate(chunks, 1):
            # Handle both database chunks and retriever chunks
            if isinstance(chunk, tuple):
                # From retriever.py: (Document object, score)
                doc, score = chunk
                text = doc.page_content
                source = doc.metadata.get('source', 'Unknown')
                page = doc.metadata.get('page', 'N/A')
            else:
                # From database: dict with chunk_text, metadata, etc.
                text = chunk.get('chunk_text', '')
                metadata = chunk.get('metadata', {})
                source = chunk.get('file_name', metadata.get('source', 'Unknown'))
                page = metadata.get('page', 'N/A')
            
            context_parts.append(f"[Document {i}: {source}, Page {page}]\n{text}\n")
        
        return "\n".join(context_parts)
    
    def _create_prompt(self, query: str, context: str, conversation_history: str = None) -> str:
        """Create the prompt for the LLM."""
        history_section = ""
        if conversation_history:
            history_section = f"""
Previous Conversation:
{conversation_history}

"""
        
        prompt = f"""You are a legal document assistant. Answer the user's question based ONLY on the provided context from legal documents. Be precise, professional, and cite specific information from the documents when possible.

{history_section}Context from Legal Documents:
{context}

User Question: {query}

Answer (be concise and accurate, referencing the documents when appropriate):"""
        
        return prompt
    
    def _handle_stream_response(self, response) -> str:
        """Handle streaming response and return complete text."""
        full_response = ""
        for line in response.iter_lines():
            if line:
                json_response = json.loads(line)
                if "response" in json_response:
                    full_response += json_response["response"]
        return self._remove_thinking_tags(full_response)
    
    def _remove_thinking_tags(self, text: str) -> str:
        """Remove <think> and </think> tags and their content from response."""
        import re
        # Remove everything between <think> and </think> tags
        cleaned = re.sub(r'<think>.*?</think>', '', text, flags=re.DOTALL)
        # Also remove any standalone tags if they exist
        cleaned = re.sub(r'</?think>', '', cleaned)
        # Clean up extra whitespace
        cleaned = re.sub(r'\n\s*\n\s*\n', '\n\n', cleaned)
        return cleaned.strip()
    
    def check_ollama_status(self) -> bool:
        """Check if Ollama is running and model is available."""
        try:
            response = requests.get(f"{self.base_url}/api/tags")
            response.raise_for_status()
            models = response.json().get("models", [])
            model_names = [m.get("name") for m in models]
            return self.model_name in model_names
        except:
            return False


def generate_answer(query: str, retrieved_chunks: List, stream: bool = False) -> str:
    """
    Convenience function to generate answer from query and retrieved chunks.
    
    Args:
        query: User's question
        retrieved_chunks: Retrieved document chunks from retriever.py
        stream: Whether to stream the response
        
    Returns:
        Generated answer from LLM
    """
    llm = OfflineLLM()
    return llm.generate_response(query, retrieved_chunks, stream=stream)


