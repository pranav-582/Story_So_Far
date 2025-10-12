# ContractLens - Setup Guide

A comprehensive guide to set up the ContractLens legal document analysis system with RAG (Retrieval-Augmented Generation), PostgreSQL, and pgvector.

---

## 📋 **Table of Contents**

1. [Prerequisites](#prerequisites)
2. [Clone Repository](#1-clone-repository)
3. [PostgreSQL Setup](#2-postgresql-setup)
4. [pgvector Extension](#3-pgvector-extension)
5. [Database Configuration](#4-database-configuration)
6. [Python Environment](#5-python-environment)
7. [Ollama Setup](#6-ollama-setup)
8. [API Keys](#7-api-keys)
9. [Environment Variables](#8-environment-variables)
10. [Run the Application](#9-run-the-application)
11. [Troubleshooting](#troubleshooting)

---

## **Prerequisites**

Before starting, ensure you have:
- Python 3.12 or 3.13 installed
- Git installed
- PostgreSQL 14+ installed
- Internet connection (for downloading models and packages)

---

## **1. Clone Repository**

```bash
git clone https://github.com/pranav-582/ContractLens.git
cd ContractLens
```

---

## **2. PostgreSQL Setup**

### **Install PostgreSQL**

Install PostgreSQL according to your operating system:
- **Windows:** Download from [postgresql.org](https://www.postgresql.org/download/windows/)
- **macOS:** Use Homebrew: `brew install postgresql@16`
- **Linux:** `sudo apt-get install postgresql postgresql-contrib` (Ubuntu/Debian)

### **Verify Installation**

```bash
psql --version
```

### **Start PostgreSQL Service**

- **Windows:** PostgreSQL service starts automatically
- **macOS:** `brew services start postgresql@16`
- **Linux:** `sudo systemctl start postgresql`

---

## **3. pgvector Extension**

pgvector is a PostgreSQL extension for vector similarity search.

### **Install pgvector**

#### **Option A: Using Pre-built Binaries (Recommended)**

**Windows:**
```bash
# Download from: https://github.com/pgvector/pgvector/releases
# Extract and follow installation instructions
```

**macOS:**
```bash
brew install pgvector
```

**Linux (Ubuntu/Debian):**
```bash
sudo apt install postgresql-16-pgvector
```

#### **Option B: Build from Source**

```bash
git clone https://github.com/pgvector/pgvector.git
cd pgvector
make
sudo make install
```

### **Verify pgvector Installation**

Connect to PostgreSQL and check:
```sql
SELECT * FROM pg_available_extensions WHERE name = 'vector';
```

---

## **4. Database Configuration**

### **Step 1: Access PostgreSQL**

```bash
# Connect as postgres superuser
psql -U postgres
```

### **Step 2: Create Database and User**

```sql
-- Create database
CREATE DATABASE "LegalDocs";

-- Create user with password
CREATE USER contractlens_user WITH PASSWORD 'your_secure_password_here';

-- Grant privileges
GRANT ALL PRIVILEGES ON DATABASE "LegalDocs" TO contractlens_user;

-- Connect to the database
\c LegalDocs

-- Enable pgvector extension
CREATE EXTENSION IF NOT EXISTS vector;

-- Enable pgcrypto for encryption
CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- Grant schema permissions
GRANT ALL ON SCHEMA public TO contractlens_user;
GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA public TO contractlens_user;
GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public TO contractlens_user;
```

### **Step 3: Create Tables**

Run the following SQL to create all required tables:

```sql
-- Table 1: User
CREATE TABLE "User" (
    user_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email VARCHAR(255) UNIQUE NOT NULL,
    password VARCHAR(255) NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- Table 2: ChatSession
CREATE TABLE "ChatSession" (
    session_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL,
    title VARCHAR(255) NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    last_active_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    
    CONSTRAINT fk_user
        FOREIGN KEY (user_id)
        REFERENCES "User"(user_id)
        ON DELETE CASCADE
);

-- Table 3: Document
CREATE TABLE "Document" (
    document_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id UUID NOT NULL,
    file_name VARCHAR(255) NOT NULL,
    upload_timestamp TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    status VARCHAR(50) NOT NULL,
    
    CONSTRAINT fk_session
        FOREIGN KEY (session_id)
        REFERENCES "ChatSession"(session_id)
        ON DELETE CASCADE
);

-- Table 4: DocumentChunk
CREATE TABLE "DocumentChunk" (
    chunk_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    document_id UUID NOT NULL,
    chunk_text TEXT NOT NULL,
    embedding VECTOR(768) NOT NULL,
    chunk_index INT NOT NULL,
    metadata JSONB,
    
    CONSTRAINT fk_document
        FOREIGN KEY (document_id)
        REFERENCES "Document"(document_id)
        ON DELETE CASCADE
);

-- Table 5: Message
CREATE TABLE "Message" (
    message_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id UUID NOT NULL,
    role VARCHAR(20) NOT NULL,
    content TEXT NOT NULL,
    "timestamp" TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    retrieved_chunk_ids JSONB,
    
    CONSTRAINT fk_session_msg
        FOREIGN KEY (session_id)
        REFERENCES "ChatSession"(session_id)
        ON DELETE CASCADE
);

-- Create indexes for better performance
CREATE INDEX idx_document_session ON "Document"(session_id);
CREATE INDEX idx_chunk_document ON "DocumentChunk"(document_id);
CREATE INDEX idx_message_session ON "Message"(session_id);

-- Optional: Create HNSW index for faster vector similarity search
-- Uncomment when you have a large dataset (1000+ chunks)
-- CREATE INDEX ON "DocumentChunk" USING HNSW (embedding vector_cosine_ops) WITH (m = 16, ef_construction = 64);
```

### **Step 4: Grant Additional Permissions**

```sql
-- Grant permissions on newly created tables
GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA public TO contractlens_user;
GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public TO contractlens_user;

-- Exit psql
\q
```

---

## **5. Python Environment**

### **Step 1: Create Virtual Environment**

```bash
# Navigate to project directory
cd ContractLens

# Create virtual environment
python -m venv .venv
```

### **Step 2: Activate Virtual Environment**

**Windows (PowerShell):**
```powershell
.venv\Scripts\Activate.ps1
```

**Windows (CMD):**
```cmd
.venv\Scripts\activate.bat
```

**macOS/Linux:**
```bash
source .venv/bin/activate
```

### **Step 3: Install Dependencies**

```bash
pip install --upgrade pip
pip install -r requirements.txt
```

**Verify installation:**
```bash
pip list
```

---

## **6. Ollama Setup**

Ollama is used for offline LLM inference.

### **Step 1: Install Ollama**

**Windows:**
- Download from: https://ollama.ai/download
- Run the installer

**macOS:**
```bash
brew install ollama
```

**Linux:**
```bash
curl -fsSL https://ollama.ai/install.sh | sh
```

### **Step 2: Start Ollama Service**

```bash
ollama serve
```

Keep this terminal running, or run as a background service.

### **Step 3: Pull the qwen3:1.7b Model**

Open a new terminal and run:
```bash
ollama pull qwen3:1.7b
```

**Verify model:**
```bash
ollama list
```

You should see `qwen3:1.7b` in the list.

---

## **7. API Keys**

### **Groq API Key**

1. Visit: https://console.groq.com/
2. Sign up or log in
3. Navigate to "API Keys"
4. Click "Create API Key"
5. Copy the generated key (starts with `gsk_...`)

**Note:** Groq provides free API access with rate limits.

---

## **8. Environment Variables**

### **Create `.env` File**

Create a `.env` file in the project root:

```bash
# Navigate to project root
cd ContractLens

# Create .env file
touch .env  # macOS/Linux
# OR
echo. > .env  # Windows CMD
```

### **Add Configuration**

Open `.env` in your text editor and add:

```env
# Database Configuration
DATABASE_URL=postgresql://contractlens_user:your_secure_password_here@localhost:5432/LegalDocs
DB_HOST=localhost
DB_PORT=5432
DB_NAME=LegalDocs
DB_USER=contractlens_user
DB_PASSWORD=your_secure_password_here

# Encryption Key (generate a random string)
ENCRYPTION_KEY=your-32-character-encryption-key-here-change-this

# Groq API Configuration
GROQ_API_KEY=gsk_your_groq_api_key_here

# Ollama Configuration
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL=qwen3:1.7b
GROQ_MODEL=openai/gpt-oss-20b
```

### **Generate Encryption Key**

Run this Python command to generate a secure encryption key:

```bash
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

Copy the output and paste it as your `ENCRYPTION_KEY`.

### **Important Notes:**
- Replace `your_secure_password_here` with the password you set in PostgreSQL
- Replace `gsk_your_groq_api_key_here` with your actual Groq API key
- **Never commit the `.env` file to version control** (it's already in `.gitignore`)

---

## **9. Run the Application**

### **Step 1: Ensure Services are Running**

Check that these services are active:

1. **PostgreSQL:**
   ```bash
   psql -U postgres -c "SELECT version();"
   ```

2. **Ollama:**
   ```bash
   curl http://localhost:11434/api/version
   ```

### **Step 2: Activate Virtual Environment**

If not already activated:
```bash
# Windows
.venv\Scripts\Activate.ps1

# macOS/Linux
source .venv/bin/activate
```

### **Step 3: Start Streamlit Application**

```bash
streamlit run app.py
```

### **Step 4: Access the Application**

The application will open automatically, or visit:
```
http://localhost:8501
```

---

## **Troubleshooting**

### **Common Issues**

#### **1. PostgreSQL Connection Error**

```
Error: could not connect to server
```

**Solution:**
- Verify PostgreSQL is running
- Check `DATABASE_URL` in `.env`
- Ensure user has correct permissions

```bash
psql -U contractlens_user -d LegalDocs -h localhost
```

#### **2. pgvector Extension Not Found**

```
Error: extension "vector" is not available
```

**Solution:**
- Reinstall pgvector (see section 3)
- Verify installation: `SELECT * FROM pg_available_extensions WHERE name = 'vector';`
- Ensure you ran `CREATE EXTENSION vector;` in the correct database

#### **3. Ollama Not Running**

```
Error: Ollama is not running
```

**Solution:**
- Start Ollama: `ollama serve`
- Verify: `curl http://localhost:11434/api/version`
- Check `OLLAMA_BASE_URL` in `.env`

#### **4. Groq API Error**

```
Error: Invalid API key
```

**Solution:**
- Verify your `GROQ_API_KEY` in `.env`
- Check API key at: https://console.groq.com/keys
- Ensure no extra spaces in the key

#### **5. Import Errors**

```
ModuleNotFoundError: No module named 'xyz'
```

**Solution:**
```bash
# Ensure virtual environment is activated
# Reinstall dependencies
pip install -r requirements.txt
```

#### **6. Permission Denied (PostgreSQL)**

```
ERROR: permission denied for table "User"
```

**Solution:**
```sql
-- Connect as postgres user
psql -U postgres -d LegalDocs

-- Grant all permissions
GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA public TO contractlens_user;
GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public TO contractlens_user;
GRANT USAGE ON SCHEMA public TO contractlens_user;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON TABLES TO contractlens_user;
```

#### **7. Port Already in Use**

```
Error: Address already in use: 8501
```

**Solution:**
```bash
# Find and kill process using port 8501
# Windows
netstat -ano | findstr :8501
taskkill /PID <PID> /F

# macOS/Linux
lsof -ti:8501 | xargs kill -9

# Or run on different port
streamlit run app.py --server.port 8502
```

---

## **Project Structure**

```
ContractLens/
├── app.py                    # Main Streamlit application
├── auth.py                   # Authentication logic
├── db_manager.py             # Database operations
├── docs_analyzer.py          # Document classification
├── embedder.py               # Embedding generation
├── offline_llm.py            # Ollama integration
├── online_llm.py             # Groq integration
├── retriever.py              # Vector similarity search
├── tokenizer.py              # PDF processing and chunking
├── requirements.txt          # Python dependencies
├── .env                      # Environment variables (create this)
├── .gitignore               # Git ignore file
├── README.md                 # Project overview
└── SETUP.md                  # This file
```

---

## **Next Steps**

After successful setup:

1. **Create an Account:**
   - Open the application
   - Click "Sign Up"
   - Enter email and password

2. **Upload Documents:**
   - Click "Upload Legal Documents"
   - Upload PDF files (contracts, agreements, etc.)
   - Click "Process Documents"

3. **Chat with Documents:**
   - Select online or offline model (or both)
   - Ask questions about your documents
   - View source citations

4. **Manage Sessions:**
   - Create new chat sessions
   - Switch between previous chats
   - Delete old sessions

---

## **System Requirements**

### **Minimum:**
- 4 GB RAM
- 2 CPU cores
- 5 GB free disk space

### **Recommended:**
- 8+ GB RAM
- 4+ CPU cores
- 10+ GB free disk space
- SSD for faster performance

---

## **Security Notes**

⚠️ **Important Security Practices:**

1. **Never commit `.env` to version control**
2. **Use strong passwords** for database user
3. **Rotate encryption keys** periodically
4. **Keep API keys secret** and rotate them regularly
5. **Use HTTPS** in production deployments
6. **Backup your database** regularly

---

## **Support**

If you encounter issues not covered in troubleshooting:

1. Check GitHub Issues: https://github.com/pranav-582/ContractLens/issues
2. Review logs in the terminal
3. Verify all services are running
4. Double-check `.env` configuration

---

## **License**

This project is licensed under the MIT License - see the LICENSE file for details.

---

**Congratulations! Your ContractLens setup is complete.** 🎉

For questions or contributions, visit the GitHub repository.
