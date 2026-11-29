"""Test luôn chạy offline: không nạp .env, không gọi LLM thật."""
import os

os.environ["MONI_SKIP_DOTENV"] = "1"
os.environ["SONO_LLM_PROVIDER"] = "rules"
