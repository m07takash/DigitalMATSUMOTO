"""Tool plugin: web search across Perplexity / OpenAI / AzureOpenAI / Google / Claude.

Migrated from DigiM_Tool.py — see that file for the historical implementation.

The generic `WebSearch(...)` dispatcher reads engine= kwarg (or args.engine via
`_websearch_dispatch`), then routes through `WEB_SEARCH_ENGINES`. Cfg-driven
call sites in DigiM_Execute keep passing `engine=` explicitly via
`call_function_by_name`; LLM-driven SKILL/Thinking picks specify the engine
via args.engine on the JSON tool_call.
"""
import os

import requests
from dotenv import load_dotenv

import DigiM_Util as dmu
import DigiM_ToolRegistry as dmtr
import DigiM_Guardrail as dmg


_INPUT_TEXT = {
    "type": "string",
    "description": "Free-form text — typically the user's query or relevant input for this tool.",
}


# ----- the text that actually gets searched ----------------------------------
# Composing it is this tool's job, not the executor's: the built-in path,
# Thinking's preview search and a WebSearch SKILL must produce the SAME string
# or the preview cache stops matching and the turn pays for two searches.
def build_web_search_text(query, thinking_query="", digest_text="",
                           situation_prompt="", situation_support=""):
    """Search text shared by the built-in web search, Thinking's preview search
    and WebSearch SKILLs.

    Every path carries the situation and a date anchor — engines resolve
    "yesterday" / "recently" against their own idea of today otherwise — and
    the paths must agree byte-for-byte for the preview cache to be reused.
    """
    ref = ""
    if digest_text:
        # The digest carries the speakers' judgements; searched for as they
        # stand, they come back as if the web had confirmed them.
        ref += ("\n\n[参考]これまでの会話（用語や指示語を補うためだけのもの。"
                "ここにある意見や評価は引き継がない）:\n" + dmu.strip_digest_header(digest_text))
    if situation_prompt:
        ref += "\n\n[参考]今の状況:\n" + situation_prompt
    if thinking_query:
        text = ("検索して欲しい内容:\n" + thinking_query
                + "\n\n[参考]元の質問（質問には答えず、関連する事実だけを集める）:\n" + query + ref)
    elif ref:
        text = "検索して欲しい内容:\n" + query + ref
    else:
        text = query
    return text + _date_note(situation_support)


# The search step only gathers material; the agent does the thinking. Asked
# "what do you think of X", an engine answers with its own opinion, and that
# opinion then reaches the agent as evidence.
_OBJECTIVE_INSTRUCTION = (
    "あなたの役割は、Web上の関連情報を客観的に集めて伝えることです。\n"
    "- 書くのは、報道・公表された事実だけ（出来事、日時、数値、発言者と発言内容、発表元）。\n"
    "- あなた自身の意見、評価、予測、助言、結論は書かない。入力が意見や判断を求めていても、それには答えず、判断の材料になる事実を集める。\n"
    "- 記事や専門家の見解・予測を載せるときは、誰の見解かを必ず書く。\n"
    "- 情報源どうしで食い違う点は、どちらかに寄せず両方を書く。\n"
    "- 情報が十分か不十分かの判定や、追加調査の提案はしない。\n"
    "- 媒体名と、分かる範囲で公開日時を書く。"
)


def _search_system_prompt(configured: str) -> str:
    return f"{configured}\n{_OBJECTIVE_INSTRUCTION}" if configured else _OBJECTIVE_INSTRUCTION


def _date_note(situation_support: str) -> str:
    """Date anchor appended to every web-search query.

    Search engines resolve "last week" / "recently" against their own idea of
    the current date, so without this a question about the past week comes
    back with months-old articles.
    """
    import re as _re_d
    m = _re_d.search(r"(\d{4})/(\d{2})/(\d{2})", situation_support or "")
    if not m:
        return ""
    return (f"\n\n[重要]今日の日付は {m.group(1)}年{m.group(2)}月{m.group(3)}日 です。"
            f"「先週」「最近」などの相対表現はこの日付を基準に解釈し、"
            f"この日付より新しい情報は存在しない点に注意してください。")


# ----- engine implementations ------------------------------------------------

