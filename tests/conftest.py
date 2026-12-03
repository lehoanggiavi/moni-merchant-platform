"""Test luôn chạy offline: không nạp key từ .env, không gọi LLM thật.

Hàm đọc .env của backend chỉ đặt biến chưa có trong môi trường, nên đặt sẵn các biến key bằng chuỗi rỗng
ở đây là đủ để .env không ghi đè. Test nào cần Gemini thì tự đặt key giả và giả lập HTTP.
"""
import os

os.environ["MONI_SKIP_DOTENV"] = "1"
for _key in ("GEMINI_API_KEY", "GOOGLE_API_KEY", "DASHSCOPE_API_KEY", "QWEN_API_KEY", "OPENAI_API_KEY", "NVIDIA_API_KEY"):
    os.environ[_key] = ""
