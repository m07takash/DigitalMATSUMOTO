import os
import json
from pathlib import Path
import base64
from dotenv import load_dotenv

import openai
from openai import OpenAI, AzureOpenAI
# google-genai / anthropic / llamaapi are imported where they are used, so a
# deployment on one provider (Azure OpenAI only, say) does not need the others
# installed just to start.

import mimetypes
import logging
import DigiM_Util as dmu

logger = logging.getLogger(__name__)

def _get_image_mime(image_path):
    """Detect MIME type from the file path (default: image/png)."""
    mime, _ = mimetypes.guess_type(image_path)
    return mime if mime and mime.startswith("image/") else "image/png"

# Load folder paths and other settings from setting.yaml
system_setting_dict = dmu.read_yaml_file("setting.yaml")
temp_folder_path = system_setting_dict["TEMP_FOLDER"]


# Generated images were written under fixed names (0_dalle.png ...) in
# TEMP_FOLDER, so two users generating at once overwrote each other's file and
# one of them saved the other's picture. Each call writes into a folder of its
# own instead; the file name inside stays the same, so the "[OUT]seq..." name
# the session stores is unchanged.
_IMG_TEMP_PREFIX = "imggen_"


def _image_temp_dir() -> str:
    import uuid
    d = os.path.join(temp_folder_path, _IMG_TEMP_PREFIX + uuid.uuid4().hex[:12])
    os.makedirs(d, exist_ok=True)
    return d + os.sep

# Load system.env and set environment variables
if os.path.exists("system.env"):
    load_dotenv("system.env")
openai_api_key = os.getenv("OPENAI_API_KEY")
anthropic_api_key = os.getenv("ANTHROPIC_API_KEY")
gemini_api_key = os.getenv("GEMINI_API_KEY")
llama_api_key = os.getenv("LLAMA_API_KEY")
xai_api_key = os.getenv("XAI_API_KEY")
# Azure OpenAI Service (for chat/image)
azure_openai_api_key = os.getenv("AZURE_OPENAI_API_KEY")
azure_openai_endpoint = os.getenv("AZURE_OPENAI_ENDPOINT")
azure_openai_api_version = os.getenv("AZURE_OPENAI_API_VERSION", "2025-04-01-preview")
# Azure AI Foundry (Models-as-a-Service). A different resource and endpoint
# from Azure OpenAI Service — this is what serves Claude / Gemini / Llama and
# friends behind an OpenAI-compatible surface.
azure_ai_api_key = os.getenv("AZURE_AI_API_KEY")
azure_ai_endpoint = os.getenv("AZURE_AI_ENDPOINT")
azure_ai_api_version = os.getenv("AZURE_AI_API_VERSION", "2024-05-01-preview")
# Amazon Bedrock, reached through its OpenAI-compatible surface. Two endpoints
# with different feature sets: `runtime` is the one AWS recommends, `mantle` is
# the only one that serves the server-side tools (Web Search) and the Responses
# API for GPT OSS. The model value differs with them — runtime takes a
# cross-Region inference profile (`us.openai.gpt-5.6-sol`), mantle takes the
# model id (`openai.gpt-5.6-sol`).
bedrock_api_key = os.getenv("AWS_BEARER_TOKEN_BEDROCK") or os.getenv("BEDROCK_API_KEY")
bedrock_region = os.getenv("BEDROCK_REGION", "us-east-1")
bedrock_endpoint = os.getenv("BEDROCK_ENDPOINT", "runtime")

# Singleton LLM clients
_clients = {}

def _get_openai_client(timeout=None):
    key = f"openai_{timeout}"
    if key not in _clients:
        _clients[key] = OpenAI(api_key=openai_api_key, timeout=timeout)
    return _clients[key]

def _get_azure_openai_client(timeout=None, api_version=None):
    """Azure OpenAI Service client. api_version can be overridden per agent."""
    _api_version = api_version or azure_openai_api_version
    key = f"azure_openai_{timeout}_{_api_version}"
    if key not in _clients:
        _clients[key] = AzureOpenAI(
            api_key=azure_openai_api_key,
            azure_endpoint=azure_openai_endpoint,
            api_version=_api_version,
            timeout=timeout,
        )
    return _clients[key]

def _get_azure_foundry_client(timeout=None, api_version=None):
    """Azure AI Foundry client.

    Foundry speaks the OpenAI chat-completions protocol at
    `<endpoint>/models`, so the stock OpenAI SDK reaches it with only a
    base_url swap — no vendor SDK per model. `model` is the deployment name,
    which is how one function can serve Claude, Gemini, Llama and the rest.
    """
    _api_version = api_version or azure_ai_api_version
    key = f"azure_foundry_{timeout}_{_api_version}"
    if key not in _clients:
        if not azure_ai_endpoint or not azure_ai_api_key:
            raise ValueError(
                "AZURE_AI_ENDPOINT / AZURE_AI_API_KEY are not set; "
                "required for generate_response_T_azure_foundry")
        _base = azure_ai_endpoint.rstrip("/")
        if not _base.endswith("/models"):
            _base += "/models"
        _clients[key] = OpenAI(
            base_url=_base,
            api_key=azure_ai_api_key,
            # Foundry takes the version as a query parameter rather than a path
            # segment, so it is pinned on the client instead of per request.
            default_query={"api-version": _api_version},
            timeout=timeout,
        )
    return _clients[key]


# bedrock-mantle serves most models under /v1 but some under /openai/v1, and a
# request on the wrong prefix is rejected outright; the model card states which.
_BEDROCK_BASE_URLS = {
    "runtime": "https://bedrock-runtime.{region}.amazonaws.com/openai/v1",
    "mantle": "https://bedrock-mantle.{region}.api.aws/v1",
    "mantle-openai": "https://bedrock-mantle.{region}.api.aws/openai/v1",
}

def _bedrock_base_url(endpoint=None, region=None):
    _kind = str(endpoint or bedrock_endpoint or "runtime").lower()
    if _kind.startswith("http"):
        return _kind
    if _kind not in _BEDROCK_BASE_URLS:
        raise ValueError(
            f"BEDROCK_ENDPOINT / PARAMETER.endpoint must be one of "
            f"{sorted(_BEDROCK_BASE_URLS)} or a full URL; got '{_kind}'")
    return _BEDROCK_BASE_URLS[_kind].format(region=region or bedrock_region)

