"""Asks the model for a reply. This file can't reach the board."""

from dataclasses import dataclass

from openai import OpenAI, OpenAIError

from harness import config


class ModelError(Exception):
    """llama-server had a problem. This is not the model's mistake."""


@dataclass
class Reply:
    text: str
    finish_reason: str | None = None      # "length" means the reply was cut off
    prompt_tokens: int | None = None
    completion_tokens: int | None = None


class Model:
    def __init__(self, seed: int = config.DEFAULT_SEED):
        self.seed = seed
        self._client = OpenAI(
            base_url=config.MODEL_URL,
            api_key="not-needed",  # openai requires a value, but llama-server ignores it
            timeout=config.MODEL_TIMEOUT,
            max_retries=0,         # show problems instead of hiding them with retries
        )
        # Ask which model is loaded, so the run log records what was really used.
        # This also confirms that the server is on before a run starts.
        self._model_id, self.context_size = self._loaded_model()
        # llama-server may use the full file path as the model's ID. Keep only the
        # file name, so run logs don't include your username.
        self.name = self._model_id.split("/")[-1]

    def _loaded_model(self) -> tuple[str, int | None]:
        """Return the model's ID and its context size, if the server reports it."""
        try:
            models = self._client.models.list().data
        except OpenAIError as e:
            raise ModelError(f"Can't reach llama-server at {config.MODEL_URL}: {e}") from e
        if not models:
            raise ModelError(f"llama-server at {config.MODEL_URL} has no model loaded.")
        # "meta" is extra information that only llama-server sends.
        return models[0].id, (getattr(models[0], "meta", None) or {}).get("n_ctx")

    def ask(self, messages: list[dict]) -> Reply:
        """Send the whole conversation and return the model's next message."""
        try:
            response = self._client.chat.completions.create(
                model=self._model_id,
                messages=messages,
                temperature=config.TEMPERATURE,
                seed=self.seed,
                max_tokens=config.MAX_TOKENS,
            )
        except OpenAIError as e:
            raise ModelError(f"llama-server request failed: {e}") from e
        if not response.choices:
            raise ModelError("llama-server sent back no reply.")

        choice, usage = response.choices[0], response.usage
        return Reply(
            text=choice.message.content or "",
            finish_reason=choice.finish_reason,
            prompt_tokens=usage.prompt_tokens if usage else None,
            completion_tokens=usage.completion_tokens if usage else None,
        )
