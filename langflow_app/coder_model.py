"""Coder Model: a Langflow component that lets the Agent use tools with 7B.

7B writes its tool requests as JSON in normal text, but the Agent looks for them in
tool_calls. Coder Model checks each request, then puts it in tool_calls. If a
request isn't valid, it tells 7B what's wrong and asks again.

It never runs a tool and can't use the board. The MCP server does that.

It works on the active run, which start_run.py creates. The run file has the task,
model settings, and limits. Coder Model saves every prompt and reply there. When the
run ends, it stops asking 7B. If 7B gets stuck, Coder Model uses rules 2, 3, and 4 in
harness/runfile.py. For rule 4, 7B writes normal Python, and Coder Model puts the
code in a request without changing it.

Langflow saves its own copy of this file. After changing it, update the component in
Langflow too. If harness/runfile.py, runlog.py, config.py, or format_check.py changes,
restart Langflow.
"""

import importlib
import inspect
import json
import math
import re
import sys
import time
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.utils.function_calling import convert_to_openai_tool
from lfx.custom import Component
from lfx.field_typing import LanguageModel
from lfx.io import Output, StrInput
from openai import OpenAI, OpenAIError
from pydantic import Field

HOW_TO_ASK = (
    "To use a tool, reply with exactly one request in this JSON format and nothing else:\n"
    '{"name": "tool_name", "arguments": {"input_name": "value"}}'
)
# Rule 4 uses these for every task. They only tell 7B how to reply.
REPAIR_ROLE = "You fix MicroPython programs for an ESP32."
HOW_TO_REPAIR = (
    "First, say in one sentence what caused this result. Then change the program to fix it. "
    "Put the whole fixed program in exactly one ```python code block."
)
WRITE_ROLE = "You write MicroPython programs for an ESP32."
HOW_TO_WRITE = "Put the whole program in exactly one ```python code block."
ONLY_ONE = "Send exactly one request."
REQUEST_ID = "request_id"  # added to every request, but 7B never sees it
TIMEOUT = 120  # seconds to wait for one reply, the same as Version 1
MAX_SECONDS = 15  # the longest time run_on_board allows


class RequestError(Exception):
    """7B's reply can't be used. 7B sees this message."""


class ServerError(Exception):
    """llama-server had a problem. This is not 7B's mistake."""


class SetupError(Exception):
    """Something isn't set up right in Langflow."""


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
    try:
        json.dumps(arguments, ensure_ascii=False).encode()
    except UnicodeEncodeError as e:  # half of a character, which can't be sent or saved
        raise RequestError("The JSON has a character that can't be used.") from e
    return name, arguments


def read_repair(reply: str, repair: dict) -> tuple[str, dict]:
    """Rule 4: put 7B's fixed program in a request to the same tool."""
    # load_runfile() makes this available. LFX thinks a normal import needs a package.
    code = importlib.import_module("harness.format_check").extract_code(reply)
    if code is None:
        raise RequestError("It must have exactly one python code block.")
    return repair["tool"], {**repair["arguments"], "code": code}


def is_submission(reply: str) -> bool:
    """Say whether an invalid reply asks for submit and includes code.

    That also uses a submission. This reads the text, because the JSON may be broken.
    """
    return bool(re.search(r'"name"\s*:\s*"submit"', reply)
                and re.search(r'"code"\s*:\s*"+\s*[^"\s,}]', reply))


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
    """Return a tool's name, description, and inputs, without its request ID."""
    details = convert_to_openai_tool(tool)["function"]
    inputs = details.get("parameters", {})
    if REQUEST_ID not in inputs.get("properties", {}):
        raise SetupError(f"{details['name']} can't be used because it doesn't use the run file. "
                         "Connect only the esp32-board server.")
    return {
        "name": details["name"],
        "description": inspect.cleandoc(details.get("description", "")),
        "parameters": {
            **inputs,
            "properties": {k: v for k, v in inputs["properties"].items() if k != REQUEST_ID},
            "required": [k for k in inputs.get("required", []) if k != REQUEST_ID],
        },
    }


def write_conversation(messages: list, tools: list[dict]) -> list[dict]:
    """Turn the Agent's messages into normal text that 7B can read.

    Earlier requests use the same JSON format that 7B must use, so they're also
    examples of the right format.
    """
    # Copying and pasting can add blank lines, so remove them from the start and end.
    system = [str(m.text).strip() for m in messages if isinstance(m, SystemMessage)]
    if tools:
        tool_list = "\n".join(json.dumps(tool, ensure_ascii=False) for tool in tools)
        system.append(f"Tools:\n{tool_list}\n\n{HOW_TO_ASK}")
    system = [text for text in system if text]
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
                arguments = {k: v for k, v in call["args"].items() if k != REQUEST_ID}
                text = json.dumps({"name": call["name"], "arguments": arguments},
                                  ensure_ascii=False)
            chat.append({"role": "assistant", "content": text})
        else:
            chat.append({"role": "user", "content": text})
    return chat