def _get_bedrock_client(timeout=None, endpoint=None, region=None):
    """Amazon Bedrock client.

    Bedrock speaks the OpenAI protocol, so the stock SDK reaches it with a
    base_url swap and a Bedrock API key — the same shape as the Foundry client.
    An OpenAI API key does NOT work here, and pointing at OpenAI's own base_url
    silently talks to OpenAI instead of Bedrock.
    """
    _base = _bedrock_base_url(endpoint, region)
    key = f"bedrock_{timeout}_{_base}"
    if key not in _clients:
        if not bedrock_api_key:
            raise ValueError(
                "AWS_BEARER_TOKEN_BEDROCK (or BEDROCK_API_KEY) is not set; "
                "required for the Amazon Bedrock engines")
        _clients[key] = OpenAI(base_url=_base, api_key=bedrock_api_key, timeout=timeout)
    return _clients[key]


def _get_gemini_client():
    client = _clients.get("gemini")
    if client is None:
        from google import genai
        # setdefault, not assignment: when two threads create it at once, the
        # one overwritten is garbage-collected and genai.Client.__del__ closes
        # the HTTP client the other thread's request is still using ("Cannot
        # send a request, as the client has been closed"). The spare made by
        # setdefault is never handed out.
        client = _clients.setdefault("gemini", genai.Client(api_key=gemini_api_key))
    return client

def _get_anthropic_client():
    if "anthropic" not in _clients:
        import anthropic
        _clients["anthropic"] = anthropic.Anthropic(api_key=anthropic_api_key)
    return _clients["anthropic"]

def _get_llama_client():
    if "llama" not in _clients:
        from llamaapi import LlamaAPI
        _clients["llama"] = LlamaAPI(llama_api_key)
    return _clients["llama"]

# Resolve a function by its string name
def _sanitize_text(text):
    """Strip characters that cause JSON parse errors."""
    if not isinstance(text, str):
        return text
    import re
    # Remove the NUL character
    text = text.replace("\0", "")
    # Strip lone surrogates
    text = re.sub(r'[\ud800-\udfff]', '', text)
    # Strip C0 control characters that break JSON (keep \t, \n, \r)
    text = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f]', '', text)
    return text

def _sanitize_messages(messages):
    """Sanitize every text element inside a messages list."""
    if isinstance(messages, str):
        return _sanitize_text(messages)
    if isinstance(messages, list):
        return [_sanitize_messages(m) for m in messages]
    if isinstance(messages, dict):
        return {k: _sanitize_messages(v) for k, v in messages.items()}
    return messages

def call_function_by_name(func_name, *args, **kwargs):
    if func_name in globals():
        func = globals()[func_name]
        return func(*args, **kwargs)  # Forward arguments to the function
    else:
        return "Function not found"

# Run GPT (OpenAI Responses API).
#
# Model-agnostic: `model["MODEL"]` is the model id string and `model["PARAMETER"]`
# is forwarded as kwargs to `openai_client.responses.create` — verbatim except
# for `max_tokens`, auto-renamed below to the Responses spelling
# `max_output_tokens` so agent JSONs written for Chat Completions still work.
# That means new GPT-family models slot in with an ENGINE-block entry alone —
# no code change here. Currently exercised by (non-exhaustive):
#   gpt-5.6-sol / -terra / -luna         → reasoning tier chosen by model id
#   gpt-5.5, gpt-5.4                     → default reasoning
#   gpt-5-mini-2025-08-07, gpt-5-nano-2025-08-07
#   gpt-4o family (image input supported below via image_paths)
# GPT-5.6 ships one model id per reasoning tier, so MODEL alone selects the
# tier and PARAMETER stays empty — in agent_10Sample.json the three named
# modes map as:
#   Sol   → "gpt-5.6-sol"   (Sun:   max effort)
#   Terra → "gpt-5.6-terra" (Earth: balanced)
#   Luna  → "gpt-5.6-luna"  (Moon:  min/fastest)
def generate_response_T_gpt(query, system_prompt, model, memories=[], image_paths=[], agent_tools={}, stream_mode=True):
    # Migrated to the Responses API (`openai_client.responses.create`).
    # The upstream 3-tuple yield contract `(prompt, response_chunk, event)`
    # is preserved so every caller through `agent.generate_response()` is
    # unaffected. Legacy behavior remains reachable via
    # `generate_response_T_gpt_chatcompletion` (set `FUNC_NAME` in agent JSON).
    openai_client = _get_openai_client(timeout=600)

    # System prompt lives in `instructions` (top-level Responses field)
    instructions = system_prompt

    # Chat history → Responses input items (typed content parts).
    # Responses restricts content types by role: user/system/developer take
    # `input_text`, assistant takes `output_text` (mirrors the input/output
    # split of the Responses object model). Getting this wrong yields
    #   "Invalid value: 'input_text'. Supported values are: 'output_text' ..."
    memory_items = [
        {"role": memory["role"],
         "content": [{
             "type": ("output_text" if memory["role"] == "assistant"
                        else "input_text"),
             "text": memory["text"],
         }]}
        for memory in memories
    ]

    # Current-turn images: `input_image` with `image_url` as a bare string
    # (data URI or hosted URL) — different from Chat Completions' dict form.
    image_parts = []
    for image_path in image_paths:
        image_base64 = dmu.encode_image_file(image_path)
        image_parts.append({
            "type": "input_image",
            "image_url": f"data:{_get_image_mime(image_path)};base64,{image_base64}",
        })

    user_item = {
        "role": "user",
        "content": [{"type": "input_text", "text": query}] + image_parts,
    }

    input_items = _sanitize_messages(memory_items + [user_item])

    # Chat Completions → Responses param compatibility:
    # `max_tokens` was renamed to `max_output_tokens`. Auto-rename so agent
    # JSONs written for the old API continue to work unchanged.
    params = dict(model.get("PARAMETER") or {})
    if "max_tokens" in params and "max_output_tokens" not in params:
        params["max_output_tokens"] = params.pop("max_tokens")

    # Prompt dump for the caller's token counter (includes instructions so
    # the count reflects everything actually sent to the model).
    prompt_dump = str(
        [{"role": "system", "content": instructions}] + input_items
    )

    completion = openai_client.responses.create(
        model=model["MODEL"],
        instructions=instructions,
        input=input_items,
        stream=stream_mode,
        **params,
    )

    if stream_mode:
        for event in completion:
            _t = getattr(event, "type", "")
            if _t == "response.output_text.delta":
                # Incremental token — mirrors Chat Completions' delta.content
                yield prompt_dump, event.delta, event
            elif _t in ("response.completed", "response.error"):
                # Emit an empty chunk so the caller's stream loop sees the
                # terminal event without appending stray text.
                yield prompt_dump, "", event
    else:
        # `output_text` is the top-level convenience string that assembles
        # every output_text part in the response.
        yield prompt_dump, completion.output_text, completion

