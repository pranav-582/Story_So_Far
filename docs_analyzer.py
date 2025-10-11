import os
from groq import Groq
from PyPDF2 import PdfReader
import tempfile
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()


def extract_first_n_words(uploaded_file, n_words: int = 1000) -> str:
    """
    Extract the first N words from an uploaded PDF file.
    
    Args:
        uploaded_file: Streamlit UploadedFile object containing the PDF
        n_words: Number of words to extract (default: 1000)
        
    Returns:
        String containing the first N words from the PDF
    """
    # Create temporary file
    temp_file = tempfile.NamedTemporaryFile("wb", suffix=".pdf", delete=False)
    temp_file.write(uploaded_file.read())
    temp_file.close()
    
    try:
        # Read PDF
        reader = PdfReader(temp_file.name)
        text = ""
        
        # Extract text from pages until we have enough words
        for page in reader.pages:
            page_text = page.extract_text() or ""
            text += page_text + " "
            
            # Check if we have enough words
            word_count = len(text.split())
            if word_count >= n_words:
                break
        
        # Get only first n_words
        words = text.split()[:n_words]
        return " ".join(words)
    
    finally:
        # Clean up temp file
        os.unlink(temp_file.name)

def is_legal_document(uploaded_file, groq_api_key: str) -> str:
    """
    Check if an uploaded PDF is a legal document.
    
    Args:
        uploaded_file: Streamlit UploadedFile object
        groq_api_key: Groq API key
        
    Returns:
        "yes" or "no"
    """
    # Extract first 1000 words
    text_sample = extract_first_n_words(uploaded_file, n_words=1000)
    
    # Analyze with LLM
    client = Groq(api_key=groq_api_key)
    
    prompt = f"""Analyze this text and determine if it is a legal document.

Legal documents include: contracts, agreements, court cases, legal opinions, statutes, regulations, terms of service, NDAs, leases, employment contracts.

Text:
{text_sample[:1000]}

Answer only "yes" or "no":"""

    chat_completion = client.chat.completions.create(
        messages=[
            {
                "role": "system",
                "content": "You are a classifier. Respond ONLY with 'yes' or 'no'. No explanations."
            },
            {
                "role": "user",
                "content": prompt,
            }
        ],
        model="llama-3.3-70b-versatile",
        temperature=0,
        max_tokens=3,
    )
    
    response = chat_completion.choices[0].message.content.strip().lower()
    
    classification = None
    if "yes" in response:
        classification = "yes"
    elif "no" in response:
        classification = "no"
    return classification