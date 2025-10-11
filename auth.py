import streamlit as st
from db_manager import PgVectorDB
from typing import Optional


def init_session_state():
    """Initialize session state variables."""
    if 'authenticated' not in st.session_state:
        st.session_state.authenticated = False
    if 'user_id' not in st.session_state:
        st.session_state.user_id = None
    if 'user_email' not in st.session_state:
        st.session_state.user_email = None
    if 'current_session_id' not in st.session_state:
        st.session_state.current_session_id = None


def login_page():
    """Display login/signup page."""
    st.set_page_config(
        page_title="ContractLens - Login",
        page_icon="⚖️",
        layout="centered"
    )
    
    # Custom CSS for login page
    st.markdown("""
        <style>
        .main {
            background-color: #0e1117;
        }
        .stTabs [data-baseweb="tab-list"] {
            gap: 24px;
        }
        .stTabs [data-baseweb="tab"] {
            padding: 10px 20px;
        }
        </style>
    """, unsafe_allow_html=True)
    
    # Header
    st.markdown("<h1 style='text-align: center;'>⚖️ ContractLens</h1>", unsafe_allow_html=True)
    st.markdown("<p style='text-align: center; color: #888;'>Legal Document Analysis Platform</p>", unsafe_allow_html=True)
    st.divider()
    
    # Tabs for Login and Signup
    tab1, tab2 = st.tabs(["🔑 Login", "📝 Sign Up"])
    
    with tab1:
        login_form()
    
    with tab2:
        signup_form()


def login_form():
    """Display login form."""
    st.subheader("Login to Your Account")
    
    with st.form("login_form"):
        email = st.text_input("Email", placeholder="your@email.com")
        password = st.text_input("Password", type="password", placeholder="Enter your password")
        submit = st.form_submit_button("Login", use_container_width=True, type="primary")
        
        if submit:
            if not email or not password:
                st.error("Please fill in all fields")
            else:
                try:
                    db = PgVectorDB()
                    user_id = db.verify_user(email, password)
                    
                    if user_id:
                        # Set session state
                        st.session_state.authenticated = True
                        st.session_state.user_id = user_id
                        st.session_state.user_email = email
                        
                        # Resume last session or create new one if none exists
                        existing_sessions = db.get_user_sessions(user_id)
                        if existing_sessions:
                            # Resume the most recent session
                            st.session_state.current_session_id = str(existing_sessions[0]['session_id'])
                        else:
                            # First time user - create first session
                            session_id = db.create_chat_session(user_id, "Session 1")
                            st.session_state.current_session_id = session_id
                        
                        db.close()
                        st.success("✅ Login successful!")
                        st.rerun()
                    else:
                        st.error("❌ Invalid email or password")
                        db.close()
                except Exception as e:
                    st.error(f"❌ Login error: {str(e)}")


def signup_form():
    """Display signup form."""
    st.subheader("Create New Account")
    
    with st.form("signup_form"):
        email = st.text_input("Email", placeholder="your@email.com")
        password = st.text_input("Password", type="password", placeholder="Choose a strong password")
        confirm_password = st.text_input("Confirm Password", type="password", placeholder="Re-enter password")
        submit = st.form_submit_button("Sign Up", use_container_width=True, type="primary")
        
        if submit:
            if not email or not password or not confirm_password:
                st.error("Please fill in all fields")
            elif password != confirm_password:
                st.error("Passwords do not match")
            elif len(password) < 6:
                st.error("Password must be at least 6 characters long")
            else:
                try:
                    db = PgVectorDB()
                    
                    # Check if user already exists
                    existing_user = db.get_user_by_email(email)
                    if existing_user:
                        st.error("❌ Email already registered. Please login instead.")
                        db.close()
                    else:
                        # Create new user
                        user_id = db.create_user(email, password)
                        
                        # Auto-login after signup
                        st.session_state.authenticated = True
                        st.session_state.user_id = user_id
                        st.session_state.user_email = email
                        
                        # Create first chat session
                        session_id = db.create_chat_session(user_id, "Session 1")
                        st.session_state.current_session_id = session_id
                        
                        db.close()
                        st.success("✅ Account created successfully!")
                        st.rerun()
                except Exception as e:
                    st.error(f"❌ Signup error: {str(e)}")


def logout():
    """Logout user and clear session."""
    st.session_state.authenticated = False
    st.session_state.user_id = None
    st.session_state.user_email = None
    st.session_state.current_session_id = None
    st.session_state.messages = []
    st.session_state.chunks = None
    st.session_state.embeddings = None
    st.rerun()


def require_authentication():
    """Check if user is authenticated, show login page if not."""
    init_session_state()
    
    if not st.session_state.authenticated:
        login_page()
        st.stop()
