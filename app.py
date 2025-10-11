import streamlit as st
from tokenizer import process_document
from embedder import create_embeddings
from retriever import retrieve_top_chunks
from docs_analyzer import is_legal_document
from auth import require_authentication, logout
from offline_llm import OfflineLLM
from online_llm import OnlineLLM
from redis_manager import RedisConversationMemory

# Check authentication first (before anything else)
require_authentication()

# Page configuration
st.set_page_config(
    page_title="ContractLens",
    page_icon="⚖️",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Custom CSS for styling
st.markdown("""
    <style>
    .stApp {
        background-color: #0e1117;
    }
    .chat-message {
        padding: 1.5rem;
        border-radius: 0.5rem;
        margin-bottom: 1rem;
        display: flex;
        flex-direction: column;
    }
    .user-message {
        background-color: #2b313e;
        margin-left: 20%;
    }
    .assistant-message {
        background-color: #1a1d24;
        margin-right: 20%;
    }
    /* Green button for Process Documents */
    button[kind="primary"] {
        background-color: #28a745 !important;
        border-color: #28a745 !important;
    }
    button[kind="primary"]:hover {
        background-color: #218838 !important;
        border-color: #1e7e34 !important;
    }
    /* Red button for End Chat */
    button:has(p:contains("🔴 End Chat")) {
        background-color: #dc3545 !important;
        border-color: #dc3545 !important;
        color: white !important;
    }
    button:has(p:contains("🔴 End Chat")):hover {
        background-color: #c82333 !important;
        border-color: #bd2130 !important;
    }
    </style>
""", unsafe_allow_html=True)

# Initialize session state
if "messages" not in st.session_state:
    st.session_state.messages = []
if "chunks" not in st.session_state:
    st.session_state.chunks = None
if "embeddings" not in st.session_state:
    st.session_state.embeddings = None
if "use_online_model" not in st.session_state:
    st.session_state.use_online_model = True  # Default to online
if "use_offline_model" not in st.session_state:
    st.session_state.use_offline_model = False
if "redis_memory" not in st.session_state:
    st.session_state.redis_memory = RedisConversationMemory()
if "page" not in st.session_state:
    st.session_state.page = "main"

# Sidebar
with st.sidebar:
    st.title("⚖️ ContractLens")
    st.divider()
    
    # New Chat button
    if st.button("➕ New Chat", use_container_width=True, type="primary"):
        from db_manager import PgVectorDB
        db = PgVectorDB()
        
        # Create new session
        existing_sessions = db.get_user_sessions(st.session_state.user_id)
        session_number = len(existing_sessions) + 1
        new_session_id = db.create_chat_session(
            st.session_state.user_id, 
            f"Session {session_number}"
        )
        db.close()
        
        # Clear current chat
        st.session_state.redis_memory.clear_conversation(st.session_state.current_session_id)
        st.session_state.current_session_id = new_session_id
        st.session_state.messages = []
        st.session_state.chunks = None
        st.session_state.embeddings = None
        st.session_state.page = "main"
        st.rerun()
    
    st.divider()
    
    # Previous Chats Section
    st.markdown("### 💬 Previous Chats")
    
    try:
        from db_manager import PgVectorDB
        db = PgVectorDB()
        sessions = db.get_user_sessions(st.session_state.user_id)
        db.close()
        
        if sessions:
            for session in sessions[:10]:  # Show last 10 sessions
                session_id = str(session['session_id'])
                title = session['title']
                last_active = session['last_active_at']
                
                # Format timestamp
                if isinstance(last_active, str):
                    from datetime import datetime
                    try:
                        dt = datetime.fromisoformat(last_active.replace('Z', '+00:00'))
                        time_str = dt.strftime("%b %d, %I:%M %p")
                    except:
                        time_str = str(last_active)[:16]
                else:
                    time_str = str(last_active)[:16]
                
                # Highlight current session
                is_current = session_id == st.session_state.current_session_id
                button_label = f"{'▶ ' if is_current else ''}{title}"
                
                # Create columns for session button and delete
                col1, col2 = st.columns([5, 1])
                
                with col1:
                    if st.button(button_label, key=f"session_{session_id}", use_container_width=True):
                        if session_id != st.session_state.current_session_id:
                            # Load this session
                            from db_manager import PgVectorDB
                            db = PgVectorDB()
                            
                            # Get messages from database
                            messages = db.get_session_messages(session_id)
                            db.close()
                            
                            # Update session state
                            st.session_state.current_session_id = session_id
                            st.session_state.messages = [
                                {"role": msg['role'], "content": msg['content']} 
                                for msg in messages
                            ]
                            st.session_state.chunks = None
                            st.session_state.embeddings = None
                            st.session_state.page = "main"
                            st.rerun()
                
                with col2:
                    if st.button("🗑️", key=f"delete_{session_id}"):
                        if session_id != st.session_state.current_session_id:
                            from db_manager import PgVectorDB
                            db = PgVectorDB()
                            db.delete_session(session_id)
                            db.close()
                            st.rerun()
                        else:
                            st.warning("Cannot delete current session")
                
                # Show timestamp below button
                st.caption(time_str)
        else:
            st.info("No previous chats")
    except Exception as e:
        st.error(f"Error loading sessions: {str(e)}")
    
    st.divider()
    
    # Settings button
    if st.button("⚙️ Settings", use_container_width=True):
        st.session_state.page = "settings"
        st.rerun()

# Main content area - conditional display based on page
if st.session_state.page == "settings":
    # Settings Page
    st.title("⚙️ Settings")
    
    # Back button
    if st.button("← Back to Chat", use_container_width=False):
        st.session_state.page = "main"
        st.rerun()
    
    st.divider()
    
    # User Information Section
    st.markdown("### 👤 User Information")
    st.markdown(f"**Email:** {st.session_state.user_email}")
    st.markdown(f"**User ID:** `{st.session_state.user_id}`")
    
    st.divider()
    
    # Delete All Sessions Section
    st.markdown("### 🗑️ Delete All Chats")
    st.markdown("**Warning:** This will permanently delete all your chat sessions and messages from the database. This action cannot be undone.")
    
    if st.button("Delete All Chat Sessions", use_container_width=True, type="secondary"):
        try:
            from db_manager import PgVectorDB
            db = PgVectorDB()
            
            # Get all user sessions
            sessions = db.get_user_sessions(st.session_state.user_id)
            
            if sessions:
                # Delete all sessions (CASCADE will delete all messages, documents, chunks)
                for session in sessions:
                    session_id = str(session['session_id'])
                    db.delete_session(session_id)
                    # Also clear from Redis
                    st.session_state.redis_memory.clear_conversation(session_id)
                
                # Create a new session for the user
                new_session_id = db.create_chat_session(st.session_state.user_id, "Session 1")
                
                db.close()
                
                # Update session state
                st.session_state.current_session_id = new_session_id
                st.session_state.messages = []
                st.session_state.chunks = None
                st.session_state.embeddings = None
                
                st.success(f"✅ Successfully deleted {len(sessions)} chat session(s) and all messages!")
                st.rerun()
            else:
                st.info("No chat sessions to delete")
                db.close()
                
        except Exception as e:
            st.error(f"❌ Error deleting sessions: {str(e)}")
    
    st.divider()
    
    # Logout Section
    st.markdown("### 🚪 Logout")
    st.markdown("Sign out of your account and return to the login page.")
    
    if st.button("Logout", use_container_width=True, type="primary"):
        logout()

else:
    # Main Chat Page
    st.title("Legal Document Assistant")

    # Model selection at the top
    st.markdown("### 🤖 Select AI Model(s)")
    col1, col2 = st.columns(2)
    with col1:
        online_checked = st.checkbox("Online Model (Groq)", value=st.session_state.use_online_model, key="online_checkbox")
    with col2:
        offline_checked = st.checkbox("Offline Model (Ollama)", value=st.session_state.use_offline_model, key="offline_checkbox")

    # Update session state
    st.session_state.use_online_model = online_checked
    st.session_state.use_offline_model = offline_checked

    # Show warning if no model is selected
    if not online_checked and not offline_checked:
        st.warning("⚠️ Please select at least one model to continue")

    st.divider()

    # Document upload section at the top of chat
    with st.expander("📂 Upload Legal Documents", expanded=True):
        uploaded_files = st.file_uploader(
            "Upload PDF files",
            type=['pdf'],
            accept_multiple_files=True,
            help="Upload legal documents such as contracts, agreements, court cases, etc."
        )
        
        if uploaded_files:
            if st.button("Process Documents", use_container_width=True, type="primary"):
                with st.spinner("Processing documents..."):
                    try:
                        import os
                        api_key = os.getenv("GROQ_API_KEY")
                        
                        if not api_key:
                            st.error("GROQ_API_KEY not found. Please set it in your .env file.")
                        else:
                            all_chunks = []
                            first_legal_doc = None
                            
                            for uploaded_file in uploaded_files:
                                # Check if it's a legal document
                                with st.spinner(f"Analyzing {uploaded_file.name}..."):
                                    classification = is_legal_document(uploaded_file, api_key)
                                
                                # Reset file pointer to beginning after analysis
                                uploaded_file.seek(0)
                                
                                if classification == "yes":
                                    # It's legal, proceed to tokenization
                                    st.info(f"✓ {uploaded_file.name} is a legal document. Processing...")
                                    
                                    # Store first legal document name for session title
                                    if first_legal_doc is None:
                                        first_legal_doc = uploaded_file.name.replace('.pdf', '').replace('.PDF', '')
                                    
                                    chunks = process_document(uploaded_file)
                                    all_chunks.extend(chunks)
                                else:
                                    # Not legal, skip or show error
                                    st.error(f"✗ '{uploaded_file.name}' is not a legal document. Skipping...")
                            
                            if all_chunks:
                                st.session_state.chunks = all_chunks
                                
                                # Create embeddings for all chunks
                                with st.spinner("Creating embeddings..."):
                                    embeddings = create_embeddings(all_chunks)
                                    st.session_state.embeddings = embeddings
                                
                                # Update session title with first document name
                                if first_legal_doc:
                                    from db_manager import PgVectorDB
                                    db = PgVectorDB()
                                    db.update_session_title(st.session_state.current_session_id, first_legal_doc)
                                    db.close()
                                
                                st.success(f"✅ Processed {len(all_chunks)} chunks from legal documents")
                            else:
                                st.warning("No legal documents were found to process.")
                    except Exception as e:
                        st.error(f"Error processing documents: {str(e)}")

    st.divider()

    # Display chat messages
    chat_container = st.container()
    with chat_container:
        for message in st.session_state.messages:
            role = message["role"]
            # Determine display role for chat_message
            display_role = "user" if role == "user" else "assistant"
            
            with st.chat_message(display_role):
                # Show model indicator for groq/ollama
                if role == "groq":
                    st.caption("🌐 Groq Model")
                elif role == "ollama":
                    st.caption("💻 Ollama Model")
                
                st.markdown(message["content"])

    # End Chat button above chat input
    col1, col2 = st.columns([5, 1])
    with col2:
        if st.button("🔴 End Chat", use_container_width=True):
            try:
                from db_manager import PgVectorDB
                
                # Get all messages from Redis
                redis_messages = st.session_state.redis_memory.get_conversation_history(
                    st.session_state.current_session_id
                )
                
                if redis_messages:
                    # Save to PostgreSQL
                    db = PgVectorDB()
                    
                    # Check if already saved
                    existing_count = db.get_message_count(st.session_state.current_session_id)
                    
                    if existing_count > 0:
                        st.warning(f"⚠️ This chat was already saved ({existing_count} messages in database).")
                        db.close()
                    else:
                        count = db.save_redis_messages_to_db(
                            st.session_state.current_session_id, 
                            redis_messages
                        )
                        
                        # Update session activity
                        db.update_session_activity(st.session_state.current_session_id)
                        
                        # Create new session for next chat
                        existing_sessions = db.get_user_sessions(st.session_state.user_id)
                        session_number = len(existing_sessions) + 1
                        new_session_id = db.create_chat_session(
                            st.session_state.user_id, 
                            f"Session {session_number}"
                        )
                        
                        db.close()
                        
                        # Clear Redis conversation
                        st.session_state.redis_memory.clear_conversation(st.session_state.current_session_id)
                        
                        # Update session state
                        st.session_state.current_session_id = new_session_id
                        st.session_state.messages = []
                        st.session_state.chunks = None
                        st.session_state.embeddings = None
                        
                        st.success(f"✅ Chat ended! Saved {count} messages to database. New session started.")
                        st.rerun()
                else:
                    st.info("No messages to save. Start chatting first!")
                    
            except Exception as e:
                st.error(f"Error saving chat: {str(e)}")

    # Chat input
    if prompt := st.chat_input("Chat with the legal docs"):
        # Add user message to chat
        st.session_state.messages.append({"role": "user", "content": prompt})
        
        # Display user message
        with st.chat_message("user"):
            st.markdown(prompt)
        
        # Generate assistant response
        with st.chat_message("assistant"):
            if st.session_state.chunks is None or st.session_state.embeddings is None:
                response = "Please upload and process some legal documents first using the upload section above."
                st.markdown(response)
            elif not st.session_state.use_online_model and not st.session_state.use_offline_model:
                response = "Please select at least one model from the options above."
                st.markdown(response)
            else:
                # Use retriever to find top relevant chunks
                with st.spinner("Searching documents..."):
                    top_results = retrieve_top_chunks(
                        prompt, 
                        st.session_state.chunks, 
                        st.session_state.embeddings, 
                        top_k=5
                    )
                
                # Get conversation history from Redis
                conversation_history = None
                if st.session_state.redis_memory.check_connection():
                    conversation_history = st.session_state.redis_memory.get_formatted_history(
                        st.session_state.current_session_id, 
                        limit=5
                    )
                
                # Check which models to use
                use_both = st.session_state.use_online_model and st.session_state.use_offline_model
                
                if use_both:
                    # Split screen for both models
                    col_online, col_offline = st.columns(2)
                    
                    # Online model response
                    with col_online:
                        st.markdown("### 🌐 Online Model (Groq)")
                        with st.spinner("Generating online response..."):
                            try:
                                import os
                                online_llm = OnlineLLM()
                                online_response = online_llm.generate_response(
                                    prompt, top_results, stream=False, 
                                    conversation_history=conversation_history
                                )
                                st.markdown(online_response)
                            except Exception as e:
                                online_response = f"Error with online model: {str(e)}"
                                st.error(online_response)
                    
                    # Offline model response
                    with col_offline:
                        st.markdown("### 💻 Offline Model (Ollama)")
                        with st.spinner("Generating offline response..."):
                            offline_llm = OfflineLLM()
                            if not offline_llm.check_ollama_status():
                                offline_response = "⚠️ Ollama is not running. Please start Ollama with `ollama serve`"
                                st.error(offline_response)
                            else:
                                offline_response = offline_llm.generate_response(
                                    prompt, top_results, stream=False,
                                    conversation_history=conversation_history
                                )
                                st.markdown(offline_response)
                    
                    response = f"[Online]: {online_response}\n\n[Offline]: {offline_response}"
                    
                elif st.session_state.use_online_model:
                    # Only online model
                    with st.spinner("Generating answer with Online Model..."):
                        try:
                            import os
                            online_llm = OnlineLLM()
                            response = online_llm.generate_response(
                                prompt, top_results, stream=False,
                                conversation_history=conversation_history
                            )
                            st.markdown("### 🌐 Online Model Answer:")
                            st.markdown(response)
                        except Exception as e:
                            response = f"Error with online model: {str(e)}"
                            st.error(response)
                            
                elif st.session_state.use_offline_model:
                    # Only offline model
                    with st.spinner("Generating answer with Offline Model..."):
                        offline_llm = OfflineLLM()
                        if not offline_llm.check_ollama_status():
                            response = "⚠️ Ollama is not running. Please start Ollama with `ollama serve` and ensure the model is pulled."
                            st.error(response)
                        else:
                            response = offline_llm.generate_response(
                                prompt, top_results, stream=False,
                                conversation_history=conversation_history
                            )
                            st.markdown("### 💻 Offline Model Answer:")
                            st.markdown(response)
                
                # Show sources
                st.markdown("---")
                st.markdown("### 📚 Source Documents:")
                
                for i, (chunk, score) in enumerate(top_results, 1):
                    with st.expander(f"📄 Source {i}: {chunk.metadata.get('source', 'Unknown')} (Page {chunk.metadata.get('page', 'N/A')}) - Similarity: {score:.3f}"):
                        st.markdown(chunk.page_content)
        
        # Add assistant response to chat
        st.session_state.messages.append({"role": "assistant", "content": response})
        
        # Save conversation to Redis - save separately for each model
        if st.session_state.redis_memory.check_connection():
            # Save user message
            st.session_state.redis_memory.add_message(
                st.session_state.current_session_id, 
                "user", 
                prompt
            )
            
            # Save model responses with specific roles
            if use_both:
                # Save Groq response
                st.session_state.redis_memory.add_message(
                    st.session_state.current_session_id, 
                    "groq", 
                    online_response
                )
                # Save Ollama response
                st.session_state.redis_memory.add_message(
                    st.session_state.current_session_id, 
                    "ollama", 
                    offline_response
                )
            elif st.session_state.use_online_model:
                st.session_state.redis_memory.add_message(
                    st.session_state.current_session_id, 
                    "groq", 
                    response
                )
            elif st.session_state.use_offline_model:
                st.session_state.redis_memory.add_message(
                    st.session_state.current_session_id, 
                    "ollama", 
                    response
                )