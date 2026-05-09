from __future__ import annotations

from typing import Any, Protocol

from internal_policy_assistant.domain.models import RetrievedChunk


class AnswerGenerator(Protocol):
    def generate_answer(self, question: str, chunks: list[RetrievedChunk]) -> str: ...


class OpenAIAnswerGenerator:
    FALLBACK = "I could not find this in the provided policy documents."

    def __init__(self, api_key: str, base_url: str, model: str) -> None:
        if not api_key:
            raise ValueError("OPENAI_API_KEY is required for OpenAIAnswerGenerator")
        try:
            from openai import OpenAI
        except ImportError as exc:
            raise ImportError(
                "openai package is required. Install with: pip install -e '.[dev]'"
            ) from exc

        self.client: Any = OpenAI(api_key=api_key, base_url=base_url)
        self.model = model

    def generate_answer(self, question: str, chunks: list[RetrievedChunk]) -> str:
        if not chunks:
            return self.FALLBACK

        context_blocks = []
        for index, chunk in enumerate(chunks, start=1):
            file_name = chunk.metadata.get("file_name", "unknown")
            chunk_index = chunk.metadata.get("chunk_index", "?")
            context_blocks.append(
                f"[Source {index}: {file_name}#chunk-{chunk_index}]\n{chunk.text}"
            )

        context = "\n\n".join(context_blocks)
        system_prompt = (
            "You are an Internal Policy Q&A Assistant. "
            "Answer only from the provided policy excerpts. "
            "Do not invent policy details. "
            "If the excerpts are insufficient, reply exactly: "
            "'I could not find this in the provided policy documents.'"
        )
        user_prompt = (
            f"Question:\n{question}\n\n"
            f"Policy excerpts:\n{context}\n\n"
            "Instructions:\n"
            "- Give a concise direct answer.\n"
            "- Use only the policy excerpts.\n"
            "- Do not mention information not supported by the excerpts.\n"
        )

        response = self.client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0,
        )
        return response.choices[0].message.content or self.FALLBACK
