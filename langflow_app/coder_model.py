"""Coder Model: a Langflow component that lets the Agent use tools with 7B.

7B writes its tool requests as JSON in normal text, but the Agent looks for them in
tool_calls. Coder Model checks each request, then puts it in tool_calls. If a
request isn't valid, it tells 7B what's wrong and asks again.

It never runs a tool and can't use the board. The MCP server does that.

Langflow saves its own copy of this file, so everything must stay in this one file.
After changing it, update the component in Langflow too.
"""

import inspect
import json
import math
from typing import Any
from uuid import uuid4

from jsonschema import Draft202012Validator
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, SystemMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.utils.function_calling import convert_to_openai_tool
from lfx.custom import Component
from lfx.field_typing import LanguageModel
from lfx.io import FloatInput, IntInput, Output, StrInput
from openai import OpenAI, OpenAIError
from pydantic import Field

HOW_TO_ASK = (
    "To use a tool, reply with exactly one request in this JSON format and nothing else:\n"
    '{"name": "tool_name", "arguments": {"input_name": "value"}}'
)
ONLY_ONE = "Send exactly one request."
TIMEOUT = 120  # seconds to wait for one reply, the same as Version 1


class RequestError(Exception):
    """7B's reply can't be used. 7B sees this message."""


class ServerError(Exception):
    """llama-server had a problem. This is not 7B's mistake."""


# --- Checking 7B's reply ---

def looks_like_request(reply: str) -> bool:
    text = reply.strip()
    return text.startswith(("{", "[")) or "```json" in text.lower() or '"arguments"' in text


def read_request(reply: str, tools: list[dict]) -> tuple[str, dict]:
    """Return the tool name and inputs. Raise RequestError if anything is wrong.

    This never guesses what 7B meant and never fixes its JSON.
    """
    if not looks_like_request(reply):
        raise RequestError("There's no tool request in your reply.")
    request = load_json(find_json(reply))
    if isinstance(request, list):
        raise RequestError(f"{ONLY_ONE} Don't use a list.")
    if set(request) != {"name", "arguments"}:
        raise RequestError('The request must have "name" and "arguments", and nothing else.')

    name, arguments = request["name"], request["arguments"]
    inputs = {tool["name"]: tool["parameters"] for tool in tools}
    if not isinstance(name, str) or name not in inputs:
        raise RequestError(f"That tool doesn't exist. Available tools: {', '.join(inputs)}.")
    if not isinstance(arguments, dict):
        raise RequestError('"arguments" must be a JSON object.')
    check_inputs(arguments, inputs[name])
    return name, arguments


def find_json(reply: str) -> str:
    """Return the JSON from a plain reply, or from a reply with one json block."""
    lines = reply.strip().split("\n")
    fences = [i for i, line in enumerate(lines) if line.strip().startswith("```")]
    if fences:
        start, end = fences[0], fences[-1]
        if (len(fences) != 2 or lines[start].strip().lower() != "```json"
                or lines[end].strip() != "```"):
            raise RequestError("Use plain JSON or exactly one complete json block.")
        if looks_like_request("\n".join(lines[:start] + lines[end + 1:])):
            raise RequestError(ONLY_ONE)
        return "\n".join(lines[start + 1:end]).strip()

    text = "\n".join(lines)
    if not text.startswith(("{", "[")):
        raise RequestError("Don't put text before the JSON.")
    return text


def load_json(text: str) -> dict | list:
    if not text.startswith(("{", "[")):
        raise RequestError("The request must be a JSON object.")
    # strict=False allows real line breaks inside text, such as code.
    decoder = json.JSONDecoder(strict=False, object_pairs_hook=no_repeated_names,
                               parse_float=normal_number, parse_constant=normal_number)
    try:
        value, end = decoder.raw_decode(text)
    except json.JSONDecodeError as e:
        raise RequestError(
            f"The JSON isn't valid: {e.msg} (line {e.lineno}, column {e.colno}).") from e
    except (ValueError, RecursionError) as e:  # such as a number that's far too long
        raise RequestError("The JSON isn't valid.") from e

    extra = text[end:].strip()
    if extra:
        raise RequestError(ONLY_ONE if looks_like_request(extra)
                           else "Don't put text after the JSON.")
    return value