def generate_response_T_gpt_chatcompletion(query, system_prompt, model, memories=[], image_paths=[], agent_tools={}, stream_mode=True):
    openai_client = _get_openai_client()

    # Build the system prompt
    system_message = [
        {"role": "system", "content": system_prompt}
    ]

    # Add memory to the prompt
    memory_message = []
    for memory in memories:
        memory_message.append({"role": memory["role"], "content": memory["text"]})

    # Add images to the prompt
    image_message = []
    for image_path in image_paths:
        image_base64 = dmu.encode_image_file(image_path)
        image_message.append({"type": "image_url", "image_url": {"url": f"data:{_get_image_mime(image_path)};base64,{image_base64}"}})

    # Build the user prompt
    user_prompt = [{"type": "text", "text": query}] + image_message
    user_message = [{"role": "user", "content": user_prompt}]
    prompt = _sanitize_messages(system_message + memory_message + user_message)

    # Execute the model
    completion = openai_client.chat.completions.create(
        model = model["MODEL"],
        **model["PARAMETER"],
        messages = prompt,
        stream = stream_mode
    )

    if stream_mode:
        for chunk_completion in completion:
            if chunk_completion.choices:
                response = chunk_completion.choices[0].delta.content
                yield str(prompt), response, chunk_completion
    else:
        response = completion.choices[0].message.content
        yield str(prompt), response, completion

# Run Azure OpenAI Service (gpt-* on Azure)
# MODEL must contain the Azure deployment name.
# Setting "api_version" inside PARAMETER overrides the API version per agent.
def generate_response_T_azure_openai(query, system_prompt, model, memories=[], image_paths=[], agent_tools={}, stream_mode=True):
    # Migrated to the Responses API. Requires Azure OpenAI api-version
    # `2025-04-01-preview` or later — set `AZURE_OPENAI_API_VERSION` in
    # system.env, or override per agent via PARAMETER.api_version.
    # Legacy path preserved as `generate_response_T_azure_openai_chatcompletion`.
    params = dict(model.get("PARAMETER") or {})
    _api_version = params.pop("api_version", None)
    azure_client = _get_azure_openai_client(api_version=_api_version)

    instructions = system_prompt

    # See `generate_response_T_gpt` for the rationale — Responses gates the
    # content type on the role (assistant → output_text).
    memory_items = [
        {"role": memory["role"],
         "content": [{
             "type": ("output_text" if memory["role"] == "assistant"
                        else "input_text"),
             "text": memory["text"],
         }]}
        for memory in memories
    ]

    image_parts = []
    for image_path in image_paths:
        image_base64 = dmu.encode_image_file(image_path)
        image_parts.append({
            "type": "input_image",
            "image_url": f"data:{_get_image_mime(image_path)};base64,{image_base64}",
        })

    user_item = {
        "role": "user",
        "content": [{"type": "input_text", "text": query}] + image_parts,
    }

    input_items = _sanitize_messages(memory_items + [user_item])

    if "max_tokens" in params and "max_output_tokens" not in params:
        params["max_output_tokens"] = params.pop("max_tokens")

    prompt_dump = str(
        [{"role": "system", "content": instructions}] + input_items
    )

    completion = azure_client.responses.create(
        model=model["MODEL"],   # Azure: this is the deployment name
        instructions=instructions,
        input=input_items,
        stream=stream_mode,
        **params,
    )

    if stream_mode:
        for event in completion:
            _t = getattr(event, "type", "")
            if _t == "response.output_text.delta":
                yield prompt_dump, event.delta, event
            elif _t in ("response.completed", "response.error"):
                yield prompt_dump, "", event
    else:
        yield prompt_dump, completion.output_text, completion

def generate_response_T_azure_openai_chatcompletion(query, system_prompt, model, memories=[], image_paths=[], agent_tools={}, stream_mode=True):
    params = dict(model.get("PARAMETER") or {})
    _api_version = params.pop("api_version", None)
    azure_client = _get_azure_openai_client(api_version=_api_version)

    system_message = [{"role": "system", "content": system_prompt}]

    memory_message = []
    for memory in memories:
        memory_message.append({"role": memory["role"], "content": memory["text"]})

    image_message = []
    for image_path in image_paths:
        image_base64 = dmu.encode_image_file(image_path)
        image_message.append({"type": "image_url", "image_url": {"url": f"data:{_get_image_mime(image_path)};base64,{image_base64}"}})

    user_prompt = [{"type": "text", "text": query}] + image_message
    user_message = [{"role": "user", "content": user_prompt}]
    prompt = _sanitize_messages(system_message + memory_message + user_message)

    completion = azure_client.chat.completions.create(
        model=model["MODEL"],   # On Azure this is the deployment name
        **params,
        messages=prompt,
        stream=stream_mode,
    )

    if stream_mode:
        for chunk_completion in completion:
            if chunk_completion.choices:
                response = chunk_completion.choices[0].delta.content
                yield str(prompt), response, chunk_completion
    else:
        response = completion.choices[0].message.content
        yield str(prompt), response, completion

