import ipaddress
import os
import re
from typing import Literal, Self
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


def _is_public_https_origin(raw: str) -> bool:
    parsed = urlsplit(raw)
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.path
        or parsed.query
        or parsed.fragment
    ):
        return False
    host = parsed.hostname.lower()
    if host == "localhost" or host.endswith(".local"):
        return False
    try:
        addr = ipaddress.ip_address(host)
    except ValueError:
        return "." in host
    return not (addr.is_private or addr.is_loopback or addr.is_link_local or addr.is_reserved or addr.is_multicast)


class Connection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    endpoint: str = "http://127.0.0.1:11434"

    @field_validator("endpoint")
    @classmethod
    def allowed_endpoint(cls, value: str) -> str:
        raw = value.strip().rstrip("/")
        match = re.fullmatch(r"http://(?:127\.0\.0\.1|localhost)(?::([0-9]{1,5}))?", raw)
        if match and 1 <= int(match[1] or 80) <= 65535:
            return f"http://127.0.0.1:{match[1] or 80}"
        configured = {
            item.strip().rstrip("/")
            for item in os.getenv("ORBIT_OLLAMA_URLS", "").split(",")
            if item.strip().startswith("https://")
        }
        if raw in configured:
            return raw
        if os.getenv("ORBIT_ALLOW_CUSTOM_OLLAMA", "0") == "1" and _is_public_https_origin(raw):
            return raw
        raise ValueError("Use http://localhost, http://127.0.0.1, or an enabled HTTPS Ollama URL.")


class ModelInfo(BaseModel):
    name: str
    size: int
    parameters: str
    family: str


class Message(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=100_000)

    @field_validator("content")
    @classmethod
    def nonempty(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("The message is empty.")
        return value


class GenerationOptions(BaseModel):
    model_config = ConfigDict(extra="forbid")
    temperature: float = Field(default=0.7, ge=0, le=2)
    top_p: float = Field(default=0.9, ge=0.01, le=1)
    num_predict: int = Field(default=2048, ge=1, le=32768)
    num_ctx: int = Field(default=4096, ge=512, le=131072)
    repeat_penalty: float = Field(default=1.1, ge=0, le=2)
    seed: int | None = Field(default=None, ge=0, le=2147483647)


class ChatRequest(Connection):
    file_tools: bool = True
    email_tools: bool = True
    drive_tools: bool = True
    mcp_tools: bool = True
    model: str = Field(min_length=1, max_length=256, pattern=r"^[a-zA-Z0-9._:/-]+$")
    system: str = Field(default="", max_length=12000)
    messages: list[Message] = Field(min_length=1, max_length=101)
    options: GenerationOptions = Field(default_factory=GenerationOptions)

    @model_validator(mode="after")
    def check_conversation(self) -> Self:
        if self.messages[-1].role != "user":
            raise ValueError("The last message must be from the user.")
        if sum(len(message.content) for message in self.messages) > 500_000:
            raise ValueError("Conversation too long. Reduce the number of turns in memory.")
        return self