def write_system(messages: list, role: str) -> dict:
    """Rule 4: a role and the board facts from AGENTS.md, without the tools."""
    system = "\n\n".join(str(m.text) for m in messages if isinstance(m, SystemMessage))
    board = re.search(r"Board:\n.*?(?=\n\n|\Z)", system, re.DOTALL)
    return {"role": "system", "content": "\n\n".join(
        [role] + ([board[0].strip()] if board else []))}


def write_repair(messages: list, repair: dict) -> list[dict]:
    """Rule 4: write a short prompt that asks 7B to fix its program."""
    parts = [f"Task: {repair['task']}",
             f"This program failed:\n```python\n{repair['arguments']['code'].strip()}\n```",
             f"Result: {repair['outcome']}\n{repair['message']}"]
    parts += [f"Help you looked up:\n{text}" for text in repair["help"]]
    return [write_system(messages, REPAIR_ROLE),
            {"role": "user", "content": "\n\n".join([*parts, HOW_TO_REPAIR])}]


# --- The model the Agent uses ---

def load_runfile(project_folder: str):
    """Load harness/runfile.py, so Coder Model and the MCP server use the same code."""
    folder = Path(project_folder.strip()).expanduser().resolve()
    if not project_folder.strip() or not (folder / "harness" / "runfile.py").is_file():
        raise SetupError("In Coder Model, set Project Folder to the capstone folder.")
    if str(folder) not in sys.path:
        sys.path.append(str(folder))
    runfile = importlib.import_module("harness.runfile")
    if not Path(runfile.__file__).resolve().is_relative_to(folder):
        raise SetupError("Langflow loaded the harness from another folder. Restart Langflow.")
    return runfile


