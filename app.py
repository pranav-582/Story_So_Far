import streamlit as st
from tokenizer import process_document
from embedder import create_embeddings
from retriever import retrieve_top_chunks
from docs_analyzer import is_legal_document
from auth import require_authentication, logout
from offline_llm import OfflineLLM
from online_llm import OnlineLLM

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
        
        # Clear current chat and switch to new session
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
                            
                            # Get document chunks and embeddings from database
                            chunks, embeddings = db.get_session_document_chunks(session_id)
                            
                            db.close()
                            
                            # Update session state
                            st.session_state.current_session_id = session_id
                            st.session_state.messages = [
                                {"role": msg['role'], "content": msg['content']} 
                                for msg in messages
                            ]
                            st.session_state.chunks = chunks if chunks else None
                            st.session_state.embeddings = embeddings if embeddings else None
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
                        from db_manager import PgVectorDB
                        
                        api_key = os.getenv("GROQ_API_KEY")
                        
                        if not api_key:
                            st.error("GROQ_API_KEY not found. Please set it in your .env file.")
                        else:
                            db = PgVectorDB()
                            first_legal_doc = None
                            processed_count = 0
                            
                            for uploaded_file in uploaded_files:
                                # Check if it's a legal document
                                with st.spinner(f"Analyzing {uploaded_file.name}..."):
                                    classification = is_legal_document(uploaded_file, api_key)
                                
                                # Reset file pointer to beginning after analysis
                                uploaded_file.seek(0)
                                
                                if classification != "yes":
                                    st.error(f"✗ '{uploaded_file.name}' is not a legal document. Skipping...")
                                    continue
                                
                                # It's legal, proceed to processing
                                st.info(f"✓ {uploaded_file.name} is a legal document. Processing...")
                                
                                # Store first legal document name for session title
                                if first_legal_doc is None:
                                    first_legal_doc = uploaded_file.name.replace('.pdf', '').replace('.PDF', '')
                                
                                # Tokenize document
                                with st.spinner(f"Tokenizing {uploaded_file.name}..."):
                                    chunks = process_document(uploaded_file)
                                
                                if not chunks or len(chunks) < 2:
                                    st.warning(f"⚠️ {uploaded_file.name} has too few chunks. Skipping...")
                                    continue
                                
                                # Check for duplicates using first 2 chunks
                                first_two_texts = [chunks[0].page_content, chunks[1].page_content]
                                
                                # FIRST: Check if already uploaded in THIS session
                                is_duplicate_in_session = db.find_duplicate_in_session(
                                    st.session_state.current_session_id,
                                    first_two_texts
                                )
                                
                                if is_duplicate_in_session:
                                    # Already in this session - skip completely
                                    st.warning(f"⚠️ {uploaded_file.name} is already uploaded in this session. Skipping...")
                                    continue
                                
                                # SECOND: Check if exists in OTHER sessions (for this user)
                                duplicate_doc_id = db.find_duplicate_document(
                                    st.session_state.user_id, 
                                    first_two_texts
                                )
                                
                                if duplicate_doc_id:
                                    # Duplicate found in another session - reuse chunks
                                    st.info(f"📋 Duplicate detected! Reusing existing document...")
                                    new_doc_id = db.link_document_to_session(
                                        duplicate_doc_id,
                                        st.session_state.current_session_id,
                                        uploaded_file.name
                                    )
                                    st.success(f"✅ Linked duplicate document: {uploaded_file.name}")
                                else:
                                    # New document - create embeddings and store
                                    with st.spinner(f"Creating embeddings for {uploaded_file.name}..."):
                                        embeddings = create_embeddings(chunks)
                                    
                                    with st.spinner(f"Saving to database..."):
                                        doc_id = db.create_document_with_chunks(
                                            st.session_state.current_session_id,
                                            uploaded_file.name,
                                            chunks,
                                            embeddings,
                                            status="EMBEDDED"
                                        )
                                    st.success(f"✅ Stored new document: {uploaded_file.name}")
                                
                                processed_count += 1
                            
                            # Update session title with first document name
                            if first_legal_doc:
                                db.update_session_title(st.session_state.current_session_id, first_legal_doc)
                            
                            # Load all chunks and embeddings for current session into memory
                            if processed_count > 0:
                                with st.spinner("Loading documents into session..."):
                                    chunks, embeddings = db.get_session_document_chunks(
                                        st.session_state.current_session_id
                                    )
                                    st.session_state.chunks = chunks
                                    st.session_state.embeddings = embeddings
                                
                                st.success(f"🎉 Processed {processed_count} document(s) with {len(chunks)} total chunks!")
                            else:
                                st.warning("No legal documents were successfully processed.")
                            
                            db.close()
                            
                    except Exception as e:
                        st.error(f"Error processing documents: {str(e)}")
                        import traceback
                        st.error(traceback.format_exc())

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



    # Chat input
    if prompt := st.chat_input("Chat with the legal docs"):
        # Add user message to chat
        st.session_state.messages.append({"role": "user", "content": prompt})
        
        # Save user message to database immediately
        try:
            from db_manager import PgVectorDB
            db = PgVectorDB()
            db.insert_message(
                session_id=st.session_state.current_session_id,
                role="user",
                content=prompt,
                retrieved_chunk_ids=None
            )
            db.update_session_activity(st.session_state.current_session_id)
            db.close()
        except Exception as e:
            st.error(f"Error saving user message: {str(e)}")
        
        # Display user message
        with st.chat_message("user"):
            st.markdown(prompt)
        
        # Generate assistant response
        with st.chat_message("assistant"):
            # Check if documents exist (either in session state or database)
            has_documents = False
            if st.session_state.chunks is not None and len(st.session_state.chunks) > 0:
                has_documents = True
            else:
                # Try loading from database if not in session state
                try:
                    from db_manager import PgVectorDB
                    db = PgVectorDB()
                    chunks, embeddings = db.get_session_document_chunks(st.session_state.current_session_id)
                    db.close()
                    if chunks and len(chunks) > 0:
                        st.session_state.chunks = chunks
                        st.session_state.embeddings = embeddings
                        has_documents = True
                except:
                    pass
            
            if not has_documents:
                response = "📄 Please upload document first to get legal insights."
                st.markdown(response)
                
                # Add to session messages and save to database
                st.session_state.messages.append({"role": "assistant", "content": response})
                try:
                    from db_manager import PgVectorDB
                    db = PgVectorDB()
                    db.insert_message(
                        session_id=st.session_state.current_session_id,
                        role="assistant",
                        content=response,
                        retrieved_chunk_ids=None
                    )
                    db.update_session_activity(st.session_state.current_session_id)
                    db.close()
                except Exception as e:
                    st.error(f"Error saving message: {str(e)}")
                    
            elif not st.session_state.use_online_model and not st.session_state.use_offline_model:
                response = "Please select at least one model from the options above."
                st.markdown(response)
                
                # Add to session messages and save to database
                st.session_state.messages.append({"role": "assistant", "content": response})
                try:
                    from db_manager import PgVectorDB
                    db = PgVectorDB()
                    db.insert_message(
                        session_id=st.session_state.current_session_id,
                        role="assistant",
                        content=response,
                        retrieved_chunk_ids=None
                    )
                    db.update_session_activity(st.session_state.current_session_id)
                    db.close()
                except Exception as e:
                    st.error(f"Error saving message: {str(e)}")
            else:
                # Use retriever to find top relevant chunks from database
                with st.spinner("Searching documents..."):
                    top_results = retrieve_top_chunks(
                        prompt, 
                        st.session_state.current_session_id, 
                        top_k=5
                    )
                
                # Get conversation history from Database
                conversation_history = None
                try:
                    from db_manager import PgVectorDB
                    db = PgVectorDB()
                    conversation_history = db.get_formatted_conversation_history(
                        st.session_state.current_session_id, 
                        limit=5
                    )
                    db.close()
                except Exception as e:
                    # If error loading history, continue without it
                    pass
                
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
        
        # Add assistant response to chat (only if response is defined)
        if 'response' in locals():
            st.session_state.messages.append({"role": "assistant", "content": response})
            
            # Save assistant message(s) to database immediately (only for LLM responses)
            if has_documents and (st.session_state.use_online_model or st.session_state.use_offline_model):
                try:
                    from db_manager import PgVectorDB
                    db = PgVectorDB()
                    
                    # Save model responses with specific roles to DB
                    if use_both:
                        # Save Groq response
                        db.insert_message(
                            session_id=st.session_state.current_session_id,
                            role="groq",
                            content=online_response,
                            retrieved_chunk_ids=None
                        )
                        # Save Ollama response
                        db.insert_message(
                            session_id=st.session_state.current_session_id,
                            role="ollama",
                            content=offline_response,
                            retrieved_chunk_ids=None
                        )
                    elif st.session_state.use_online_model:
                        db.insert_message(
                            session_id=st.session_state.current_session_id,
                            role="groq",
                            content=response,
                            retrieved_chunk_ids=None
                        )
                    elif st.session_state.use_offline_model:
                        db.insert_message(
                            session_id=st.session_state.current_session_id,
                            role="ollama",
                            content=response,
                            retrieved_chunk_ids=None
                        )
                    
                    db.update_session_activity(st.session_state.current_session_id)
                    db.close()
                except Exception as e:
                    st.error(f"Error saving assistant message: {str(e)}")