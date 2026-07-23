from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

import requests

from ..config import AppConfig


@dataclass(frozen=True)
class LlmResult:
    content: str
    usage: dict[str, Any] = field(default_factory=dict)


class OpenAICompatibleClient:
    def __init__(self, config: AppConfig):
        self.config = config
        self.session = requests.Session()

    def _complete(self, messages: list[dict[str, str]], temperature: float = 0.0) -> LlmResult:
        self.config.require_llm()
        response = self.session.post(
            f"{self.config.llm_base_url}/chat/completions",
            headers={
                "Authorization": f"Bearer {self.config.llm_api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": self.config.llm_model,
                "messages": messages,
                "temperature": temperature,
            },
            timeout=90,
        )
        try:
            response.raise_for_status()
        except requests.HTTPError as exc:
            detail = response.text[:500].strip()
            raise RuntimeError(f"LLM request failed ({response.status_code}): {detail}") from exc
        payload = response.json()
        choices = payload.get("choices") or []
        if not choices:
            raise RuntimeError("LLM response did not include a completion")
        content = choices[0].get("message", {}).get("content", "")
        return LlmResult(str(content).strip(), dict(payload.get("usage") or {}))

    @staticmethod
    def _clean_sql(text: str) -> str:
        text = re.sub(r"<think>.*?</think>", "", text, flags=re.I | re.S).strip()
        fenced = re.search(r"```(?:sql)?\s*(.*?)```", text, flags=re.I | re.S)
        if fenced:
            text = fenced.group(1).strip()
        start = re.search(r"\b(?:WITH|SELECT)\b", text, flags=re.I)
        if start:
            text = text[start.start() :]
        return text.strip().removesuffix(";").strip()

    def generate_sql(
        self,
        question: str,
        schema_context: str,
        retrieved_context: str,
        entities: str,
        validation_errors: list[str] | None = None,
        previous_sql: str = "",
    ) -> LlmResult:
        repair = ""
        if validation_errors:
            repair = (
                "\nA previous attempt was rejected. Return a corrected query.\n"
                f"Previous SQL:\n{previous_sql}\n"
                f"Validation errors:\n- " + "\n- ".join(validation_errors)
            )
        prompt = f"""
Question: {question}
Detected entities: {entities}

Database schema:
{schema_context}

Relevant domain context:
{retrieved_context or 'No additional context was retrieved.'}
{repair}
""".strip()
        result = self._complete(
            [
                {
                    "role": "system",
                    "content": (
                        "You generate PostgreSQL for the MovieLens analytics schema. "
                        "Return only one read-only SELECT or WITH query, with no Markdown, "
                        "comments, semicolon, mutation, or explanation. Use only columns and "
                        "tables in the supplied schema. Prefer explicit joins and guard "
                        "division with NULLIF where needed."
                    ),
                },
                {"role": "user", "content": prompt},
            ]
        )
        return LlmResult(self._clean_sql(result.content), result.usage)

    def summarize(
        self, question: str, sql: str, columns: list[str], rows: list[list[Any]]
    ) -> LlmResult:
        sample = [dict(zip(columns, row)) for row in rows[:20]]
        result = self._complete(
            [
                {
                    "role": "system",
                    "content": (
                        "Summarize SQL results accurately in one or two concise sentences. "
                        "Do not invent values and mention when the result set is empty."
                    ),
                },
                {
                    "role": "user",
                    "content": (
                        f"Question: {question}\nSQL: {sql}\n"
                        f"Columns: {columns}\nRows (up to 20): {sample}"
                    ),
                },
            ],
            temperature=0.1,
        )
        return result
