from datetime import datetime
from enum import StrEnum
from typing import Any

from beanie import Document
from pydantic import Field
from pymongo import ASCENDING, DESCENDING, IndexModel

from app.core.security import now


class Role(StrEnum):
    SUPER_ADMIN = "SUPER_ADMIN"
    ORGANIZATION_OWNER = "ORGANIZATION_OWNER"
    ADMIN = "ADMIN"
    MEMBER = "MEMBER"


class Base(Document):
    created_at: datetime = Field(default_factory=now)
    updated_at: datetime = Field(default_factory=now)


class Tenant(Base):
    """Every tenant-owned record carries organization_id."""

    organization_id: str


def _tenant_index(*extra):
    return IndexModel([("organization_id", ASCENDING), *extra])


class User(Base):
    email: str
    name: str
    password_hash: str
    email_verified: bool = False
    is_super_admin: bool = False
    is_guest: bool = False

    class Settings:
        name = "users"
        indexes = [IndexModel([("email", ASCENDING)], unique=True)]


class Session(Base):
    user_id: str
    refresh_hash: str
    previous_hashes: list[str] = []
    user_agent: str = ""
    ip: str = ""
    expires_at: datetime
    revoked: bool = False
    last_used_at: datetime = Field(default_factory=now)

    class Settings:
        name = "sessions"
        indexes = [
            "user_id", "refresh_hash", "previous_hashes",
            IndexModel([("expires_at", ASCENDING)], expireAfterSeconds=0),
        ]


class OneTimeToken(Base):
    user_id: str
    purpose: str  # verify | reset
    token_hash: str
    expires_at: datetime

    class Settings:
        name = "one_time_tokens"
        indexes = ["token_hash", IndexModel([("expires_at", ASCENDING)], expireAfterSeconds=0)]


class Organization(Base):
    name: str
    member_permissions: list[str] = ["chat", "documents.write", "agents.run", "business.write"]
    provider_keys: dict[str, str] = {}  # encrypted
    default_provider: str = ""
    default_model: str = ""
    monthly_budget_usd: float = 0  # 0 = no limit
    monthly_token_quota: int = 0  # 0 = no limit

    class Settings:
        name = "organizations"


class Membership(Tenant):
    user_id: str
    role: Role = Role.MEMBER

    class Settings:
        name = "memberships"
        indexes = [IndexModel([("organization_id", ASCENDING), ("user_id", ASCENDING)], unique=True), "user_id"]


class Invitation(Tenant):
    email: str
    role: Role = Role.MEMBER
    token_hash: str
    expires_at: datetime
    invited_by: str

    class Settings:
        name = "invitations"
        indexes = ["token_hash", _tenant_index()]


class ApiToken(Tenant):
    name: str
    token_hash: str
    prefix: str
    created_by: str

    class Settings:
        name = "api_tokens"
        indexes = ["token_hash", _tenant_index()]


class Conversation(Tenant):
    user_id: str
    title: str = "New conversation"
    provider: str = ""
    model: str = ""
    system_prompt: str = ""
    temperature: float = 0.7
    max_tokens: int = 4096
    knowledge_base_ids: list[str] = []
    archived: bool = False
    summary: str = ""
    summarized_count: int = 0

    class Settings:
        name = "conversations"
        indexes = [_tenant_index(("user_id", ASCENDING), ("updated_at", DESCENDING))]


class Message(Tenant):
    conversation_id: str
    role: str
    content: str = ""
    status: str = "completed"  # completed | cancelled | error
    provider: str = ""
    model: str = ""
    attachment_ids: list[str] = []
    citations: list[dict[str, Any]] = []
    input_tokens: int = 0
    output_tokens: int = 0
    response_ms: int = 0
    feedback: int = 0
    error: str = ""

    class Settings:
        name = "messages"
        indexes = [_tenant_index(("conversation_id", ASCENDING), ("created_at", ASCENDING))]


class Attachment(Tenant):
    user_id: str
    filename: str
    size: int
    text: str

    class Settings:
        name = "attachments"
        indexes = [_tenant_index()]


class KnowledgeBase(Tenant):
    name: str
    description: str = ""
    embedding_provider: str
    embedding_model: str
    chunk_size: int = 1000
    chunk_overlap: int = 150
    chunk_strategy: str = "recursive"  # recursive | fixed | markdown

    class Settings:
        name = "knowledge_bases"
        indexes = [_tenant_index()]


class KnowledgeDocument(Tenant):
    knowledge_base_id: str
    filename: str
    folder: str = ""
    storage_key: str
    size: int
    mime: str = ""
    status: str = "uploaded"  # uploaded|processing|extracting|chunking|embedding|completed|failed
    error: str = ""
    chunk_count: int = 0
    page_count: int = 0
    uploaded_by: str

    class Settings:
        name = "documents"
        indexes = [_tenant_index(("knowledge_base_id", ASCENDING), ("created_at", DESCENDING))]


