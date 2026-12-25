"""Example LLM service: one protected endpoint, a health check and metrics."""

import json
import os
import secrets
import time
from typing import Annotated, Any

import anthropic
from fastapi import Depends, FastAPI, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field

MODEL = "claude-opus-5-6"
NAMESPACE = "LLMService"


class Question(BaseModel):
    question: str = Field(min_length=1, max_length=10_000)


def emit_metrics(outcome: str, seconds: float, input_tokens: int = 0, output_tokens: int = 0):
    """Print one log line that CloudWatch also turns into metrics (embedded metric format).

    Questions and answers are deliberately not logged.
    """
    units = {"Latency": "Milliseconds", "InputTokens": "Count", "OutputTokens": "Count",
             "Failures": "Count"}
    line = {
        "_aws": {
            "Timestamp": int(time.time() * 1000),
            "CloudWatchMetrics": [
                {
                    "Namespace": NAMESPACE,
                    "Dimensions": [["Service"]],
                    "Metrics": [{"Name": name, "Unit": unit} for name, unit in units.items()],
                }
            ],
        },
        "Service": os.environ.get("SERVICE_NAME", "local"),
        "Latency": round(seconds * 1000),
        "InputTokens": input_tokens,
        "OutputTokens": output_tokens,
        "Failures": int(outcome != "ok"),
        "outcome": outcome,
    }
    print(json.dumps(line), flush=True)


def create_app(client: anthropic.AsyncAnthropic | None = None) -> FastAPI:
    token = os.environ.get("APP_TOKEN", "")
    if len(token) < 20:
        raise RuntimeError("APP_TOKEN must be set to at least 20 characters")
    client = client or anthropic.AsyncAnthropic(timeout=100, max_retries=1)
    app = FastAPI(title="LLM service")

    def authenticate(
        header: Annotated[
            HTTPAuthorizationCredentials | None, Depends(HTTPBearer(auto_error=False))
        ],
    ) -> None:
        given = header.credentials if header else ""
        if not secrets.compare_digest(given.encode(), token.encode()):
            raise HTTPException(401, "Missing or wrong token", {"WWW-Authenticate": "Bearer"})

    @app.get("/health")
    async def health() -> dict[str, str]:
        # Doesn't call the model: an outage there shouldn't make the load
        # balancer restart containers that are working.
        return {"status": "ok"}

    @app.post("/v1/ask", dependencies=[Depends(authenticate)])
    async def ask(body: Question) -> dict[str, Any]:
        started = time.monotonic()
        try:
            message = await client.messages.create(
                model=MODEL,
                max_tokens=8000,
                output_config={"effort": "low"},
                messages=[{"role": "user", "content": body.question}],
            )
        except anthropic.APIError as exc:
            emit_metrics(type(exc).__name__, time.monotonic() - started)
            raise HTTPException(502, "The model couldn't answer") from exc
        complete = message.stop_reason == "end_turn"
        emit_metrics(
            "ok" if complete else str(message.stop_reason),
            time.monotonic() - started,
            message.usage.input_tokens,
            message.usage.output_tokens,
        )
        if not complete:
            raise HTTPException(502, "The model didn't give a complete answer")
        return {"answer": "".join(b.text for b in message.content if b.type == "text")}

    return app
