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
    
    def delete_session(self, session_id: str):
        """Delete a chat session (cascades to messages, documents, and chunks)."""
        with self.conn.cursor() as cur:
            cur.execute(
                'DELETE FROM "ChatSession" WHERE session_id = %s',
                (uuid.UUID(session_id),)
            )
            self.conn.commit()
    