def no_repeated_names(pairs: list[tuple[str, Any]]) -> dict:
    # Python would keep only the last value, which might not be the one 7B meant.
    result = dict(pairs)
    if len(result) != len(pairs):
        raise RequestError("The JSON uses the same name more than once.")
    return result


def normal_number(text: str) -> float:
    number = float(text)
    if not math.isfinite(number):  # NaN, Infinity, or a number that's too big
        raise RequestError("The JSON has a number that can't be used.")
    return number


def check_inputs(arguments: dict, schema: dict) -> None:
    """Check the inputs against the tool's own rules. Extra inputs aren't allowed."""
    allowed = schema.get("properties", {})
    if unknown := [name for name in arguments if name not in allowed]:
        raise RequestError(f"Unknown input: {', '.join(unknown)[:100]}. "
                           f"Allowed inputs: {', '.join(allowed) or 'none'}.")
    if missing := [name for name in schema.get("required", []) if name not in arguments]:
        raise RequestError(f"Missing input: {', '.join(missing)}.")
    for error in Draft202012Validator(schema).iter_errors(arguments):
        # The full message could repeat a whole program, so only name the input.
        name = error.path[0] if error.path else "arguments"
        rule = (f"must be this type: {error.validator_value}" if error.validator == "type"
                else "has a value that isn't allowed")
        raise RequestError(f'"{name}" {rule}.')


# --- Writing the conversation for 7B ---

def describe_tool(tool: Any) -> dict:
    """Return a tool's name, description, and inputs."""
    details = convert_to_openai_tool(tool)["function"]
    return {
        "name": details["name"],
        "description": inspect.cleandoc(details.get("description", "")),
        "parameters": details.get("parameters") or {"type": "object", "properties": {}},
    }


def write_conversation(messages: list, tools: list[dict]) -> list[dict]:
    """Turn the Agent's messages into normal text that 7B can read.

    Earlier requests use the same JSON format that 7B must use, so they're also
    examples of the right format.
    """
    system = [str(m.text) for m in messages if isinstance(m, SystemMessage)]
    if tools:
        tool_list = "\n".join(json.dumps(tool, ensure_ascii=False) for tool in tools)
        system.append(f"Tools:\n{tool_list}\n\n{HOW_TO_ASK}")
    system = [text for text in system if text.strip()]
    chat = [{"role": "system", "content": "\n\n".join(system)}] if system else []

    for message in messages:
        text = str(message.text)
        if isinstance(message, SystemMessage):
            continue
        if isinstance(message, ToolMessage):
            kind = "Error" if message.status == "error" else "Result"
            chat.append({"role": "user", "content": f"{kind} from {message.name}:\n{text}"})
        elif isinstance(message, AIMessage):
            for call in message.tool_calls:
                text = json.dumps({"name": call["name"], "arguments": call["args"]},
                                  ensure_ascii=False)
            chat.append({"role": "assistant", "content": text})
        else:
            chat.append({"role": "user", "content": text})
    return chat


# --- The model the Agent uses ---

