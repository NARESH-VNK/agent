"""Async OpenAI LLM service integration using langchain-openai."""

import json
from typing import TypeVar

from langchain_core.exceptions import OutputParserException
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI
from pydantic import BaseModel, ValidationError

from src.config import settings
from src.core.exceptions import ConfigurationError

TModel = TypeVar("TModel", bound=BaseModel)


class AsyncOpenAIService:
    """Wraps async ChatOpenAI calls with structured Pydantic output support."""

    def __init__(
        self,
        *,
        api_key: str | None = None,
        model: str | None = None,
        temperature: float | None = None,
        timeout: float | None = None,
        max_retries: int | None = None,
    ) -> None:
        self._api_key = api_key
        self._model = model
        self._temperature = temperature
        self._timeout = timeout
        self._max_retries = max_retries
        self._chat_model: ChatOpenAI | None = None

    def _resolved_api_key(self) -> str:
        raw = self._api_key if self._api_key is not None else settings.OPENAI_API_KEY
        return (raw or "").strip()

    @property
    def is_configured(self) -> bool:
        """Return True when OPENAI_API_KEY is available."""
        return bool(self._resolved_api_key())

    def get_chat_model(self) -> ChatOpenAI:
        """Lazily initialize async ChatOpenAI model from src/.env settings."""
        api_key = self._resolved_api_key()
        if not api_key:
            raise ConfigurationError(
                "OPENAI_API_KEY is not configured in src/.env. Add your OpenAI API key before running AI analysis."
            )
        if self._chat_model is None:
            self._chat_model = ChatOpenAI(
                api_key=api_key,
                model=self._model or settings.OPENAI_MODEL,
                temperature=self._temperature if self._temperature is not None else settings.OPENAI_TEMPERATURE,
                timeout=self._timeout if self._timeout is not None else settings.OPENAI_TIMEOUT_SECONDS,
                max_retries=self._max_retries if self._max_retries is not None else settings.OPENAI_MAX_RETRIES,
            )
        return self._chat_model

    async def structured_invoke(
        self,
        schema: type[TModel],
        *,
        system_prompt: str,
        user_prompt: str,
    ) -> TModel:
        """Invoke async OpenAI and parse response into the given Pydantic model."""
        model = self.get_chat_model()
        runnable = model.with_structured_output(schema, method="function_calling")
        messages = [
            SystemMessage(content=system_prompt),
            HumanMessage(content=user_prompt),
        ]
        try:
            result = await runnable.ainvoke(messages)
            if isinstance(result, schema):
                return result
            return schema.model_validate(result)
        except (ValidationError, OutputParserException):
            # Fallback to JSON mode if tool-call arguments fail validation
            json_model = model.bind(response_format={"type": "json_object"})
            fallback_prompt = (
                f"{system_prompt}\n\n"
                "Respond ONLY with a single valid JSON object matching this JSON schema "
                "(use [] for empty arrays, never empty strings):\n"
                f"{json.dumps(schema.model_json_schema())}"
            )
            raw_msg = await json_model.ainvoke(
                [
                    SystemMessage(content=fallback_prompt),
                    HumanMessage(content=user_prompt),
                ]
            )
            return schema.model_validate_json(str(raw_msg.content))


llm_service = AsyncOpenAIService()
