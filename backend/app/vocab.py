"""Shared vocabulary: product themes and name aliases. Plain keyword lists, on purpose: easy to read,
easy to argue with in a walkthrough, and good enough for 41 startups. Embeddings are the optional upgrade."""
from __future__ import annotations

import re

THEMES: dict[str, list[str]] = {
    "agents": ["agent", "agents", "agentic", "langgraph", "multi-agent", "tool-calling", "tool calling", "autonomous", "planner"],
    "voice": ["voice", "speech", "stt", "tts", "sarvam", "phone", "calls", "whisper", "silero"],
    "rag": ["rag", "retrieval", "vector", "embeddings", "chromadb", "citation"],
    "knowledge-graph": ["knowledge graph", "knowledge graphs", "graph"],
    "evals": ["eval", "evals", "evaluation", "llm-as-judge", "llm-as-a-judge", "judge", "calibration", "calibrated",
              "benchmark", "regression", "human-in-the-loop", "human review", "grading"],
    "vision": ["vision", "ocr", "yolo", "yolov8", "opencv", "camera", "cameras", "mediapipe", "image", "handwritten"],
    "robotics": ["robot", "robots", "robotics", "ros", "mavlink", "drone", "drones", "uav", "physical ai"],
    "drones": ["drone", "drones", "uav", "mavlink", "skydra", "nidar", "flight"],
    "infra": ["kafka", "redis", "kubernetes", "docker", "aws", "distributed", "microservices", "gateway", "inference",
              "gpu", "serverless", "event-driven", "actor model", "queue", "sqs"],
    "observability": ["observability", "telemetry", "monitoring", "grafana", "prometheus", "tracing", "audit", "ledger"],
    "devtools": ["api", "apis", "sdk", "cli", "developer", "ci", "testing", "github actions", "open source", "npm"],
    "automation": ["automation", "automate", "workflow", "n8n", "playwright", "browser", "computer-use", "rpa"],
    "video": ["video", "videos", "clips", "shorts", "footage", "stream"],
    "enterprise": ["erp", "enterprise", "b2b", "implementation"],
    "llm": ["llm", "llms", "llama", "qwen", "gpt", "openai", "bedrock", "generative", "genai", "model"],
    "research": ["research", "reinforcement learning", "pretraining"],
}

ALIASES = {
    "iitb": "iit bombay", "iit-b": "iit bombay", "iit kgp": "iit kharagpur", "iitkgp": "iit kharagpur",
    "iitd": "iit delhi", "iitm": "iit madras", "iimk": "iim kozhikode", "msft": "microsoft",
    "bengaluru": "bangalore", "gurugram": "gurgaon", "new delhi": "delhi", "noida": "delhi ncr",
}
NCR = {"delhi", "delhi ncr", "gurgaon", "noida", "new delhi"}


def norm(s: str) -> str:
    s = re.sub(r"[^a-z0-9 &]+", " ", (s or "").lower()).strip()
    s = re.sub(r"\s+", " ", s)
    return ALIASES.get(s, s)


def same_city(a: str, b: str) -> bool:
    a, b = norm(a), norm(b)
    if not a or not b:
        return False
    if a in NCR and b in NCR:
        return True
    return a == b or a in b or b in a


def themes_in(text: str) -> list[str]:
    t = " " + (text or "").lower() + " "
    out = []
    for theme, words in THEMES.items():
        if any(re.search(r"(?<![a-z])" + re.escape(w) + r"(?![a-z])", t) for w in words):
            out.append(theme)
    return out