# Run a model deployed on Azure AI Foundry (Claude / Gemini / Llama / ...)
def generate_response_T_azure_foundry(query, system_prompt, model, memories=[], image_paths=[], agent_tools={}, stream_mode=True):
    params = dict(model.get("PARAMETER") or {})
    _api_version = params.pop("api_version", None)
    client = _get_azure_foundry_client(api_version=_api_version)

    system_message = [{"role": "system", "content": system_prompt}]

    memory_message = []
    for memory in memories:
        memory_message.append({"role": memory["role"], "content": memory["text"]})

    image_message = []
    for image_path in image_paths:
        image_base64 = dmu.encode_image_file(image_path)
        image_message.append({"type": "image_url", "image_url": {"url": f"data:{_get_image_mime(image_path)};base64,{image_base64}"}})

    # Text-only models on Foundry reject the multimodal content array, so send
    # a plain string unless an image is actually attached.
    user_content = ([{"type": "text", "text": query}] + image_message) if image_message else query
    user_message = [{"role": "user", "content": user_content}]
    prompt = _sanitize_messages(system_message + memory_message + user_message)

    completion = client.chat.completions.create(
        model=model["MODEL"],   # Foundry deployment name
        **params,
        messages=prompt,
        stream=stream_mode,
    )

    if stream_mode:
        for chunk_completion in completion:
            if chunk_completion.choices:
                response = chunk_completion.choices[0].delta.content
                yield str(prompt), response, chunk_completion
    else:
        response = completion.choices[0].message.content
        yield str(prompt), response, completion

# Any provider that speaks OpenAI chat completions (Sakana AI Fugu and the
# like): the stock OpenAI SDK with the base URL and the key swapped, both named
# in the engine entry (BASE_URL / API_KEY_ENV), so a new provider needs no code.
def _compat_api_key(env_name):
    """The key named by API_KEY_ENV. Read again from system.env while the
    process has none, so a key added after start-up works without a restart."""
    def _usable(v):
        v = (v or "").strip()
        return bool(v) and not (v.startswith("<") and v.endswith(">")) and v.lower() != "api key"
    value = os.getenv(env_name)
    if not _usable(value) and os.path.exists("system.env"):
        from dotenv import dotenv_values
        value = dotenv_values("system.env").get(env_name)
    if not _usable(value):
        raise ValueError(f"{env_name} is not set in system.env; required for generate_response_T_openai_compatible")
    return value.strip()


def _get_compat_client(base_url, api_key, timeout=None):
    key = ("openai_compatible", base_url, api_key, timeout)
    if key not in _clients:
        _clients[key] = OpenAI(base_url=base_url, api_key=api_key, timeout=timeout)
    return _clients[key]


def generate_response_T_openai_compatible(query, system_prompt, model, memories=[], image_paths=[], agent_tools={}, stream_mode=True):
    base_url = str(model.get("BASE_URL") or "").strip().rstrip("/")
    if not base_url:
        raise ValueError(f"ENGINE {model.get('NAME', '')}: BASE_URL is required for generate_response_T_openai_compatible")
    client = _get_compat_client(base_url, _compat_api_key(model.get("API_KEY_ENV") or "OPENAI_API_KEY"),
                                model.get("TIMEOUT"))

    system_message = [{"role": "system", "content": system_prompt}]

    memory_message = []
    for memory in memories:
        memory_message.append({"role": memory["role"], "content": memory["text"]})

    image_message = []
    for image_path in image_paths:
        image_base64 = dmu.encode_image_file(image_path)
        image_message.append({"type": "image_url", "image_url": {"url": f"data:{_get_image_mime(image_path)};base64,{image_base64}"}})

    # A text-only model may reject the multimodal content array, so send a
    # plain string unless an image is actually attached.
    user_content = ([{"type": "text", "text": query}] + image_message) if image_message else query
    user_message = [{"role": "user", "content": user_content}]
    prompt = _sanitize_messages(system_message + memory_message + user_message)

    completion = client.chat.completions.create(
        model=model["MODEL"],
        **(model.get("PARAMETER") or {}),
        messages=prompt,
        stream=stream_mode,
    )

    if stream_mode:
        for chunk_completion in completion:
            if chunk_completion.choices:
                response = chunk_completion.choices[0].delta.content
                yield str(prompt), response, chunk_completion
    else:
        response = completion.choices[0].message.content
        yield str(prompt), response, completion

# Run an OpenAI model hosted on Amazon Bedrock (Responses API)
def generate_response_T_bedrock_openai(query, system_prompt, model, memories=[], image_paths=[], agent_tools={}, stream_mode=True):
    # The closed-weight OpenAI GPT models on Bedrock serve the Responses API
    # only, so this is the single path for them. GPT OSS is the other way round
    # on bedrock-runtime — use `generate_response_T_bedrock_openai_chatcompletion`
    # for those, or point this one at `mantle`.
    params = dict(model.get("PARAMETER") or {})
    # Endpoint and region pick the base URL; they are routing, not model
    # parameters, so they must not reach the request body.
    _endpoint = params.pop("endpoint", None)
    _region = params.pop("region", None)
    client = _get_bedrock_client(timeout=600, endpoint=_endpoint, region=_region)

    instructions = system_prompt

    # See `generate_response_T_gpt` for the rationale — Responses gates the
    # content type on the role (assistant -> output_text).
    memory_items = [
        {"role": memory["role"],
         "content": [{
             "type": ("output_text" if memory["role"] == "assistant"
                        else "input_text"),
             "text": memory["text"],
         }]}
        for memory in memories
    ]

    image_parts = []
    for image_path in image_paths:
        image_base64 = dmu.encode_image_file(image_path)
        image_parts.append({
            "type": "input_image",
            "image_url": f"data:{_get_image_mime(image_path)};base64,{image_base64}",
        })

    user_item = {
        "role": "user",
        "content": [{"type": "input_text", "text": query}] + image_parts,
    }

    input_items = _sanitize_messages(memory_items + [user_item])

    if "max_tokens" in params and "max_output_tokens" not in params:
        params["max_output_tokens"] = params.pop("max_tokens")
    # Bedrock keeps a stored copy of the request and response for 30 days when
    # `store` is left at its default of true. This project carries its own
    # history, so opt out unless the agent asked for server-side state.
    params.setdefault("store", False)

    prompt_dump = str(
        [{"role": "system", "content": instructions}] + input_items
    )

    completion = client.responses.create(
        model=model["MODEL"],   # Bedrock: inference profile id on runtime, model id on mantle
        instructions=instructions,
        input=input_items,
        stream=stream_mode,
        **params,
    )

    if stream_mode:
        for event in completion:
            _t = getattr(event, "type", "")
            if _t == "response.output_text.delta":
                yield prompt_dump, event.delta, event
            elif _t in ("response.completed", "response.error"):
                yield prompt_dump, "", event
    else:
        yield prompt_dump, completion.output_text, completion