class CoderChat(BaseChatModel):
    server_url: str
    project_folder: str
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
        """Return 7B's next tool request, or say how the run ended."""
        runfile = load_runfile(self.project_folder)
        if not self.tools:
            raise SetupError("Connect MCP Tools to the Agent.")
        try:
            # Only one chat can use the run at a time. start_run.py checks this lock too.
            with runfile.hold("turn", wait=False):
                run = runfile.active_run()
                if run is None:
                    raise runfile.RunError("There's no active run. Use start_run.py to start one.")
                return self._next_action(runfile, run, messages)
        except runfile.Busy as e:
            raise runfile.RunError("Another chat is using the run.") from e

    def _next_action(self, runfile, run, messages: list) -> ChatResult:
        run.check_chat([str(m.text) for m in messages if isinstance(m, HumanMessage)],
                       [call["id"] for m in messages if isinstance(m, AIMessage)
                        for call in m.tool_calls])
        if final := run.final_message():
            return _result(AIMessage(content=final))

        try:
            return self._ask_until_valid(run, messages)
        except Exception as e:
            # If nothing has been sent yet, the run can still be used after the fix.
            if not run.read()["prompts"]:
                raise
            run.stop(str(e) if isinstance(e, ServerError)
                     else f"Coder Model had an error: {e!r}")
            return _result(AIMessage(content=run.final_message()))

    def _ask_until_valid(self, run, messages: list) -> ChatResult:
        """Ask 7B until it sends a valid request or the run ends.

        Every reply uses a tool request, so this can't go on forever.
        """
        settings = run.read()
        # 7B only learns about the tools in this run's setup. The server blocks the others.
        tools = [tool for tool in self.tools if tool["name"] in settings["tools"]]
        if len(tools) != len(settings["tools"]):
            raise SetupError("MCP Tools is missing some of this run's tools. Click its "
                             "refresh button.")
        if repair := run.find_repair():
            how_to_reply = HOW_TO_REPAIR
            chat = write_repair(messages, repair)
        else:
            how_to_reply = HOW_TO_ASK
            copies = run.copied_programs()
            chat = write_conversation([m for m in messages if not (
                (isinstance(m, AIMessage) and any(call["id"] in copies for call in m.tool_calls))
                or (isinstance(m, ToolMessage) and m.tool_call_id in copies))], tools)

        with OpenAI(base_url=self.server_url, api_key="not-needed",
                    timeout=TIMEOUT, max_retries=0) as client:
            self._check_model(client, settings)
            while not (final := run.final_message()):
                temperature = run.next_temperature()
                number = run.save_prompt(chat)
                reply, details = self._ask(client, chat, settings, temperature)
                cut_off = details["finish_reason"] == "length"
                try:
                    if cut_off:
                        raise RequestError("Your reply was too long, so it was cut off.")
                    if not reply.strip():
                        raise RequestError("Your reply was empty.")
                    if repair:
                        name, arguments = read_repair(reply, repair)
                    else:
                        name, arguments = read_request(reply, tools)
                except RequestError as e:
                    problem, rule, stuck_in_json = str(e), None, False
                    if settings.get("recovery"):
                        repeated = run.repeats_invalid_reply(reply)
                        stuck_in_json = repeated and not repair
                        rule = 2 if cut_off or repeated else None
                        if repeated:
                            problem += " You already sent this exact reply."
                    run.save_invalid_reply(number, reply, details, problem,
                                           is_submission(reply), rule)
                    if stuck_in_json:  # rule 4: ask for normal Python
                        repair = ({"tool": "submit", "arguments": {}} if is_submission(reply)
                                  else {"tool": "run_on_board", "arguments": {
                                      "seconds": min(settings["timeout"], MAX_SECONDS)}})
                        how_to_reply = HOW_TO_WRITE
                        chat = [write_system(messages, WRITE_ROLE),
                                {"role": "user",
                                 "content": f"Task: {settings['prompt']}\n\n{HOW_TO_WRITE}"}]
                        continue
                    if not rule:  # rule 2 leaves the reply out, so 7B is less likely to copy it
                        chat.append({"role": "assistant", "content": reply})
                    chat.append({"role": "user",
                                 "content": f"Your reply wasn't used. {problem}\n\n{how_to_reply}"})
                else:
                    # Save the request first. The server refuses any request that isn't saved.
                    request_id = run.save_valid_reply(number, reply, details, name, arguments,
                                                      repair=bool(repair))
                    return _result(AIMessage(content="", tool_calls=[{
                        "name": name, "id": request_id,
                        "args": {REQUEST_ID: request_id, **arguments}}]))
        return _result(AIMessage(content=final))

    def _check_model(self, client: OpenAI, settings: dict) -> None:
        """Make sure the server has this run's model and context size."""
        try:
            models = client.models.list().data
        except OpenAIError as e:
            raise ServerError(f"Can't reach llama-server at {self.server_url}: {e}") from e
        # The ID can be a full path. Use only the file name, so errors don't show your username.
        loaded = models[0].id.split("/")[-1] if models else "no model"
        if loaded != settings["model"]:
            raise ServerError(f"The server has {loaded} loaded, but this run needs "
                              f"{settings['model']}.")
        # "meta" is extra information that only llama-server sends.
        size = (getattr(models[0], "meta", None) or {}).get("n_ctx")
        if size != settings["context_size"]:
            raise ServerError(f"The context size is {size}, but this run needs "
                              f"{settings['context_size']}. Start llama-server with "
                              f"-c {settings['context_size']}.")

    def _ask(self, client: OpenAI, chat: list[dict], settings: dict,
             temperature: float) -> tuple[str, dict]:
        """Return 7B's reply and details about it."""
        start = time.monotonic()
        try:
            response = client.chat.completions.create(
                model=settings["model"],
                messages=chat,
                temperature=temperature,
                seed=settings["seed"],
                max_tokens=settings["max_tokens"],
                stream=False,
            )
        except OpenAIError as e:
            raise ServerError(f"llama-server request failed: {e}") from e
        if not response.choices:
            raise ServerError("llama-server sent back no reply.")
        choice, usage = response.choices[0], response.usage
        return choice.message.content or "", {
            "finish_reason": choice.finish_reason,  # "length" means the reply was cut off
            "temperature": temperature,
            "prompt_tokens": usage.prompt_tokens if usage else None,
            "completion_tokens": usage.completion_tokens if usage else None,
            "seconds": round(time.monotonic() - start, 3),
        }


def _result(message: AIMessage) -> ChatResult:
    return ChatResult(generations=[ChatGeneration(message=message)])


# --- The block you see in Langflow ---

class CoderModel(Component):
    display_name = "Coder Model"
    description = ("Lets the Agent use tools with Qwen2.5-Coder 7B. "
                   "Use start_run.py before each run.")
    icon = "Code"
    name = "CoderModel"

    inputs = [
        StrInput(name="project_folder", display_name="Project Folder", value="",
                 info="The capstone folder. The active run's file has all the other settings."),
        StrInput(name="server_url", display_name="Server URL",
                 value="http://127.0.0.1:8080/v1"),
    ]
    outputs = [
        Output(display_name="Language Model", name="model_output", method="build_model"),
    ]

    def build_model(self) -> LanguageModel:
        return CoderChat(server_url=self.server_url, project_folder=self.project_folder)
