import base64

from app.ai.base import AIFile, AIResult, T
from app.ai.prompts import PromptTemplate


def _block(file: AIFile) -> dict:
    kind = "document" if file.media_type == "application/pdf" else "image"
    data = base64.b64encode(file.data).decode()
    return {"type": kind, "source": {"type": "base64", "media_type": file.media_type, "data": data}}


class AnthropicAdapter:
    """Live Claude API behind the common interface. The model name comes from config."""

    def __init__(self, api_key: str, model: str, max_tokens: int, client=None):
        if client is None:
            if not api_key:
                raise ValueError("ANTHROPIC_API_KEY is empty; set it in .env or use AI_PROVIDER=mock")
            import anthropic

            client = anthropic.Anthropic(api_key=api_key)
        self.client = client
        self.model = model
        self.max_tokens = max_tokens

    def extract(
        self,
        prompt: PromptTemplate,
        variables: dict[str, str],
        schema: type[T],
        files: tuple[AIFile, ...] = (),
    ) -> AIResult[T]:
        text = prompt.render(variables)
        # Files come before the text: the model reads them better that way.
        content = [*map(_block, files), {"type": "text", "text": text}] if files else text
        response = self.client.messages.parse(
            model=self.model,
            max_tokens=self.max_tokens,
            messages=[{"role": "user", "content": content}],
            output_format=schema,
        )
        # Anything but a normal end (max_tokens, refusal, schema_enforcement_failed) is not a usable answer.
        parsed = response.parsed_output
        if parsed is None or response.stop_reason != "end_turn":
            raise ValueError(f"model returned no usable answer (stop_reason={response.stop_reason})")
        return AIResult(
            parsed=parsed,
            model=self.model,
            prompt_id=prompt.id,
            prompt_version=prompt.version,
            input_tokens=response.usage.input_tokens,
            output_tokens=response.usage.output_tokens,
        )
