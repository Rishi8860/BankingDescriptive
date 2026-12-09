from __future__ import annotations

from langchain_google_genai import ChatGoogleGenerativeAI


class GeminiClientFactory:
    def __init__(self, api_key: str, model: str):
        self.api_key = api_key
        self.model = model

    def create(self, *, temperature: float = 0.2, max_tokens: int = 8192, json_output: bool = True) -> ChatGoogleGenerativeAI:
        options = {
            "model": self.model,
            "api_key": self.api_key,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "retries": 2,
            "request_timeout": 120,
        }
        if json_output:
            options["response_mime_type"] = "application/json"
        return ChatGoogleGenerativeAI(**options)
