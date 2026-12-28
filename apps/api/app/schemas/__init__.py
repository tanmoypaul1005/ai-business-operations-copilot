from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, EmailStr, Field, model_validator

from app.models import Role

Name = Field(min_length=1, max_length=120)
Password = Field(min_length=10, max_length=128)


class Register(BaseModel):
    email: EmailStr
    password: str = Password
    name: str = Name
    organization_name: str = Field("", max_length=120)


class Login(BaseModel):
    email: EmailStr
    password: str = Field(max_length=128)


class ProfileUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=120)
    current_password: str = Field("", max_length=128)
    new_password: str | None = Field(None, min_length=10, max_length=128)


class TokenIn(BaseModel):
    token: str = Field(max_length=200)


class EmailIn(BaseModel):
    email: EmailStr


class ResetPassword(BaseModel):
    token: str = Field(max_length=200)
    password: str = Password


class OrgIn(BaseModel):
    name: str = Name


class OrgUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=120)
    member_permissions: list[str] | None = None
    default_provider: Literal["", "openai", "gemini"] | None = None
    default_model: str | None = Field(None, max_length=100)
    monthly_budget_usd: float | None = Field(None, ge=0)
    monthly_token_quota: int | None = Field(None, ge=0)


class InviteIn(BaseModel):
    email: EmailStr
    role: Role = Role.MEMBER


class RoleIn(BaseModel):
    role: Role


class ProviderKey(BaseModel):
    provider: Literal["openai", "gemini"]
    api_key: str = Field("", max_length=300)


class NameIn(BaseModel):
    name: str = Name


class ConversationIn(BaseModel):
    title: str | None = Field(None, min_length=1, max_length=200)
    provider: Literal["", "openai", "gemini"] | None = None
    model: str | None = Field(None, max_length=100)
    system_prompt: str | None = Field(None, max_length=8000)
    temperature: float | None = Field(None, ge=0, le=2)
    max_tokens: int | None = Field(None, ge=64, le=32000)
    knowledge_base_ids: list[str] | None = Field(None, max_length=10)
    archived: bool | None = None


class ChatIn(BaseModel):
    content: str = Field("", max_length=50000)
    attachment_ids: list[str] = Field([], max_length=5)
    edit_message_id: str | None = None
    regenerate: bool = False


class FeedbackIn(BaseModel):
    feedback: Literal[-1, 0, 1]


class KnowledgeBaseIn(BaseModel):
    name: str = Name
    description: str = Field("", max_length=500)
    embedding_provider: Literal["openai", "gemini"] = "gemini"
    chunk_size: int = Field(1000, ge=200, le=4000)
    chunk_overlap: int = Field(150, ge=0, le=1000)
    chunk_strategy: Literal["recursive", "fixed", "markdown"] = "recursive"

    @model_validator(mode="after")
    def overlap_smaller(self):
        if self.chunk_overlap >= self.chunk_size:
            raise ValueError("chunk_overlap must be smaller than chunk_size")
        return self


class SearchIn(BaseModel):
    query: str = Field(min_length=1, max_length=2000)
    knowledge_base_ids: list[str] = Field(min_length=1, max_length=10)
    mode: Literal["hybrid", "semantic"] = "hybrid"
    rerank: bool = False
    limit: int = Field(6, ge=1, le=20)


class EvalCase(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    expected: str = Field("", max_length=4000)
    expected_sources: list[str] = Field([], max_length=10)
    expected_tools: list[str] = Field([], max_length=10)


class DatasetIn(BaseModel):
    name: str = Name
    cases: list[EvalCase] = Field(min_length=1, max_length=25)


class EvaluationIn(BaseModel):
    name: str = Name
    target: Literal["rag", "agent"] = "rag"
    knowledge_base_id: str = ""
    agent_id: str = ""
    dataset_id: str = ""
    cases: list[EvalCase] = Field([], max_length=25)
    provider: Literal["", "openai", "gemini"] = ""
    model: str = Field("", max_length=100)
    system_prompt: str = Field("", max_length=8000)

    @model_validator(mode="after")
    def complete(self):
        if not (self.agent_id if self.target == "agent" else self.knowledge_base_id):
            raise ValueError("Choose what to evaluate")
        if not (self.dataset_id or self.cases):
            raise ValueError("Give a dataset or test cases")
        return self


class AgentIn(BaseModel):
    name: str = Name
    description: str = Field("", max_length=500)
    instructions: str = Field("", max_length=8000)
    provider: Literal["", "openai", "gemini"] = ""
    model: str = Field("", max_length=100)
    temperature: float = Field(0.3, ge=0, le=2)
    knowledge_base_ids: list[str] = []
    tools: list[str] = Field([], max_length=30)
    memory_window: int = Field(0, ge=0, le=20)
    max_iterations: int = Field(8, ge=1, le=25)
    timeout_seconds: int = Field(180, ge=10, le=600)
    enabled: bool = True


class RunIn(BaseModel):
    input: str = Field(min_length=1, max_length=20000)


class ForkIn(BaseModel):
    step: int = Field(ge=0)  # index into the execution's steps; must be an LLM call
    instructions: str | None = Field(None, max_length=8000)
    provider: Literal["", "openai", "gemini"] = ""
    model: str = Field("", max_length=100)


class ApprovalIn(BaseModel):
    approved: bool


class WorkflowIn(BaseModel):
    name: str = Name
    description: str = Field("", max_length=500)
    steps: list[dict[str, Any]]
    enabled: bool = True


class McpIn(BaseModel):
    name: str = Name
    url: str = Field(max_length=500)
    auth_token: str = Field("", max_length=2000)
    enabled: bool = True
    requires_approval: bool = True


class ToolCallIn(BaseModel):
    tool: str
    arguments: dict[str, Any] = {}


class ResourceIn(BaseModel):
    uri: str = Field(max_length=1000)


class PromptIn(BaseModel):
    name: str
    arguments: dict[str, str] = {}


class ProductIn(BaseModel):
    sku: str = Field(min_length=1, max_length=64)
    name: str = Name
    description: str = Field("", max_length=2000)
    category: str = Field("", max_length=100)
    price: float = Field(ge=0)
    stock: int = Field(ge=0)


class CustomerIn(BaseModel):
    name: str = Name
    email: EmailStr
    phone: str = Field("", max_length=40)
    company: str = Field("", max_length=120)
    notes: str = Field("", max_length=2000)


class OrderItem(BaseModel):
    sku: str
    quantity: int = Field(ge=1, le=100000)


class OrderIn(BaseModel):
    customer_id: str
    items: list[OrderItem] = Field(min_length=1, max_length=100)
    status: Literal["pending", "processing", "shipped", "delivered", "cancelled"] = "pending"
    ordered_at: datetime | None = None


class OrderStatusIn(BaseModel):
    status: Literal["pending", "processing", "shipped", "delivered", "cancelled"]