# Web search (Perplexity AI)
def WebSearch_PerplexityAI(service_info, user_info, session_id, session_name, agent_file,
                           input, import_contents=[], add_info={}):
    # Outbound guardrail: the query is built from the user's chat input, so
    # redact secrets/PII before it reaches this third-party API. Applied per
    # engine (not just in the dispatcher) because each engine is also
    # registered as its own tool and can be invoked directly.
    input, _guard_findings, _guard_blocked = dmg.guard_web_query(input)
    if _guard_blocked:
        return service_info, user_info, dmg.block_message(_guard_findings), []

    if os.path.exists("system.env"):
        load_dotenv("system.env")
    api_key = os.getenv("PERPLEXITY_API_KEY")

    system_setting_dict = dmu.read_yaml_file("setting.yaml")
    url = system_setting_dict["PERPLEXITY_URL"]
    model = system_setting_dict["PERPLEXITY_MODEL"]
    system_prompt = system_setting_dict["PERPLEXITY_SYSTEM_PROMPT"]
    user_prompt = system_setting_dict["PERPLEXITY_USER_PROMPT"]
    max_tokens = system_setting_dict["PERPLEXITY_MAX_TOKENS"]
    reasoning_effort = system_setting_dict["PERPLEXITY_REASONING_EFFORT"]

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": _search_system_prompt(system_prompt)},
            {
                "role": "user",
                "content": user_prompt + "\n" + input,
                "max_tokens": max_tokens,
                "reasoning_effort": reasoning_effort,
            },
        ],
    }

    results = requests.post(url, json=payload, headers=headers)
    response = results.json()["choices"][0]["message"]["content"]
    export_contents = results.json()["search_results"]

    return service_info, user_info, response, export_contents


# Web search (OpenAI web_search)
def WebSearch_OpenAI(service_info, user_info, session_id, session_name, agent_file,
                     input, import_contents=[], add_info={}):
    # Outbound guardrail: the query is built from the user's chat input, so
    # redact secrets/PII before it reaches this third-party API. Applied per
    # engine (not just in the dispatcher) because each engine is also
    # registered as its own tool and can be invoked directly.
    input, _guard_findings, _guard_blocked = dmg.guard_web_query(input)
    if _guard_blocked:
        return service_info, user_info, dmg.block_message(_guard_findings), []

    from openai import OpenAI
    if os.path.exists("system.env"):
        load_dotenv("system.env")
    api_key = os.getenv("OPENAI_API_KEY")

    system_setting_dict = dmu.read_yaml_file("setting.yaml")
    system_prompt = system_setting_dict.get("OPENAI_SEARCH_SYSTEM_PROMPT", "Be precise and concise.")
    user_prompt = system_setting_dict.get("OPENAI_SEARCH_USER_PROMPT", "以下の入力に基づいて、関連する情報を提供してください。")
    model = system_setting_dict.get("OPENAI_SEARCH_MODEL", "gpt-4.1-mini")

    client = OpenAI(api_key=api_key)
    response = client.responses.create(
        model=model,
        tools=[{"type": "web_search_preview"}],
        input=user_prompt + "\n" + input,
        instructions=_search_system_prompt(system_prompt),
    )

    response_text = ""
    export_urls = []
    for item in response.output:
        if item.type == "message":
            for content in item.content:
                if hasattr(content, "text"):
                    response_text += content.text
                    if hasattr(content, "annotations"):
                        for ann in content.annotations:
                            if hasattr(ann, "url"):
                                export_urls.append({"url": ann.url, "title": getattr(ann, "title", "")})

    return service_info, user_info, response_text, export_urls


# Web search (Azure OpenAI Service — Responses API with web_search_preview)
def WebSearch_AzureOpenAI(service_info, user_info, session_id, session_name, agent_file,
                          input, import_contents=[], add_info={}):
    # Outbound guardrail: the query is built from the user's chat input, so
    # redact secrets/PII before it reaches this third-party API. Applied per
    # engine (not just in the dispatcher) because each engine is also
    # registered as its own tool and can be invoked directly.
    input, _guard_findings, _guard_blocked = dmg.guard_web_query(input)
    if _guard_blocked:
        return service_info, user_info, dmg.block_message(_guard_findings), []

    from openai import AzureOpenAI
    if os.path.exists("system.env"):
        load_dotenv("system.env")
    api_key       = os.getenv("AZURE_OPENAI_API_KEY")
    azure_endpoint = os.getenv("AZURE_OPENAI_ENDPOINT")
    # Web search via the Responses API requires a recent preview api-version;
    # honour a per-engine override, fall back to the project default.
    api_version   = os.getenv("AZURE_OPENAI_SEARCH_API_VERSION") \
                        or os.getenv("AZURE_OPENAI_API_VERSION", "2024-12-01-preview")

    system_setting_dict = dmu.read_yaml_file("setting.yaml")
    system_prompt = system_setting_dict.get("AZURE_OPENAI_SEARCH_SYSTEM_PROMPT", "Be precise and concise.")
    user_prompt   = system_setting_dict.get("AZURE_OPENAI_SEARCH_USER_PROMPT", "以下の入力に基づいて、関連する情報を提供してください。")
    # NB: for Azure, this is the *deployment name*, not the base model id.
    model         = system_setting_dict.get("AZURE_OPENAI_SEARCH_MODEL", "gpt-5.4-mini")

    client = AzureOpenAI(
        api_key=api_key,
        azure_endpoint=azure_endpoint,
        api_version=api_version,
    )
    response = client.responses.create(
        model=model,
        tools=[{"type": "web_search"}],
        input=user_prompt + "\n" + input,
        instructions=_search_system_prompt(system_prompt),
    )

    response_text = ""
    export_urls = []
    for item in response.output:
        if item.type == "message":
            for content in item.content:
                if hasattr(content, "text"):
                    response_text += content.text
                    if hasattr(content, "annotations"):
                        for ann in content.annotations:
                            if hasattr(ann, "url"):
                                export_urls.append({"url": ann.url, "title": getattr(ann, "title", "")})

    return service_info, user_info, response_text, export_urls


