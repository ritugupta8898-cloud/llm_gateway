# LLM Gateway

A FastAPI gateway that puts multiple LLM providers behind one OpenAI-compatible endpoint, with difficulty-based routing and automatic fallback.

## Features

- Single endpoint: `POST /v1/chat/completions`
- Backends: Gemini and Groq
- `"model": "auto"` routes by prompt difficulty
- Fallback on timeouts, connection errors, 429 and 5xx
- Bearer token authentication
- Token bucket rate limiting (burst of 5, refills at 0.5 requests/s)
- JSON logs with request IDs, latency and token usage
- Tests with pytest, CI with GitHub Actions, Dockerized

Streaming is not supported yet (returns 400).

## How it works

```mermaid
flowchart LR
    C[Client] --> A[Auth]
    A --> R[Rate limiter]
    R --> RT[Router]
    RT --> P[Selected provider]
    P -- failure --> F[Fallback provider]
```

## Setup

Create a `.env` file:

```
GEMINI_API_KEY=your_key
GROQ_API_KEY=your_key
GATEWAY_API_KEY=your_gateway_key
```

Run with Docker:

```bash
docker build -t llm-gateway .
docker run -p 8000:8000 --env-file .env llm-gateway
```

## Usage

```bash
curl http://localhost:8000/v1/chat/completions \
  -H "Authorization: Bearer $GATEWAY_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"model": "auto", "messages": [{"role": "user", "content": "Explain a token bucket"}]}'
```

`model` accepts `auto`, `gemini` or `groq`.

## Tests

```bash
pip install -r requirements.txt
pytest
```

## Limitations

- No streaming
- Rate limit state is in memory, so it resets on restart