"""
Configuration: environment variables, LLM setup.
"""
import os
from dotenv import load_dotenv

load_dotenv()

# Database
DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://user:password@localhost/hcp_crm")

# LLM (Groq)
LLM_MODEL = "llama-3.1-8b-instant"
LLM_API_KEY = os.getenv("GROQ_API_KEY", "")

# Server
HOST = os.getenv("HOST", "0.0.0.0")
PORT = int(os.getenv("PORT", 8000))

# Compliance rules (tunable thresholds)
COMPLIANCE_RULES = {
    "max_samples_per_interaction": 5,
    "flagged_keywords": ["off-label", "experimental", "unapproved"],
}
