import os
from groq import Groq
from typing import List, Dict
from dotenv import load_dotenv

load_dotenv()


class OnlineLLM:
    """Handler for Groq online LLM (gpt-oss-20b)."""
    
    def __init__(self, model_name: str = None, api_key: str = None):
        """
        Initialize Groq LLM client.
        
        Args:
            model_name: Name of the Groq model (default: from .env GROQ_MODEL or openai/gpt-oss-20b)
            api_key: Groq API key (default: from .env GROQ_API_KEY)
        """
        self.model_name = model_name or os.getenv("GROQ_MODEL", "openai/gpt-oss-20b")
        self.api_key = api_key or os.getenv("GROQ_API_KEY")
        
        if not self.api_key:
            raise ValueError("GROQ_API_KEY not found in environment variables")
        
        self.client = Groq(api_key=self.api_key)
    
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
        
        # Create messages with conversation history
        messages = self._create_messages(query, context, conversation_history)
        
        try:
            if stream:
                return self._generate_stream(messages)
            else:
                chat_completion = self.client.chat.completions.create(
                    messages=messages,
                    model=self.model_name,
                    temperature=0.7,
                    max_tokens=1000,
                    top_p=0.9,
                )
                
                response = chat_completion.choices[0].message.content
                return response.strip()
        
        except Exception as e:
            return f"Error calling Groq API: {str(e)}"
    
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
        messages = self._create_messages(query, context)
        
        try:
            chat_completion = self.client.chat.completions.create(
                messages=messages,
                model=self.model_name,
                temperature=0.7,
                max_tokens=1000,
                top_p=0.9,
                stream=True,
            )
            
            for chunk in chat_completion:
                if chunk.choices[0].delta.content:
                    yield chunk.choices[0].delta.content
        
        except Exception as e:
            yield f"Error: {str(e)}"
    
    def _generate_stream(self, messages: List[Dict]) -> str:
        """Generate complete response from stream."""
        full_response = ""
        
        chat_completion = self.client.chat.completions.create(
            messages=messages,
            model=self.model_name,
            temperature=0.7,
            max_tokens=1000,
            top_p=0.9,
            stream=True,
        )
        
        for chunk in chat_completion:
            if chunk.choices[0].delta.content:
                full_response += chunk.choices[0].delta.content
        
        return full_response.strip()
    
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
    
    def _create_messages(self, query: str, context: str, conversation_history: str = None) -> List[Dict]:
        """Create messages array for the LLM."""
        system_message = """You are a professional legal document assistant. Your role is to:
1. Answer questions accurately based ONLY on the provided legal document context
2. Be precise and professional in your responses
3. Cite specific information from the documents when relevant
4. If the answer is not in the provided context, clearly state that
5. Use clear, concise language suitable for legal document analysis
6. Consider the conversation history when answering follow-up questions"""
        
        history_section = ""
        if conversation_history:
            history_section = f"""Previous Conversation:
{conversation_history}

"""
        
        user_message = f"""{history_section}Context from Legal Documents:
{context}

User Question: {query}

Please provide a clear, accurate answer based on the context above."""
        
        return [
            {"role": "system", "content": system_message},
            {"role": "user", "content": user_message}
        ]
    
    def check_api_status(self) -> bool:
        """Check if Groq API is accessible."""
        try:
            # Try a simple API call
            self.client.chat.completions.create(
                messages=[{"role": "user", "content": "test"}],
                model=self.model_name,
                max_tokens=5,
            )
            return True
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
    llm = OnlineLLM()
    return llm.generate_response(query, retrieved_chunks, stream=stream)


