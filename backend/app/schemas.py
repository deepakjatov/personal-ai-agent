import re
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class Connection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    endpoint: str = "http://127.0.0.1:11434"

    @field_validator("endpoint")
    @classmethod
    def local_only(cls, value: str) -> str:
        match = re.fullmatch(r"http://(?:127\.0\.0\.1|localhost)(?::([0-9]{1,5}))?/?", value.strip())
        if not match or not 1 <= int(match[1] or 80) <= 65535:
            raise ValueError("Use http://localhost or http://127.0.0.1 with a valid port.")
        return f"http://127.0.0.1:{match[1] or 80}"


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