class Agent(Tenant):
    name: str
    description: str = ""
    instructions: str = ""
    provider: str = ""
    model: str = ""
    temperature: float = 0.3
    knowledge_base_ids: list[str] = []
    tools: list[str] = []
    memory_window: int = 0
    max_iterations: int = 8
    timeout_seconds: int = 180
    enabled: bool = True
    builtin: bool = False

    class Settings:
        name = "agents"
        indexes = [_tenant_index()]


class Execution(Tenant):
    kind: str = "agent"  # agent | workflow
    target_id: str
    target_name: str
    user_id: str
    status: str = "running"  # running|waiting_approval|completed|failed|cancelled|max_iterations
    input: str = ""
    output: str = ""
    error: str = ""
    steps: list[dict[str, Any]] = []
    pending_approval: dict[str, Any] | None = None
    parent_id: str = ""  # set on a run forked from another one
    fork_step: int = 0  # the LLM call the fork started from
    overrides: dict[str, str] = {}  # instructions, provider, model changed for the fork
    input_tokens: int = 0
    output_tokens: int = 0
    cost: float = 0
    duration_ms: int = 0

    class Settings:
        name = "executions"
        indexes = [_tenant_index(("created_at", DESCENDING))]


class Workflow(Tenant):
    name: str
    description: str = ""
    steps: list[dict[str, Any]] = []
    enabled: bool = True

    class Settings:
        name = "workflows"
        indexes = [_tenant_index()]


class McpConnection(Tenant):
    name: str
    url: str
    auth_token: str = ""  # encrypted bearer token
    enabled: bool = True
    requires_approval: bool = True
    tools: list[dict[str, Any]] = []
    resources: list[dict[str, Any]] = []
    prompts: list[dict[str, Any]] = []
    status: str = "unknown"
    error: str = ""

    class Settings:
        name = "mcp_connections"
        indexes = [_tenant_index()]


class McpExecution(Tenant):
    connection_id: str
    tool: str
    user_id: str
    arguments: dict[str, Any] = {}
    ok: bool = True
    result: str = ""
    duration_ms: int = 0

    class Settings:
        name = "mcp_executions"
        indexes = [_tenant_index(("created_at", DESCENDING))]


class Product(Tenant):
    sku: str
    name: str
    description: str = ""
    category: str = ""
    price: float = 0
    stock: int = 0

    class Settings:
        name = "products"
        indexes = [IndexModel([("organization_id", ASCENDING), ("sku", ASCENDING)], unique=True)]


class Customer(Tenant):
    name: str
    email: str
    phone: str = ""
    company: str = ""
    notes: str = ""

    class Settings:
        name = "customers"
        indexes = [IndexModel([("organization_id", ASCENDING), ("email", ASCENDING)], unique=True)]


class Order(Tenant):
    number: str
    customer_id: str
    customer_name: str
    status: str = "pending"
    items: list[dict[str, Any]] = []
    total: float = 0
    ordered_at: datetime = Field(default_factory=now)

    class Settings:
        name = "orders"
        indexes = [
            IndexModel([("organization_id", ASCENDING), ("number", ASCENDING)], unique=True),
            _tenant_index(("ordered_at", DESCENDING)),
        ]


class Usage(Tenant):
    user_id: str = ""
    provider: str
    model: str
    feature: str  # chat | agent | workflow | rag | embedding | evaluation | summary
    input_tokens: int = 0
    output_tokens: int = 0
    cost: float = 0

    class Settings:
        name = "usage"
        indexes = [_tenant_index(("created_at", DESCENDING))]


class Activity(Tenant):
    user_id: str
    action: str
    detail: str = ""

    class Settings:
        name = "activities"
        indexes = [_tenant_index(("created_at", DESCENDING))]


class EvaluationDataset(Tenant):
    name: str
    cases: list[dict[str, Any]] = []

    class Settings:
        name = "evaluation_datasets"
        indexes = [_tenant_index(("created_at", DESCENDING))]


class Evaluation(Tenant):
    """One run. Cases and configuration are copied in, so later edits don't rewrite history."""

    knowledge_base_id: str = ""
    dataset_id: str = ""
    target: str = "rag"  # rag | agent
    agent_id: str = ""
    target_name: str = ""
    provider: str = ""
    model: str = ""
    system_prompt: str = ""  # the prompt under test
    judge_model: str = ""
    name: str
    status: str = "running"
    error: str = ""
    cases: list[dict[str, Any]] = []
    results: list[dict[str, Any]] = []
    averages: dict[str, float] = {}

    class Settings:
        name = "evaluations"
        indexes = [_tenant_index(("created_at", DESCENDING))]


DOCUMENTS = [
    User, Session, OneTimeToken, Organization, Membership, Invitation, ApiToken, Conversation, Message,
    Attachment, KnowledgeBase, KnowledgeDocument, Agent, Execution, Workflow, McpConnection, McpExecution,
    Product, Customer, Order, Usage, Activity, Evaluation, EvaluationDataset,
]
