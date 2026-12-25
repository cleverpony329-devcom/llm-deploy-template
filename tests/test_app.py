import json

import anthropic
import httpx2
import pytest
from fastapi.testclient import TestClient

from app.main import create_app

TOKEN = "test-token-that-is-long-enough"


@pytest.fixture
def service(monkeypatch):
    monkeypatch.setenv("APP_TOKEN", TOKEN)

    def make(status=200, stop_reason="end_turn"):
        def upstream(request):
            if status != 200:
                error = {"type": "error", "error": {"type": "api_error", "message": "secret"}}
                return httpx2.Response(status, json=error)
            body = {
                "id": "msg_1",
                "type": "message",
                "role": "assistant",
                "model": "m",
                "content": [{"type": "text", "text": "Blue"}],
                "stop_reason": stop_reason,
                "stop_sequence": None,
                "usage": {"input_tokens": 7, "output_tokens": 3},
            }
            return httpx2.Response(200, json=body)

        http = anthropic.DefaultAsyncHttpxClient(transport=httpx2.MockTransport(upstream))
        client = anthropic.AsyncAnthropic(api_key="test", max_retries=0, http_client=http)
        return TestClient(create_app(client), headers={"Authorization": f"Bearer {TOKEN}"})

    return make


def ask(client):
    return client.post("/v1/ask", json={"question": "What colour is my-private-sky?"})


def test_answer_and_metrics(service, capsys):
    assert ask(service()).json() == {"answer": "Blue"}
    out = capsys.readouterr().out
    line = json.loads(out)
    assert (line["InputTokens"], line["OutputTokens"], line["Failures"]) == (7, 3, 0)
    named = {metric["Name"] for metric in line["_aws"]["CloudWatchMetrics"][0]["Metrics"]}
    assert named <= line.keys()
    assert "my-private-sky" not in out


@pytest.mark.parametrize("problem", [{"status": 500}, {"stop_reason": "max_tokens"}])
def test_failures_are_counted_and_hidden(service, capsys, problem):
    response = ask(service(**problem))
    assert response.status_code == 502 and "secret" not in response.text
    assert json.loads(capsys.readouterr().out)["Failures"] == 1


def test_token_is_required(service):
    client = service()
    client.headers["Authorization"] = "Bearer wrong"
    assert ask(client).status_code == 401
    del client.headers["Authorization"]
    assert ask(client).status_code == 401
    assert client.get("/health").status_code == 200


def test_refuses_to_start_with_a_weak_token(monkeypatch):
    monkeypatch.setenv("APP_TOKEN", "short")
    with pytest.raises(RuntimeError, match="APP_TOKEN"):
        create_app()
