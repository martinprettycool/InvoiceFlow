import os
from dotenv import load_dotenv
from google import genai

load_dotenv()

api_key = os.environ["GEMINI_API_KEY"]
model = os.environ["GEMINI_MODEL"]

with genai.Client(api_key=api_key) as client:
    response = client.models.generate_content(model=model, contents="What is 5 + 3? Answer only with the number.")
    print(response.text)