class CoderChat(BaseChatModel):
    server_url: str
    model_name: str
    temperature: float
    seed: int
    max_tokens: int
    max_tries: int = Field(ge=1)
    tools: list[dict] = Field(default_factory=list)

    @property
    def _llm_type(self) -> str:
        return "coder-model"

    def bind_tools(self, tools, *, tool_choice=None, **kwargs):
        """The Agent calls this to share its tools. Return a copy that can use them."""
        if tool_choice not in (None, "auto"):
            raise NotImplementedError("Coder Model can't be forced to use a tool.")
        return self.model_copy(update={"tools": [describe_tool(tool) for tool in tools]})

    def _generate(self, messages, stop=None, run_manager=None, **kwargs) -> ChatResult:
        """Return 7B's next tool request, or its normal reply after it has used a tool."""
        chat = write_conversation(messages, self.tools)
        used_a_tool = any(isinstance(message, ToolMessage) for message in messages)
        problem = ""

        with OpenAI(base_url=self.server_url, api_key="not-needed",
                    timeout=TIMEOUT, max_retries=0) as client:
            self._check_model(client)
            for _ in range(self.max_tries):
                reply, cut_off = self._ask(client, chat, stop)
                if not self.tools:
                    return _result(AIMessage(content=reply))
                try:
                    if cut_off:
                        raise RequestError("Your reply was too long, so it was cut off.")
                    if not reply.strip():
                        raise RequestError("Your reply was empty.")
                    if used_a_tool and not looks_like_request(reply):
                        return _result(AIMessage(content=reply))
                    name, arguments = read_request(reply, self.tools)
                except RequestError as e:
                    problem = str(e)
                    chat += [
                        {"role": "assistant", "content": reply},
                        {"role": "user",
                         "content": f"Your reply wasn't used. {problem}\n\n{HOW_TO_ASK}"},
                    ]
                else:
                    return _result(AIMessage(content="", tool_calls=[
                        {"name": name, "args": arguments, "id": f"call_{uuid4().hex}"}]))

        # With no tool request, the Agent stops. Step 4 will add the run's own limits.
        return _result(AIMessage(content=f"Stopped: no valid tool request after {self.max_tries} "
                                         f"tries. Last problem: {problem}"))

    def _check_model(self, client: OpenAI) -> None:
        """Make sure the right model is loaded, so we don't test another one by mistake."""
        try:
            models = client.models.list().data
        except OpenAIError as e:
            raise ServerError(f"Can't reach llama-server at {self.server_url}: {e}") from e
        # The ID can be a full path. Use only the file name, so errors don't show your username.
        loaded = models[0].id.split("/")[-1] if models else "no model"
        if loaded != self.model_name:
            raise ServerError(f"llama-server has {loaded} loaded, but Coder Model needs "
                              f"{self.model_name}.")

    def _ask(self, client: OpenAI, chat: list[dict], stop: list[str] | None) -> tuple[str, bool]:
        """Return 7B's reply and whether it was cut off."""
        try:
            response = client.chat.completions.create(
                model=self.model_name,
                messages=chat,
                temperature=self.temperature,
                seed=self.seed,
                max_tokens=self.max_tokens,
                stream=False,
                **({"stop": stop} if stop else {}),
            )
        except OpenAIError as e:
            raise ServerError(f"llama-server request failed: {e}") from e
        if not response.choices:
            raise ServerError("llama-server sent back no reply.")
        choice = response.choices[0]
        return choice.message.content or "", choice.finish_reason == "length"


def _result(message: AIMessage) -> ChatResult:
    return ChatResult(generations=[ChatGeneration(message=message)])


# --- The block you see in Langflow ---

class CoderModel(Component):
    display_name = "Coder Model"
    description = "Lets the Agent use tools with Qwen2.5-Coder 7B in llama-server."
    icon = "Code"
    name = "CoderModel"

    inputs = [
        StrInput(name="server_url", display_name="Server URL",
                 value="http://127.0.0.1:8080/v1"),
        StrInput(name="model_name", display_name="Model File",
                 value="qwen2.5-coder-7b-instruct-q4_k_m.gguf",
                 info="Must match the file name of the model in llama-server."),
        FloatInput(name="temperature", display_name="Temperature", value=0.2),
        IntInput(name="seed", display_name="Seed", value=42,
                 info="Use 42 for development. Save 201 to 203 for the final evaluation."),
        IntInput(name="max_tokens", display_name="Reply Limit (tokens)", value=1024),
        IntInput(name="max_tries", display_name="Tries for a Valid Request", value=5,
                 info="How many replies 7B can send each time the Agent needs its next action."),
    ]
    outputs = [
        Output(display_name="Language Model", name="model_output", method="build_model"),
    ]

    def build_model(self) -> LanguageModel:
        return CoderChat(
            server_url=self.server_url,
            model_name=self.model_name,
            temperature=self.temperature,
            seed=self.seed,
            max_tokens=self.max_tokens,
            max_tries=self.max_tries,
        )
