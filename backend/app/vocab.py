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
    # ML research, not "research" in general: a web research agent is an agent, not a research lab
    "research": ["research lab", "research paper", "ml research", "ai research", "reinforcement learning",
                 "pretraining", "foundation model", "foundation models", "publication", "publications", "neurips", "icml"],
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


# Concrete tools and techniques, matched between my skills/projects and a company's own pages and job posts.
# Plain aliases, matched as whole words. On a company's pages an alias with a capital letter must appear
# written that way: "ROS" is the robot framework, "ROs" on a dealership site is repair orders, and
# "React" is the library while "react to incidents" is English. My own CV is matched ignoring case.
TECH: dict[str, list[str]] = {
    "python": ["python"], "typescript": ["typescript"], "javascript": ["javascript"], "java": ["java"],
    "go": ["golang"], "rust": ["Rust"], "c++": ["c++"],
    "react": ["React", "react.js", "reactjs"], "react native": ["react native"], "next.js": ["next.js", "nextjs"],
    "node.js": ["node.js", "nodejs"], "flutter": ["flutter"], "tailwind": ["tailwind"],
    "fastapi": ["fastapi"], "django": ["django"], "flask": ["Flask"], "graphql": ["graphql"],
    "postgresql": ["postgres", "postgresql"], "redis": ["redis"], "kafka": ["kafka"], "clickhouse": ["clickhouse"],
    "websockets": ["websocket", "websockets"], "webrtc": ["webrtc"], "microservices": ["microservice", "microservices"],
    "docker": ["docker"], "kubernetes": ["kubernetes", "k8s"], "aws": ["AWS", "amazon web services", "SQS", "EC2"],
    "gcp": ["GCP", "google cloud"], "azure": ["azure"],
    "langchain": ["langchain"], "langgraph": ["langgraph"], "llamaindex": ["llamaindex", "llama index"],
    "mcp": ["MCP", "model context protocol"], "rag": ["RAG", "retrieval augmented", "retrieval-augmented"],
    "vector databases": ["vector database", "vector databases", "vector db", "pinecone", "weaviate", "qdrant",
                         "chromadb", "pgvector", "milvus", "embeddings"],
    "knowledge graphs": ["knowledge graph", "knowledge graphs", "neo4j"],
    "multi-agent systems": ["multi-agent", "multi agent", "multiagent"],
    "tool calling": ["tool calling", "tool-calling", "function calling"],
    "llm evals": ["llm-as-judge", "llm-as-a-judge", "llm as a judge", "evals", "eval harness", "evaluation framework"],
    "human in the loop": ["human-in-the-loop", "human in the loop", "HITL", "human review"],
    "structured outputs": ["structured output", "structured outputs", "json schema"],
    "fine-tuning": ["fine-tuning", "fine tuning", "finetuning", "LoRA", "distillation", "distilled"],
    "llm inference": ["vllm", "tensorrt", "Triton", "inference engine", "llm inference", "model serving"],
    "gpu": ["GPU", "GPUs", "CUDA"], "pytorch": ["pytorch"], "tensorflow": ["tensorflow"],
    "open weights models": ["Llama", "Qwen", "Mistral", "open-source models", "open source models", "open weights"],
    "speech to text": ["speech-to-text", "speech to text", "STT", "ASR", "speech recognition", "Whisper"],
    "text to speech": ["text-to-speech", "text to speech", "TTS", "voice synthesis"],
    "ocr": ["OCR", "handwriting", "handwritten"],
    "computer vision": ["computer vision", "object detection", "yolo", "yolov8", "opencv", "image recognition"],
    "ros": ["ROS", "ROS2", "ros2"], "flight control": ["mavlink", "px4", "ardupilot", "flight controller"],
    "sensor fusion": ["sensor fusion"], "slam": ["SLAM"], "gps": ["GPS", "GNSS"],
    "telemetry": ["telemetry"], "opentelemetry": ["opentelemetry", "OTel"],
    "browser automation": ["playwright", "puppeteer", "selenium", "browser automation", "computer-use", "computer use"],
    "n8n": ["n8n"], "airflow": ["airflow"],
}
def _tech_re(alias: str, strict: bool) -> re.Pattern:
    flags = 0 if strict and alias != alias.lower() else re.I
    return re.compile(r"(?<![A-Za-z0-9])" + re.escape(alias) + r"(?![A-Za-z0-9])", flags)


_TECH_RES = {strict: {k: [_tech_re(a, strict) for a in v] for k, v in TECH.items()} for strict in (True, False)}


def tech_in(text: str, strict: bool = True) -> dict[str, tuple[int, int]]:
    """{canonical term: (start, end) of its first mention} for every TECH term in the text.
    strict (company pages): capitalised aliases must match case. Not strict: my own CV and skills."""
    out = {}
    for term, pats in _TECH_RES[strict].items():
        hits = [m.span() for p in pats if (m := p.search(text or ""))]
        if hits:
            out[term] = min(hits)
    return out


def tech_of_skill(phrase: str, strict: bool = False) -> list[str]:
    """A skill entry ('Go', 'AWS (EC2, SQS, S3)') as canonical terms; an exact name counts too."""
    p = (phrase or "").strip().lower()
    exact = [k for k in TECH if k == p]
    return sorted(set(exact) | set(tech_in(phrase, strict)))
