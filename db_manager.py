import os
import psycopg2
from psycopg2.extras import RealDictCursor, Json
from psycopg2.extensions import register_adapter, AsIs
from pgvector.psycopg2 import register_vector
import numpy as np
from typing import List, Dict, Tuple, Optional
from dotenv import load_dotenv
import uuid
import bcrypt

load_dotenv()

# Get encryption key from environment
ENCRYPTION_KEY = os.getenv('ENCRYPTION_KEY', 'default-encryption-key-change-this')

# Register UUID adapter for psycopg2
def adapt_uuid(val):
    return AsIs(f"'{val}'")

register_adapter(uuid.UUID, adapt_uuid)


class PgVectorDB:
    """Database connection and operations for LegalDocs PostgreSQL with pgvector."""
    
    def __init__(self):
        """Initialize database connection."""
        self.db_config = {
            'dbname': 'LegalDocs',
            'user': 'user',
            'password': 'password',
            'host': os.getenv('DB_HOST', 'localhost'),
            'port': os.getenv('DB_PORT', '5432')
        }
        self.conn = None
        self.connect()
    
    def connect(self):
        """Establish database connection."""
        try:
            self.conn = psycopg2.connect(**self.db_config)
            register_vector(self.conn)
            print("✓ Connected to LegalDocs database")
        except Exception as e:
            print(f"✗ Database connection failed: {e}")
            raise
    
    def close(self):
        """Close database connection."""
        if self.conn:
            self.conn.close()
            print("✓ Database connection closed")
    
    # ==================== USER OPERATIONS ====================
    
    def create_user(self, email: str, password: str) -> str:
        """Create a new user with hashed password and return user_id."""
        hashed_password = bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt())
        
        with self.conn.cursor() as cur:
            cur.execute(
                'INSERT INTO "User" (email, password) VALUES (%s, %s) RETURNING user_id',
                (email, hashed_password.decode('utf-8'))
            )
            user_id = cur.fetchone()[0]
            self.conn.commit()
            return str(user_id)
    
    def verify_user(self, email: str, password: str) -> Optional[str]:
        """Verify user credentials and return user_id if valid."""
        with self.conn.cursor() as cur:
            cur.execute('SELECT user_id, password FROM "User" WHERE email = %s', (email,))
            result = cur.fetchone()
            if result:
                user_id, stored_hash = result
                if bcrypt.checkpw(password.encode('utf-8'), stored_hash.encode('utf-8')):
                    return str(user_id)
        return None
    
    def get_user_by_email(self, email: str) -> Optional[Dict]:
        """Get user details by email."""
        with self.conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute('SELECT user_id, email, created_at FROM "User" WHERE email = %s', (email,))
            result = cur.fetchone()
            return dict(result) if result else None

    # ==================== CHAT SESSION OPERATIONS ====================
    
    def create_chat_session(self, user_id: str, title: str) -> str:
        """Create a new chat session and return session_id."""
        with self.conn.cursor() as cur:
            cur.execute(
                'INSERT INTO "ChatSession" (user_id, title) VALUES (%s, %s) RETURNING session_id',
                (uuid.UUID(user_id), title)
            )
            session_id = cur.fetchone()[0]
            self.conn.commit()
            return str(session_id)
    
    def update_session_activity(self, session_id: str):
        """Update last_active_at timestamp for a session."""
        with self.conn.cursor() as cur:
            cur.execute(
                'UPDATE "ChatSession" SET last_active_at = CURRENT_TIMESTAMP WHERE session_id = %s',
                (uuid.UUID(session_id),)
            )
            self.conn.commit()
    
    def update_session_title(self, session_id: str, title: str):
        """Update chat session title."""
        with self.conn.cursor() as cur:
            cur.execute(
                'UPDATE "ChatSession" SET title = %s WHERE session_id = %s',
                (title, uuid.UUID(session_id))
            )
            self.conn.commit()
    
    def get_user_sessions(self, user_id: str) -> List[Dict]:
        """Get all chat sessions for a user."""
        with self.conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                'SELECT * FROM "ChatSession" WHERE user_id = %s ORDER BY last_active_at DESC',
                (uuid.UUID(user_id),)
            )
            return [dict(row) for row in cur.fetchall()]
    
    def get_session_by_id(self, session_id: str) -> Optional[Dict]:
        """Get a specific session by ID."""
        with self.conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                'SELECT * FROM "ChatSession" WHERE session_id = %s',
                (uuid.UUID(session_id),)
            )
            result = cur.fetchone()
            return dict(result) if result else None
    
    # ==================== MESSAGE OPERATIONS ====================
    
    def insert_message(self, session_id: str, role: str, content: str, 
                      retrieved_chunk_ids: Optional[List[str]] = None) -> str:
        """Insert a chat message with encryption and return message_id."""
        with self.conn.cursor() as cur:
            chunk_ids_json = Json([str(cid) for cid in retrieved_chunk_ids]) if retrieved_chunk_ids else None
            cur.execute(
                'INSERT INTO "Message" (session_id, role, content, retrieved_chunk_ids) '
                'VALUES (%s, %s, pgp_sym_encrypt(%s, %s), %s) RETURNING message_id',
                (uuid.UUID(session_id), role, content, ENCRYPTION_KEY, chunk_ids_json)
            )
            message_id = cur.fetchone()[0]
            self.conn.commit()
            return str(message_id)
    
    def get_session_messages(self, session_id: str) -> List[Dict]:
        """Get all messages for a session in chronological order with decryption."""
        with self.conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                'SELECT message_id, session_id, role, '
                'pgp_sym_decrypt(content::bytea, %s) as content, '
                '"timestamp", retrieved_chunk_ids '
                'FROM "Message" WHERE session_id = %s ORDER BY "timestamp" ASC',
                (ENCRYPTION_KEY, uuid.UUID(session_id))
            )
            return [dict(row) for row in cur.fetchall()]
    
    def save_redis_messages_to_db(self, session_id: str, messages: List[Dict]) -> int:
        """
        Save multiple messages from Redis to PostgreSQL database with encryption.
        Returns the number of messages saved.
        """
        count = 0
        with self.conn.cursor() as cur:
            # Check if messages already exist for this session
            cur.execute(
                'SELECT COUNT(*) FROM "Message" WHERE session_id = %s',
                (uuid.UUID(session_id),)
            )
            existing_count = cur.fetchone()[0]
            
            if existing_count > 0:
                # Messages already saved, skip to prevent duplicates
                return 0
            
            # Save all messages with encryption
            for msg in messages:
                role = msg.get('role')
                content = msg.get('content')
                
                if role and content:
                    # Encrypt the message content using pgcrypto
                    cur.execute(
                        'INSERT INTO "Message" (session_id, role, content) '
                        'VALUES (%s, %s, pgp_sym_encrypt(%s, %s))',
                        (uuid.UUID(session_id), role, content, ENCRYPTION_KEY)
                    )
                    count += 1
            self.conn.commit()
        return count
    
    def get_message_count(self, session_id: str) -> int:
        """Get count of messages in a session."""
        with self.conn.cursor() as cur:
            cur.execute(
                'SELECT COUNT(*) FROM "Message" WHERE session_id = %s',
                (uuid.UUID(session_id),)
            )
            return cur.fetchone()[0]
    
    def get_formatted_conversation_history(self, session_id: str, limit: int = 10) -> str:
        """Get formatted conversation history for LLM context (last N messages)."""
        with self.conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                'SELECT role, pgp_sym_decrypt(content::bytea, %s) as content '
                'FROM "Message" WHERE session_id = %s '
                'ORDER BY "timestamp" DESC LIMIT %s',
                (ENCRYPTION_KEY, uuid.UUID(session_id), limit)
            )
            messages = list(cur.fetchall())
            
        if not messages:
            return ""
        
        # Reverse to get chronological order
        messages.reverse()
        
        formatted = []
        for msg in messages:
            role = msg['role'].capitalize()
            content = msg['content']
            formatted.append(f"{role}: {content}")
        
        return "\n".join(formatted)
    
    def delete_session(self, session_id: str):
        """Delete a chat session (cascades to messages, documents, and chunks)."""
        with self.conn.cursor() as cur:
            cur.execute(
                'DELETE FROM "ChatSession" WHERE session_id = %s',
                (uuid.UUID(session_id),)
            )
            self.conn.commit()
    
    # ==================== DOCUMENT & CHUNK OPERATIONS ====================
    
    @staticmethod
    def calculate_text_similarity(text1: str, text2: str) -> float:
        """Calculate similarity between two texts using SequenceMatcher (fast)."""
        from difflib import SequenceMatcher
        return SequenceMatcher(None, text1, text2).ratio()
    
    def find_duplicate_in_session(self, session_id: str, first_two_chunks: List[str]) -> bool:
        """
        Check if duplicate document exists in the CURRENT session only.
        Returns True if duplicate found, False otherwise.
        Used to prevent re-uploading same document in same session.
        """
        if len(first_two_chunks) < 2:
            return False
        
        with self.conn.cursor(cursor_factory=RealDictCursor) as cur:
            # Get all documents in this specific session
            cur.execute('''
                SELECT document_id 
                FROM "Document" 
                WHERE session_id = %s
            ''', (uuid.UUID(session_id),))
            
            document_ids = [row['document_id'] for row in cur.fetchall()]
            
            # For each document in this session, get first 2 chunks and compare
            for doc_id in document_ids:
                cur.execute('''
                    SELECT chunk_text 
                    FROM "DocumentChunk" 
                    WHERE document_id = %s 
                    ORDER BY chunk_index ASC 
                    LIMIT 2
                ''', (doc_id,))
                
                existing_chunks = [row['chunk_text'] for row in cur.fetchall()]
                
                if len(existing_chunks) < 2:
                    continue
                
                # Compare both chunks
                sim1 = self.calculate_text_similarity(first_two_chunks[0], existing_chunks[0])
                sim2 = self.calculate_text_similarity(first_two_chunks[1], existing_chunks[1])
                
                avg_similarity = (sim1 + sim2) / 2
                
                if avg_similarity >= 0.90:
                    return True  # Duplicate found in this session
        
        return False  # No duplicate in this session
    
    def find_duplicate_document(self, user_id: str, first_two_chunks: List[str]) -> Optional[str]:
        """
        Find duplicate document by comparing first 2 chunks with 90% similarity threshold.
        Returns document_id if duplicate found, None otherwise.
        """
        if len(first_two_chunks) < 2:
            return None
        
        with self.conn.cursor(cursor_factory=RealDictCursor) as cur:
            # Get all documents for this user
            cur.execute('''
                SELECT DISTINCT d.document_id 
                FROM "Document" d
                JOIN "ChatSession" cs ON d.session_id = cs.session_id
                WHERE cs.user_id = %s
            ''', (uuid.UUID(user_id),))
            
            document_ids = [row['document_id'] for row in cur.fetchall()]
            
            # For each document, get first 2 chunks and compare
            for doc_id in document_ids:
                cur.execute('''
                    SELECT chunk_text 
                    FROM "DocumentChunk" 
                    WHERE document_id = %s 
                    ORDER BY chunk_index ASC 
                    LIMIT 2
                ''', (doc_id,))
                
                existing_chunks = [row['chunk_text'] for row in cur.fetchall()]
                
                if len(existing_chunks) < 2:
                    continue
                
                # Compare both chunks
                sim1 = self.calculate_text_similarity(first_two_chunks[0], existing_chunks[0])
                sim2 = self.calculate_text_similarity(first_two_chunks[1], existing_chunks[1])
                
                avg_similarity = (sim1 + sim2) / 2
                
                if avg_similarity >= 0.90:
                    return str(doc_id)
        
        return None
    
    def create_document_with_chunks(self, session_id: str, file_name: str, 
                                   chunks: List, embeddings: List, status: str = "EMBEDDED") -> str:
        """
        Create a Document record and store all chunks with embeddings in a transaction.
        Returns document_id.
        
        Args:
            chunks: List of Document objects from tokenizer
            embeddings: List of numpy arrays from embedder
        """
        with self.conn.cursor() as cur:
            # Create Document record (without storage_path)
            cur.execute('''
                INSERT INTO "Document" (session_id, file_name, status)
                VALUES (%s, %s, %s)
                RETURNING document_id
            ''', (uuid.UUID(session_id), file_name, status))
            
            document_id = cur.fetchone()[0]
            
            # Insert all chunks with embeddings
            for idx, (chunk, embedding) in enumerate(zip(chunks, embeddings)):
                chunk_text = chunk.page_content
                metadata = Json(chunk.metadata) if chunk.metadata else None
                embedding_list = embedding.tolist() if hasattr(embedding, 'tolist') else list(embedding)
                
                cur.execute('''
                    INSERT INTO "DocumentChunk" 
                    (document_id, chunk_text, embedding, chunk_index, metadata)
                    VALUES (%s, %s, %s, %s, %s)
                ''', (document_id, chunk_text, embedding_list, idx, metadata))
            
            self.conn.commit()
            return str(document_id)
    
    def link_document_to_session(self, document_id: str, session_id: str, file_name: str) -> str:
        """
        Create a new Document record that points to existing chunks (for duplicate detection).
        Returns the new document_id.
        """
        with self.conn.cursor() as cur:
            cur.execute('''
                INSERT INTO "Document" (session_id, file_name, status)
                VALUES (%s, %s, %s)
                RETURNING document_id
            ''', (uuid.UUID(session_id), file_name, "DUPLICATE"))
            
            new_document_id = cur.fetchone()[0]
            
            # Copy chunk references from original document
            cur.execute('''
                INSERT INTO "DocumentChunk" (document_id, chunk_text, embedding, chunk_index, metadata)
                SELECT %s, chunk_text, embedding, chunk_index, metadata
                FROM "DocumentChunk"
                WHERE document_id = %s
            ''', (new_document_id, uuid.UUID(document_id)))
            
            self.conn.commit()
            return str(new_document_id)
    
    def get_session_document_chunks(self, session_id: str) -> tuple:
        """
        Get all chunks and embeddings for documents in a session.
        Returns (chunks, embeddings) where chunks is List[Document] and embeddings is List[np.ndarray].
        """
        from langchain.docstore.document import Document
        import numpy as np
        
        with self.conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute('''
                SELECT dc.chunk_text, dc.embedding, dc.metadata
                FROM "DocumentChunk" dc
                JOIN "Document" d ON dc.document_id = d.document_id
                WHERE d.session_id = %s
                ORDER BY d.document_id, dc.chunk_index
            ''', (uuid.UUID(session_id),))
            
            rows = cur.fetchall()
            
            chunks = []
            embeddings = []
            
            for row in rows:
                # Reconstruct Document object
                metadata = dict(row['metadata']) if row['metadata'] else {}
                chunk = Document(page_content=row['chunk_text'], metadata=metadata)
                chunks.append(chunk)
                
                # Convert embedding to numpy array
                embedding = np.array(row['embedding'])
                embeddings.append(embedding)
            
            return chunks, embeddings
    
    def search_similar_chunks_pgvector(self, query_embedding: List[float], 
                                      session_id: str, top_k: int = 5) -> List[Dict]:
        """
        Search for similar chunks using pgvector cosine distance within current session.
        Returns list of dicts with chunk_text, metadata, and similarity score.
        """
        with self.conn.cursor(cursor_factory=RealDictCursor) as cur:
            # Use pgvector's <=> operator for cosine distance
            # Lower distance = more similar, so we ORDER BY distance ASC
            cur.execute('''
                SELECT dc.chunk_text, dc.metadata, 
                       (1 - (dc.embedding <=> %s::vector)) as similarity
                FROM "DocumentChunk" dc
                JOIN "Document" d ON dc.document_id = d.document_id
                WHERE d.session_id = %s
                ORDER BY dc.embedding <=> %s::vector ASC
                LIMIT %s
            ''', (query_embedding, uuid.UUID(session_id), query_embedding, top_k))
            
            return [dict(row) for row in cur.fetchall()]
    