# Web search (Amazon Bedrock hosted Web Search — Responses API on bedrock-mantle)
def WebSearch_Bedrock(service_info, user_info, session_id, session_name, agent_file,
                      input, import_contents=[], add_info={}):
    # Outbound guardrail: the query is built from the user's chat input, so
    # redact secrets/PII before it reaches this third-party API. Applied per
    # engine (not just in the dispatcher) because each engine is also
    # registered as its own tool and can be invoked directly.
    input, _guard_findings, _guard_blocked = dmg.guard_web_query(input)
    if _guard_blocked:
        return service_info, user_info, dmg.block_message(_guard_findings), []

    from openai import OpenAI
    if os.path.exists("system.env"):
        load_dotenv("system.env")
    api_key = os.getenv("AWS_BEARER_TOKEN_BEDROCK") or os.getenv("BEDROCK_API_KEY")
    if not api_key:
        # Without this the OpenAI SDK falls back to OPENAI_API_KEY and posts an
        # OpenAI key to Bedrock, which comes back as an opaque 401.
        raise ValueError(
            "AWS_BEARER_TOKEN_BEDROCK (or BEDROCK_API_KEY) is not set; "
            "required for the Bedrock web-search engine")
    # Web Search is strictly regional and lives in a subset of the Regions that
    # serve inference, so it gets its own override.
    region = os.getenv("BEDROCK_SEARCH_REGION") or os.getenv("BEDROCK_REGION", "us-west-2")

    system_setting_dict = dmu.read_yaml_file("setting.yaml")
    system_prompt = system_setting_dict.get("BEDROCK_SEARCH_SYSTEM_PROMPT", "Be precise and concise.")
    user_prompt = system_setting_dict.get("BEDROCK_SEARCH_USER_PROMPT", "以下の入力に基づいて、関連する情報を提供してください。")
    model = system_setting_dict.get("BEDROCK_SEARCH_MODEL", "openai.gpt-5.6-terra")
    context_size = system_setting_dict.get("BEDROCK_SEARCH_CONTEXT_SIZE", "medium")
    # Fetch reaches the live web only when the caller also holds
    # bedrock-websearch:ExternalWebAccess. Leaving the API default of true
    # without that permission makes every Fetch fail its authorization check
    # (silently — the request still returns 200 off Search observations), so
    # this is off unless deliberately turned on. Off also keeps the query
    # inside the AWS boundary, which matches the guardrail above.
    external_web_access = bool(system_setting_dict.get("BEDROCK_SEARCH_EXTERNAL_WEB_ACCESS", False))
    # Server-side tools are served by bedrock-mantle only, and that endpoint
    # puts the OpenAI models under /openai/v1 rather than /v1.
    base_url = (system_setting_dict.get("BEDROCK_SEARCH_BASE_URL")
                or f"https://bedrock-mantle.{region}.api.aws/openai/v1")

    web_search_tool = {
        "type": "web_search",
        "search_context_size": context_size,
        "external_web_access": external_web_access,
    }
    _domains = system_setting_dict.get("BEDROCK_SEARCH_ALLOWED_DOMAINS") or []
    if _domains:
        web_search_tool["filters"] = {"allowed_domains": list(_domains)}

    client = OpenAI(base_url=base_url, api_key=api_key)
    response = client.responses.create(
        model=model,
        tools=[web_search_tool],
        input=user_prompt + "\n" + input,
        instructions=_search_system_prompt(system_prompt),
        store=False,
    )

    response_text = ""
    export_urls = []
    seen_urls = set()
    for item in response.output:
        if item.type == "message":
            for content in item.content:
                if hasattr(content, "text"):
                    response_text += content.text
                    for ann in (getattr(content, "annotations", None) or []):
                        url = getattr(ann, "url", None)
                        if url and url not in seen_urls:
                            seen_urls.add(url)
                            export_urls.append({"url": url, "title": getattr(ann, "title", "") or ""})

    return service_info, user_info, response_text, export_urls


