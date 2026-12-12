import os
from dotenv import load_dotenv
from pathlib import Path
from pydantic import SecretStr
from langchain_openai import ChatOpenAI

load_dotenv(override=False)

DEEPSEEK_BASE_URL = "https://api.deepseek.com/v1"

DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY")
SERPER_API_KEY = os.getenv("SERPER_API_KEY")

if not DEEPSEEK_API_KEY:
    raise ValueError("Set the DEEPSEEK_API_KEY environment variable.")

if not SERPER_API_KEY:
    raise ValueError("Set the SERPER_API_KEY environment variable.")

llm = ChatOpenAI(
    model="deepseek-flash",
    base_url=DEEPSEEK_BASE_URL,
    api_key=SecretStr(DEEPSEEK_API_KEY),
)

REPORTS_DIR = Path.cwd() / "reports"

REPORTS_DIR.mkdir(parents=True, exist_ok=True)


try:
    MAX_REVISIONS = int(os.getenv("MAX_REVISIONS", "1"))
    if MAX_REVISIONS < 1:
        MAX_REVISIONS = 2
except ValueError:
    MAX_REVISIONS = 2
