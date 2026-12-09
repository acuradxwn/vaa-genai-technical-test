import logging
import os
import re
from functools import lru_cache
from html import escape
from pathlib import Path
from time import perf_counter

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from openai import OpenAI, OpenAIError
from pydantic import ValidationError

from .data import help_content
from .prompt import FALLBACK, SYSTEM_PROMPT, generate_prompt
from .safety import safety_reply
from .schemas import HelpResponse, TravelQuery
from .vector_store import VectorStoreService


project_dir = Path(__file__).resolve().parents[1]
load_dotenv(project_dir / ".env")
load_dotenv(project_dir.parent / ".env")
app = FastAPI(title="Travel Help Assistant")
frontend_dir = project_dir / "web" / "dist"
app.mount("/chat/assets", StaticFiles(directory=frontend_dir / "assets", check_dir=False), name="chat-assets")
logger = logging.getLogger(__name__)
BAGGAGE_CLARIFICATION = (
    "Do you mean the baggage included with your ticket, "
    "or the cost of adding an extra bag?"
)


BAGGAGE_COST_QUESTION = re.compile(
    r"(?:is there|do (?:i|we|you) (?:get|offer)) (?:any )?(?:free|complimentary) "
    r"(?:baggage|luggage|bags?)"
    r"|(?:is|are) (?:baggage|luggage|bags?) (?:free|complimentary)"
    r"|(?:free|complimentary) (?:baggage|luggage|bags?)"
)
CONTEXTUAL_FOLLOW_UP = re.compile(
    r"^(?:and )?(?:what if|what about|how much|can i|does|do|is|are|will)\b"
    r".*\b(?:it|that|they|them|those|this one|that one)\b"
    r"|^(?:what about |and )?\d+(?:\.\d+)?\s*(?:kg|lb|lbs)\s*[?!.]*$",
    re.IGNORECASE,
)
BAGGAGE_OPTIONS = (
    "What baggage is included with an international ticket?",
    "What does it cost to add an extra bag?",
)


@lru_cache
def get_services(api_key):
    client = OpenAI(api_key=api_key, timeout=20.0)
    return client, VectorStoreService(
        client,
        os.getenv("OPENAI_EMBEDDING_MODEL", "text-embedding-3-small"),
        cache_path=project_dir / ".cache" / "help-index.json",
    )


@app.post("/help-assistant", response_model=HelpResponse)
def help_assistant(query: TravelQuery):
    safety_answer = safety_reply(query.query)
    if safety_answer:
        return HelpResponse(answer=safety_answer, sources=[])

    question = " ".join(re.findall(r"[a-z]+", query.query.lower()))
    if question in {"hello", "hi", "hey", "hi there", "hello there", "hey there",
                    "good morning", "good afternoon", "good evening"}:
        return HelpResponse(
            answer="Hi! I can help with baggage, check-in, and booking questions. "
                   "What would you like to know?",
            sources=[],
        )

    if BAGGAGE_COST_QUESTION.fullmatch(question):
        return HelpResponse(
            answer=BAGGAGE_CLARIFICATION,
            follow_up_questions=list(BAGGAGE_OPTIONS),
            sources=[],
        )

    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise HTTPException(503, "Set OPENAI_API_KEY to enable the help assistant.")

    try:
        client, store = get_services(api_key)
        previous_question = (
            query.previous_question if CONTEXTUAL_FOLLOW_UP.search(query.query) else None
        )
        search_query = (
            f"{previous_question}\n{query.query}" if previous_question else query.query
        )
        matches = store.search(search_query)
        if not matches:
            return HelpResponse(answer=FALLBACK, sources=[])

        chunks = [chunk for _, chunk in matches]
        generation_started = perf_counter()
        completion = client.chat.completions.create(
            model=os.getenv("OPENAI_CHAT_MODEL", "gpt-4o-mini"),
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {
                    "role": "user",
                    "content": generate_prompt(query.query, chunks, previous_question),
                },
            ],
            response_format={"type": "json_object"},
            max_completion_tokens=350,
        )
        logging.getLogger("uvicorn.error").info(
            "Help answer generation: %.1f ms",
            (perf_counter() - generation_started) * 1000,
        )
        content = completion.choices[0].message.content
        if not content:
            return HelpResponse(answer=FALLBACK, sources=[])

        result = HelpResponse.model_validate_json(content)
    except (OpenAIError, ValidationError) as error:
        logger.warning("Help assistant request failed (%s)", type(error).__name__)
        raise HTTPException(502, "The answer service is temporarily unavailable.") from error

    scores = {}
    titles = {}
    for score, chunk in matches:
        scores.setdefault(chunk.source_id, score)
        titles.setdefault(chunk.source_id, chunk.title)
    sources = list(dict.fromkeys(result.sources))
    if not result.answer.strip() or not sources or any(source not in scores for source in sources):
        return HelpResponse(answer=FALLBACK, sources=[])
    # Confidence reports retrieval similarity, not probability of correctness.
    return HelpResponse(
        answer=result.answer,
        sources=sources,
        source_titles={source: titles[source] for source in sources},
        confidence=round(min(1.0, max(scores[source] for source in sources)), 3),
        context_question=previous_question or query.query,
    )


@app.get("/help-articles/{source_id}", response_class=HTMLResponse, include_in_schema=False)
def read_help_article(source_id: str):
    article = next((entry for entry in help_content if entry["id"] == source_id), None)
    if article is None:
        raise HTTPException(404, "Help article not found.")
    title = escape(article["title"])
    content = escape(article["content"])
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title} | Travel Help Assistant</title>
<style>
  html {{ color-scheme: light dark; }}
  body {{ max-width: 42rem; margin: 4rem auto; padding: 0 1.25rem;
          font: 1.125rem/1.65 system-ui, sans-serif; }}
  h1 {{ border-top: .25rem solid #ED1A37; padding-top: 1rem; line-height: 1.2; }}
</style>
</head>
<body>
<main>
  <a href="/chat">Travel Help Assistant</a>
  <h1>{title}</h1>
  <p>Source from the sample help content</p>
  <p>{content}</p>
</main>
</body>
</html>"""


@app.get("/chat", include_in_schema=False)
def chat_page():
    index = frontend_dir / "index.html"
    if not index.is_file():
        index = Path(__file__).with_name("chatbot-ui.html")
    return FileResponse(index, media_type="text/html", headers={"Cache-Control": "no-cache"})


@app.get("/")
def read_root():
    return {"message": "Travel Assistant API is running"}


@app.get("/health")
def health_check():
    return {"status": "healthy"}