# Web search (Google Grounding Search)
def WebSearch_Google(service_info, user_info, session_id, session_name, agent_file,
                     input, import_contents=[], add_info={}):
    # Outbound guardrail: the query is built from the user's chat input, so
    # redact secrets/PII before it reaches this third-party API. Applied per
    # engine (not just in the dispatcher) because each engine is also
    # registered as its own tool and can be invoked directly.
    input, _guard_findings, _guard_blocked = dmg.guard_web_query(input)
    if _guard_blocked:
        return service_info, user_info, dmg.block_message(_guard_findings), []

    from google import genai
    from google.genai import types
    if os.path.exists("system.env"):
        load_dotenv("system.env")
    api_key = os.getenv("GEMINI_API_KEY")

    system_setting_dict = dmu.read_yaml_file("setting.yaml")
    user_prompt = system_setting_dict.get("GOOGLE_SEARCH_USER_PROMPT", "以下の入力に基づいて、関連する情報を提供してください。")
    model = system_setting_dict.get("GOOGLE_SEARCH_MODEL", "gemini-3.5-flash")

    client = genai.Client(api_key=api_key)
    response = client.models.generate_content(
        model=model,
        contents=user_prompt + "\n" + input,
        config=types.GenerateContentConfig(
            system_instruction=_search_system_prompt(""),
            tools=[types.Tool(google_search=types.GoogleSearch())],
        ),
    )

    response_text = response.text if response.text else ""
    export_urls = []
    if response.candidates and response.candidates[0].grounding_metadata:
        gm = response.candidates[0].grounding_metadata
        if gm.grounding_chunks:
            for chunk in gm.grounding_chunks:
                if hasattr(chunk, "web") and chunk.web:
                    export_urls.append({"url": chunk.web.uri, "title": chunk.web.title or ""})

    return service_info, user_info, response_text, export_urls


# Web search (Anthropic Claude server-side web_search tool)
def WebSearch_Claude(service_info, user_info, session_id, session_name, agent_file,
                     input, import_contents=[], add_info={}):
    # Outbound guardrail: the query is built from the user's chat input, so
    # redact secrets/PII before it reaches this third-party API. Applied per
    # engine (not just in the dispatcher) because each engine is also
    # registered as its own tool and can be invoked directly.
    input, _guard_findings, _guard_blocked = dmg.guard_web_query(input)
    if _guard_blocked:
        return service_info, user_info, dmg.block_message(_guard_findings), []

    import anthropic
    if os.path.exists("system.env"):
        load_dotenv("system.env")
    api_key = os.getenv("ANTHROPIC_API_KEY")

    system_setting_dict = dmu.read_yaml_file("setting.yaml")
    model = system_setting_dict.get("CLAUDE_SEARCH_MODEL", "claude-sonnet-4-6")
    user_prompt = system_setting_dict.get("CLAUDE_SEARCH_USER_PROMPT", "以下の入力に基づいて、関連する情報を提供してください。")
    system_prompt = system_setting_dict.get("CLAUDE_SEARCH_SYSTEM_PROMPT", "Be precise and concise.")
    max_tokens = system_setting_dict.get("CLAUDE_SEARCH_MAX_TOKENS", 4096)

    client = anthropic.Anthropic(api_key=api_key)
    response = client.messages.create(
        model=model,
        max_tokens=max_tokens,
        system=_search_system_prompt(system_prompt),
        tools=[{"type": "web_search_20260209", "name": "web_search"}],
        messages=[{"role": "user", "content": user_prompt + "\n" + input}],
    )

    response_text = ""
    export_urls = []
    seen_urls = set()
    for block in response.content:
        if getattr(block, "type", None) == "text":
            response_text += getattr(block, "text", "") or ""
            for citation in (getattr(block, "citations", None) or []):
                url = getattr(citation, "url", None)
                title = getattr(citation, "title", "") or ""
                if url and url not in seen_urls:
                    seen_urls.add(url)
                    export_urls.append({"url": url, "title": title})

    return service_info, user_info, response_text, export_urls


# ----- dispatch -------------------------------------------------------------