# Run a Chat-Completions-only Bedrock deployment (GPT OSS on bedrock-runtime)
def generate_response_T_bedrock_openai_chatcompletion(query, system_prompt, model, memories=[], image_paths=[], agent_tools={}, stream_mode=True):
    params = dict(model.get("PARAMETER") or {})
    _endpoint = params.pop("endpoint", None)
    _region = params.pop("region", None)
    client = _get_bedrock_client(timeout=600, endpoint=_endpoint, region=_region)

    system_message = [{"role": "system", "content": system_prompt}]

    memory_message = []
    for memory in memories:
        memory_message.append({"role": memory["role"], "content": memory["text"]})

    image_message = []
    for image_path in image_paths:
        image_base64 = dmu.encode_image_file(image_path)
        image_message.append({"type": "image_url", "image_url": {"url": f"data:{_get_image_mime(image_path)};base64,{image_base64}"}})

    # GPT OSS rejects the multimodal content array, so send a plain string
    # unless an image is actually attached.
    user_content = ([{"type": "text", "text": query}] + image_message) if image_message else query
    user_message = [{"role": "user", "content": user_content}]
    prompt = _sanitize_messages(system_message + memory_message + user_message)

    completion = client.chat.completions.create(
        model=model["MODEL"],   # Bedrock model id / inference profile
        **params,
        messages=prompt,
        stream=stream_mode,
    )

    if stream_mode:
        for chunk_completion in completion:
            if chunk_completion.choices:
                response = chunk_completion.choices[0].delta.content
                yield str(prompt), response, chunk_completion
    else:
        response = completion.choices[0].message.content
        yield str(prompt), response, completion

# Run the OpenAI Responses API
def generate_response_T_gpt_response(query, system_prompt, model, memories=[], image_paths=[], agent_tools={}, stream_mode=False):
    openai_client = _get_openai_client(timeout=600)

    # Set instructions instead of a system prompt
    instructions = system_prompt

    # Add memory to the prompt
    memory_message = []
    for memory in memories:
        memory_message.append({"role": memory["role"], "content": memory["text"]})

    # Add images to the prompt
    image_message = []
    for image_path in image_paths:
        image_base64 = dmu.encode_image_file(image_path)
        image_message.append({"type": "image_url", "image_url": {"url": f"data:{_get_image_mime(image_path)};base64,{image_base64}"}})
    
    # Build the user prompt
    user_prompt = [{"type": "input_text", "text": query}] + image_message
    user_message = [{"role": "user", "content": user_prompt}]
    prompt = _sanitize_messages(memory_message + user_message)

    # Execute the model
    completion = openai_client.responses.create(
        model = model["MODEL"],
        **model["PARAMETER"],
        input = prompt,
        instructions = instructions
    )

    response = completion.output_text
    yield str(prompt), response, completion 

# Run an OpenAI tool (see https://platform.openai.com/docs/guides/tools-web-search?api-mode=responses)
def generate_response_openai_tool(query, system_prompt, model, memories=[], image_paths=[], agent_tools={}, stream_mode=True):
    openai_client = _get_openai_client()

    # Build the system prompt
    system_message = [
        {"role": "developer",
         "content": [{"type": "input_text", "text": system_prompt}]}
    ]

    # Add memory to the prompt
    memory_message = []
    for memory in memories:
        memory_message.append({"role": memory["role"], "content": memory["text"]})

    # Add images to the prompt
    image_message = []
    for image_path in image_paths:
        image_base64 = dmu.encode_image_file(image_path)
        #image_message.append({"type": "image_url", "image_url": {"url": image_url["image_url"]}})
        image_message.append({"type": "image_url", "image_url": {"url": f"data:{_get_image_mime(image_path)};base64,{image_base64}"}})

    # Build the user prompt
    user_prompt = [{"type": "input_text", "text": query}] + image_message
    user_message = [{"role": "user", "content": user_prompt}]
    prompt = _sanitize_messages(system_message + memory_message + user_message)

    # Execute the model
    completion = openai_client.responses.create(
        model = model["MODEL"],
        **model["PARAMETER"],
        input = prompt,
        stream = stream_mode
    )

    response = completion.output_text
    yield str(prompt), response, completion

# Run Gemini
def generate_response_T_gemini(query, system_prompt, model, memories=[], image_paths=[], agent_tools={}, stream_mode=True):
    from google.genai import types
    gemini_client = _get_gemini_client()
    contents=[]

    # Build the system prompt
    system_instruction = system_prompt

    # Add memory to the prompt
    memory_message = []
    for memory in memories:
        if memory["role"] == "user":
            memory_message.append({"role": "user", "parts":[{"text": memory["text"]}]})
        elif memory["role"] == "assistant":
            memory_message.append({"role": "model", "parts":[{"text": memory["text"]}]})

    contents += memory_message

    # Add images to the prompt
    images = []
    for image_path in image_paths:
        image_data = dmu.encode_image_file(image_path)
        image_type = _get_image_mime(image_path)
        images.append({"inlineData": {"mimeType": image_type, "data": image_data}})

    # Build the user prompt
    user_prompt = [{"text": query}]
    contents.append({"role": "user", "parts": user_prompt})
    contents += images
    contents = _sanitize_messages(contents)
    system_instruction = _sanitize_text(system_instruction)

    # Helper that strips non-text parts (e.g., thought_signature) and extracts text only
    def _extract_text(candidate_response):
        try:
            parts = candidate_response.candidates[0].content.parts
            return "".join(p.text for p in parts if hasattr(p, "text") and p.text)
        except Exception:
            return ""

    # Execute the model (model + system prompt)
    response_stream_total = ""
    if stream_mode:
        completion = gemini_client.models.generate_content_stream(
            model = model["MODEL"],
            config = types.GenerateContentConfig(system_instruction=system_instruction),
            contents = contents
            )
        for chunk_completion in completion:
            response = _extract_text(chunk_completion)
            response_stream_total += response if response else ""
            yield str(contents), response, chunk_completion

    # If streaming yields no results, retry in non-streaming mode
    if not stream_mode or response_stream_total == "":
        completion = gemini_client.models.generate_content(
            model = model["MODEL"],
            config = types.GenerateContentConfig(system_instruction=system_instruction),
            contents = contents
            )
        response = _extract_text(completion)
        yield str(contents), response, completion

