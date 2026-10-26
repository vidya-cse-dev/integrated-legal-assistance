import os
from dotenv import load_dotenv
from groq import Groq

# Load environment variables from backend/.env
load_dotenv()

api_key = os.getenv("GROQ_API_KEY")

if not api_key:
    raise ValueError(
        "GROQ_API_KEY not found. Please check your backend/.env file."
    )

# Initialize Groq client
client = Groq(api_key=api_key)

# Send a legal question to the LLM
response = client.chat.completions.create(
    model="openai/gpt-oss-120b",
    messages=[
        {
            "role": "system",
            "content": (
                "You are an AI assistant for a legal assistance platform in India. "
                "Provide clear, general legal information. Do not invent laws, "
                "legal provisions, or case citations. Distinguish general "
                "information from facts that require verification."
            ),
        },
        {
            "role": "user",
            "content": (
                "Explain the purpose of a legal notice in India "
                "in three simple sentences."
            ),
        },
    ],
    temperature=0.2,
)

# Display the response
print("\n--- Groq Legal Assistant Response ---\n")
print(response.choices[0].message.content)