WEB_SEARCH_ENGINES = {
    "Perplexity": WebSearch_PerplexityAI,
    "OpenAI": WebSearch_OpenAI,
    "AzureOpenAI": WebSearch_AzureOpenAI,
    "Bedrock": WebSearch_Bedrock,
    "Google": WebSearch_Google,
    "Claude": WebSearch_Claude,
}


def WebSearch(service_info, user_info, session_id, session_name, agent_file,
              input, import_contents=[], add_info={}, engine="Perplexity"):
    func = WEB_SEARCH_ENGINES.get(engine, WebSearch_PerplexityAI)
    return func(service_info, user_info, session_id, session_name, agent_file, input, import_contents, add_info)


# Registry wrapper: lets the LLM specify the engine via args.engine, and accepts
# an explicit engine= kwarg for code-driven callers (e.g. cfg-driven path).
def _websearch_dispatch(service_info, user_info, session_id, session_name,
                        agent_file, input, import_contents=[], add_info={}, engine=None):
    if engine is None:
        engine = (add_info or {}).get("engine", "Perplexity")
    return WebSearch(service_info, user_info, session_id, session_name,
                     agent_file, input, import_contents, add_info, engine=engine)


# ----- registrations --------------------------------------------------------

dmtr.register_tool(
    "WebSearch",
    description=(
        "Run a web search via the engine specified in args.engine "
        "('Perplexity' | 'OpenAI' | 'AzureOpenAI' | 'Bedrock' | 'Google' | 'Claude'; default Perplexity). "
        "Use when the question requires up-to-date information from the open web."
    ),
    schema={
        "type": "object",
        "properties": {
            "input": _INPUT_TEXT,
            "engine": {
                "type": "string",
                "enum": ["Perplexity", "OpenAI", "AzureOpenAI", "Bedrock", "Google", "Claude"],
                "description": "Which web-search backend to use.",
                "default": "Perplexity",
            },
        },
        "required": ["input"],
    },
    func=_websearch_dispatch,
    example="/WebSearch 2026 Super Bowl の優勝チーム",
)

dmtr.register_tool(
    "WebSearch_PerplexityAI",
    description="Web search via Perplexity AI. Prefer the generic 'WebSearch' tool unless a specific engine is required.",
    schema={"type": "object", "properties": {"input": _INPUT_TEXT}, "required": ["input"]},
    func=WebSearch_PerplexityAI,
    example="/WebSearch_PerplexityAI 最新のRAG論文まとめ",
)

dmtr.register_tool(
    "WebSearch_OpenAI",
    description="Web search via the OpenAI web_search tool. Prefer the generic 'WebSearch' tool unless a specific engine is required.",
    schema={"type": "object", "properties": {"input": _INPUT_TEXT}, "required": ["input"]},
    func=WebSearch_OpenAI,
    example="/WebSearch_OpenAI OpenAI GPTシリーズの最新動向",
)

dmtr.register_tool(
    "WebSearch_AzureOpenAI",
    description="Web search via Azure OpenAI Service (Responses API + web_search_preview tool). Uses AZURE_OPENAI_* env vars. Prefer the generic 'WebSearch' tool unless a specific engine is required.",
    schema={"type": "object", "properties": {"input": _INPUT_TEXT}, "required": ["input"]},
    func=WebSearch_AzureOpenAI,
    example="/WebSearch_AzureOpenAI Azure OpenAI Service の最新リージョン",
)

dmtr.register_tool(
    "WebSearch_Bedrock",
    description="Web search via the Amazon Bedrock hosted Web Search tool (Responses API on bedrock-mantle). Uses AWS_BEARER_TOKEN_BEDROCK / BEDROCK_SEARCH_* settings. Prefer the generic 'WebSearch' tool unless a specific engine is required.",
    schema={"type": "object", "properties": {"input": _INPUT_TEXT}, "required": ["input"]},
    func=WebSearch_Bedrock,
    example="/WebSearch_Bedrock Amazon Bedrock の最新モデル",
)

dmtr.register_tool(
    "WebSearch_Google",
    description="Web search via Google Grounding Search (Gemini). Prefer the generic 'WebSearch' tool unless a specific engine is required.",
    schema={"type": "object", "properties": {"input": _INPUT_TEXT}, "required": ["input"]},
    func=WebSearch_Google,
    example="/WebSearch_Google site:arxiv.org RAG citation",
)

dmtr.register_tool(
    "WebSearch_Claude",
    description="Web search via the Anthropic Claude server-side web_search tool. Prefer the generic 'WebSearch' tool unless a specific engine is required.",
    schema={"type": "object", "properties": {"input": _INPUT_TEXT}, "required": ["input"]},
    func=WebSearch_Claude,
    example="/WebSearch_Claude AI政策の最新動向",
)