# Run Claude
def generate_response_T_claude(query, system_prompt, model, memories=[], image_paths=[], agent_tools={}, stream_mode=True):
    claude_client = _get_anthropic_client()

    # Add memory to the prompt
    memory_message = []
    for memory in memories:
        memory_message.append({"role": memory["role"], "content": memory["text"]})

    # Add images to the prompt
    image_message = []
    for image_path in image_paths:
        image_base64 = dmu.encode_image_file(image_path)
        image_message.append({"type": "image", "source": {"type": "base64", "media_type": _get_image_mime(image_path), "data": image_base64}})

    # Build the user prompt
    user_prompt = [{"type": "text", "text": query}] + image_message
    user_message = [{"role": "user", "content": user_prompt}]
    prompt = _sanitize_messages(memory_message + user_message)
    system_prompt = _sanitize_text(system_prompt)

    # Execute the model
    if stream_mode:
        with claude_client.messages.stream(
            model = model["MODEL"],
            **model["PARAMETER"],
            system = system_prompt,
            messages = prompt
            ) as stream:
            for response in stream.text_stream:
                yield str(prompt), response, stream
    else:
        # The SDK refuses a non-streaming call whose max_tokens could take over
        # ten minutes (Opus / Sonnet at 128k / 64k), so it is streamed and only
        # the final message is used.
        with claude_client.messages.stream(
            model = model["MODEL"],
            **model["PARAMETER"],
            system = system_prompt,
            messages = prompt
            ) as stream:
            completion = stream.get_final_message()
        # A thinking-capable model puts a ThinkingBlock first, so content[0]
        # is not necessarily the answer; join the text blocks instead.
        response = "".join(
            b.text for b in (completion.content or [])
            if getattr(b, "type", "") == "text" and getattr(b, "text", None)
        )
        yield str(prompt), response, completion

# The pinned xai_sdk (1.2.0) only takes "low"/"high" as strings, while the API
# also has medium; passing the proto enum reaches all three. Without it a
# reasoning model like grok-4.7 can think for minutes before the first token.
def _grok_reasoning_effort(value):
    from xai_sdk.chat import chat_pb2
    if not isinstance(value, str):
        return value
    effort = getattr(chat_pb2.ReasoningEffort, "EFFORT_" + value.strip().upper(), None)
    if effort is None:
        logger.warning(f"generate_response_T_grok: unknown reasoning_effort {value!r} ignored (use low / medium / high)")
    return effort

# Run Grok
def generate_response_T_grok(query, system_prompt, model, memories=[], image_paths=[], agent_tools={}, stream_mode=True):
    from xai_sdk import Client
    from xai_sdk.chat import user, assistant, system, image

    params = dict(model.get("PARAMETER") or {})
    if "reasoning_effort" in params:
        effort = _grok_reasoning_effort(params.pop("reasoning_effort"))
        if effort is not None:
            params["reasoning_effort"] = effort

    grok_client = Client(api_key=xai_api_key, timeout=3600)
    grok_chat = grok_client.chat.create(model=model["MODEL"], **params)

    # Build the system prompt
    grok_chat.append(system(system_prompt))

    # Add memory to the prompt
    memory_message = []
    for memory in memories:
        memory_data = {"role": memory["role"], "content": [{"type": "text", "text": memory["text"]}]}
        memory_message.append(memory_data)
        if memory["role"] == "user":
            grok_chat.append(user(memory["text"]))
        elif memory["role"] == "assistant":
            grok_chat.append(assistant(memory["text"]))

    # Add images to the prompt
    image_message = []
    for image_path in image_paths:
        image_base64 = dmu.encode_image_file(image_path)
        image_message.append(image(image_url=f"data:{_get_image_mime(image_path)};base64,{image_base64}"))

    # Build the user prompt
    user_prompt = [{"type": "text", "text": query}]# + image_message
    user_message = {"role": "user", "content": user_prompt}
    user_message = {"role": "user", "content": query}
    prompt = _sanitize_messages(memory_message + [user_message])
    grok_chat.append(user(_sanitize_text(query), *image_message))

    # Execute the model
    if stream_mode:
        for completion, chunk_completion in grok_chat.stream():
            response = chunk_completion.content
            yield str(prompt), response, chunk_completion
    else:
        completion = grok_chat.sample()
        response = completion.content
        yield str(prompt), response, completion

# Run Llama
def generate_response_T_llama(query, system_prompt, model, memories=[], image_paths=[], agent_tools={}, stream_mode=True):
    llama = _get_llama_client()

    # Build the system prompt
    system_message = [
        {"role": "system", "content": system_prompt}
    ]

    # Add memory to the prompt
    memory_message = []
    for memory in memories:
        memory_message.append({"role": memory["role"], "content": memory["text"]})

    # Add images to the prompt
    image_message = []
#    for image_path in image_paths:
#        image_base64 = dmu.encode_image_file(image_path)
#        image_message.append({"type": "image_url", "image_url": {"url": f"data:{_get_image_mime(image_path)};base64,{image_base64}"}})

    # Build the user prompt
    prompt = [{"type": "text", "text": query}] + image_message
    user_message = [{"role": "user", "content": prompt}]

    # Execute the model
    api_request_json = {
        "model": model["MODEL"],
        **model["PARAMETER"],
        "messages": system_message + memory_message + user_message,
        "max_tokens": 20000,
        "stream": False
    }
    completion = llama.run(api_request_json).json()

    response = completion["choices"][0]["message"]["content"]
    yield query, response, completion

