import os
from dotenv import load_dotenv
from google import genai

from invoiceflow.gemini_extractor import GeminiExtractor
from invoiceflow.document_service import extract_document


load_dotenv()



document = """
Invoice: INV-001
Customer: Acme
Subtotal: $1200.00
Tax: $180.25
Total: $1380.25
Payment status: PAID
"""
with genai.Client(api_key=os.environ["GEMINI_API_KEY"]) as client:
    extractor = GeminiExtractor(client, model=os.environ["GEMINI_MODEL"])
    extracted = extract_document(document, extractor)