# Image generation via Gemini (nano banana 2, etc.)
def generate_image_gemini(prompt, system_prompt, model, memories=[], image_paths=[], agent_tools={}, stream_mode=True):
    from google.genai import types
    gemini_client = _get_gemini_client()

    # Add memory to the prompt
    memory_message = []
    for memory in memories:
        if memory["role"] == "user":
            memory_message.append({"role": "user", "parts": [{"text": memory["text"]}]})
        elif memory["role"] == "assistant":
            memory_message.append({"role": "model", "parts": [{"text": memory["text"]}]})

    # Build the user prompt
    contents = memory_message + [{"role": "user", "parts": [{"text": prompt}]}]

    # Image-generation parameters (ImageConfig supports only aspect_ratio)
    aspect_ratio = model.get("PARAMETER", {}).get("aspect_ratio")

    completion = gemini_client.models.generate_content(
        model=model["MODEL"],
        contents=contents,
        config=types.GenerateContentConfig(
            response_modalities=["TEXT", "IMAGE"],
            **({"image_config": types.ImageConfig(aspect_ratio=aspect_ratio)} if aspect_ratio else {})
        )
    )

    # Save under the temp folder (always match the extension with the real format)
    def _ext_from_bytes(b, fallback_mime=""):
        # Detect the actual format from the bytes and return the extension
        try:
            import io as _io
            from PIL import Image as _PIL
            _fmt = (_PIL.open(_io.BytesIO(b)).format or "").lower()
            if _fmt == "jpeg":
                return "jpg"
            if _fmt in ("png", "gif", "webp", "bmp"):
                return _fmt
        except Exception:
            pass
        if fallback_mime:
            _m = fallback_mime.lower()
            if "jpeg" in _m or "jpg" in _m:
                return "jpg"
            for _e in ("png", "gif", "webp", "bmp"):
                if _e in _m:
                    return _e
        return "png"

    img_files = []
    _img_dir = _image_temp_dir()
    response_text = "Image generated."
    num = 0
    for part in completion.parts:
        if hasattr(part, "text") and part.text:
            response_text = part.text
            continue
        # Extract image bytes (prefer inline_data, otherwise via as_image())
        img_bytes = None
        mime_hint = ""
        if hasattr(part, "inline_data") and part.inline_data:
            try:
                _raw = part.inline_data.data
                # The SDK may yield raw bytes or a base64 string depending on the version; try both
                img_bytes = _raw if isinstance(_raw, (bytes, bytearray)) else base64.b64decode(_raw)
            except Exception:
                img_bytes = None
            mime_hint = getattr(part.inline_data, "mime_type", "") or ""
        if img_bytes is None and hasattr(part, "as_image"):
            try:
                _im = part.as_image()
                if _im is not None:
                    if hasattr(_im, "image_bytes") and _im.image_bytes:
                        img_bytes = _im.image_bytes
                        mime_hint = getattr(_im, "mime_type", "") or mime_hint
                    else:
                        # If it is a PIL Image, re-encode to PNG
                        import io as _io2
                        _buf = _io2.BytesIO()
                        _im.save(_buf, format="PNG")
                        img_bytes = _buf.getvalue()
                        mime_hint = "image/png"
            except Exception:
                pass
        if not img_bytes:
            continue
        _ext = _ext_from_bytes(img_bytes, mime_hint)
        img_file = _img_dir + f"{num}_gemini_image.{_ext}"
        with open(img_file, "wb") as f:
            f.write(img_bytes)
        img_files.append(img_file)
        num += 1

    completion_result = img_files if img_files else completion
    yield str(contents), response_text, completion_result


# Image generation for an insight
def generate_image_dalle(prompt, system_prompt, model, memories=[], image_paths=[], agent_tools={}, stream_mode=True):
    openai_client = _get_openai_client()

    # Build the system prompt
    system_message = [{"role": "system", "content": system_prompt}]

    # Build the user prompt
    user_message = [{"role": "user", "content": prompt}]

    # Add memory to the prompt
    memory_message = []
    for memory in memories:
        memory_message.append({"role": memory["role"], "content": memory["text"]})

    # Stringify the prompt (strip invalid characters)
    prompt_str = json.dumps(_sanitize_messages(memory_message + user_message), ensure_ascii=False).replace("\n", "").replace("\\", "")

    # Execute the image-generation model
    params = dict(model["PARAMETER"])
    if "output_format" not in params:
        params["output_format"] = "png"
    completion = openai_client.images.generate(
        model=model["MODEL"],
        prompt=prompt_str[:3000],
        **params
    )

    # Save under the temp folder
    img_files = []
    _img_dir = _image_temp_dir()
    num = 0
    ext = params.get("output_format", "png")
    for i, d in enumerate(completion.data):
        img_file = _img_dir + f"{num}_dalle.{ext}"
        with open(img_file, "wb") as f:
            f.write(base64.b64decode(d.b64_json))
        img_files.append(img_file)
        num = num + 1

    response = "Image generated."
    completion = img_files

    yield prompt_str, response, completion


# Speech (ENGINE.TTS). A generate_speech_* function takes the text, the engine
# entry and the voice (PERSONALITY.VOICE as resolved by DigiM_Speech) and
# returns (audio bytes, mime type); DigiM_Speech splits long text, joins the
# pieces and caches the file. Another provider is another function here.
def generate_speech_gemini(text, model, voice=None):
    """Gemini TTS with a prebuilt voice (VOICE.VOICE_NAME, else
    PARAMETER.voice_name). VOICE.STYLE is not sent: gemini-3.8-flash-tts takes
    no system instruction, and a style written into the text was read aloud
    with it in most tries."""
    from google.genai import types
    voice = voice or {}
    params = dict(model.get("PARAMETER") or {})
    voice_name = voice.get("VOICE_NAME") or params.pop("voice_name", None) or "Kore"
    params.pop("voice_name", None)
    timeout = model.get("TIMEOUT") or 60
    response = _get_gemini_client().models.generate_content(
        model=model["MODEL"],
        contents=_sanitize_text(text),
        config=types.GenerateContentConfig(
            response_modalities=["AUDIO"],
            speech_config=types.SpeechConfig(voice_config=types.VoiceConfig(
                prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=voice_name))),
            http_options=types.HttpOptions(timeout=int(timeout * 1000)),
            **params,
        ),
    )
    part = response.candidates[0].content.parts[0].inline_data
    return part.data, part.mime_type or ""


# Image generation on a provider that speaks the OpenAI Images API (Meta Muse
# Image and the like), with BASE_URL / API_KEY_ENV in the engine entry as for
# generate_response_T_openai_compatible. Attached images go to images.edit as
# references; without any, images.generate.
def generate_image_openai_compatible(prompt, system_prompt, model, memories=[], image_paths=[], agent_tools={}, stream_mode=True):
    base_url = str(model.get("BASE_URL") or "").strip().rstrip("/")
    if not base_url:
        raise ValueError(f"ENGINE {model.get('NAME', '')}: BASE_URL is required for generate_image_openai_compatible")
    client = _get_compat_client(base_url, _compat_api_key(model.get("API_KEY_ENV") or "OPENAI_API_KEY"),
                                model.get("TIMEOUT"))

    # Same prompt as generate_image_dalle: the conversation so far plus the request.
    user_message = [{"role": "user", "content": prompt}]
    memory_message = [{"role": m["role"], "content": m["text"]} for m in memories]
    prompt_str = json.dumps(_sanitize_messages(memory_message + user_message), ensure_ascii=False).replace("\n", "").replace("\\", "")

    params = dict(model.get("PARAMETER") or {})
    # PNG rather than a provider default such as WebP, which exports and
    # downstream viewers handle less reliably.
    params.setdefault("output_format", "png")
    refs = [p for p in (image_paths or []) if p and os.path.isfile(p)]
    if refs:
        files = [open(p, "rb") for p in refs]
        try:
            completion = client.images.edit(model=model["MODEL"], prompt=prompt_str[:3000],
                                             image=files if len(files) > 1 else files[0], **params)
        finally:
            for f in files:
                f.close()
    else:
        completion = client.images.generate(model=model["MODEL"], prompt=prompt_str[:3000], **params)

    img_files = []
    _img_dir = _image_temp_dir()
    ext = "jpg" if params["output_format"] == "jpeg" else params["output_format"]
    for num, d in enumerate(completion.data or []):
        if not getattr(d, "b64_json", None):
            continue
        img_file = _img_dir + f"{num}_image.{ext}"
        with open(img_file, "wb") as f:
            f.write(base64.b64decode(d.b64_json))
        img_files.append(img_file)

    yield prompt_str, "Image generated.", img_files


# Image generation via Azure OpenAI Service (DALL-E on Azure)
def generate_image_azure_dalle(prompt, system_prompt, model, memories=[], image_paths=[], agent_tools={}, stream_mode=True):
    params = dict(model.get("PARAMETER") or {})
    _api_version = params.pop("api_version", None)
    azure_client = _get_azure_openai_client(api_version=_api_version)

    system_message = [{"role": "system", "content": system_prompt}]
    user_message = [{"role": "user", "content": prompt}]

    memory_message = []
    for memory in memories:
        memory_message.append({"role": memory["role"], "content": memory["text"]})

    prompt_str = json.dumps(_sanitize_messages(memory_message + user_message), ensure_ascii=False).replace("\n", "").replace("\\", "")

    if "output_format" not in params:
        params["output_format"] = "png"
    completion = azure_client.images.generate(
        model=model["MODEL"],   # On Azure this is the deployment name
        prompt=prompt_str[:3000],
        **params,
    )

    img_files = []
    _img_dir = _image_temp_dir()
    num = 0
    ext = params.get("output_format", "png")
    for i, d in enumerate(completion.data):
        img_file = _img_dir + f"{num}_azure_dalle.{ext}"
        with open(img_file, "wb") as f:
            f.write(base64.b64decode(d.b64_json))
        img_files.append(img_file)
        num += 1

    response = "Image generated."
    yield prompt_str, response, img_files


# Image generation via xAI (Grok Imagine)
# Posted over REST rather than through xai_sdk: the pinned SDK (1.2.0) can only
# express prompt / model / n / user / format, while the endpoint also takes
# aspect_ratio and resolution. The API rejects `size` outright and silently
# ignores any other unknown key, so DALL-E leftovers are dropped with a warning
# instead of failing the turn (or being quietly ineffective).
_XAI_IMAGE_URL = "https://api.x.ai/v1/images/generations"
# aspect_ratio: 1:1 / 3:4 / 4:3 / 9:16 / 16:9 / 2:3 / 3:2 / 9:19.5 / 19.5:9 /
#               9:20 / 20:9 / 1:2 / 2:1 / 21:9 / 5:2 / auto
# resolution:   1k / 1.5k / 2k      n: 1-10      response_format: url / b64_json
_XAI_IMAGE_UNSUPPORTED = ("size", "quality", "style", "output_format")


def generate_image_grok(prompt, system_prompt, model, memories=[], image_paths=[], agent_tools={}, stream_mode=True):
    import requests

    # Build the system prompt
    system_message = [{"role": "system", "content": system_prompt}]

    # Build the user prompt
    user_message = [{"role": "user", "content": prompt}]

    # Add memory to the prompt
    memory_message = []
    for memory in memories:
        memory_message.append({"role": memory["role"], "content": memory["text"]})

    # Stringify the prompt (strip invalid characters)
    prompt_str = json.dumps(_sanitize_messages(memory_message + user_message), ensure_ascii=False).replace("\n", "").replace("\\", "")

    params = dict(model.get("PARAMETER") or {})
    # Kept for engines written against the earlier SDK-based implementation.
    _legacy_format = params.pop("image_format", None)
    if _legacy_format and "response_format" not in params:
        params["response_format"] = "b64_json" if _legacy_format == "base64" else _legacy_format
    _dropped = [k for k in list(params) if k in _XAI_IMAGE_UNSUPPORTED]
    for k in _dropped:
        params.pop(k)
    if _dropped:
        logger.warning(f"generate_image_grok: PARAMETER keys not supported by the xAI image API ignored: {sorted(_dropped)}")
    params.setdefault("response_format", "b64_json")

    body = {"model": model["MODEL"], "prompt": prompt_str[:3000]}
    body.update(params)
    res = requests.post(
        _XAI_IMAGE_URL,
        headers={"Authorization": f"Bearer {xai_api_key}", "Content-Type": "application/json"},
        json=body,
        timeout=600,
    )
    if res.status_code >= 400:
        # The body names the offending field and its allowed values, which is
        # the only hint the operator gets in the UI.
        raise RuntimeError(f"xAI image generation failed ({res.status_code}): {res.text[:500]}")

    # Save under the temp folder. The API picks the encoding, so take it from
    # the bytes rather than assuming PNG.
    img_files = []
    _img_dir = _image_temp_dir()
    for num, item in enumerate(res.json().get("data") or []):
        if item.get("b64_json"):
            image_data = base64.b64decode(item["b64_json"])
        else:
            image_res = requests.get(item["url"], timeout=120)
            image_res.raise_for_status()
            image_data = image_res.content
        ext = "png" if image_data[:8] == b"\x89PNG\r\n\x1a\n" else "jpg"
        img_file = _img_dir + f"{num}_grok.{ext}"
        with open(img_file, "wb") as f:
            f.write(image_data)
        img_files.append(img_file)

    response = "Image generated."
    completion = img_files

    yield prompt_str, response, completion
