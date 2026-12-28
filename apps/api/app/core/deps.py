import secrets
import time
from dataclasses import dataclass
from datetime import timedelta

from beanie import PydanticObjectId
from fastapi import Depends, HTTPException, Request
from pymongo import ReturnDocument

from app.core.config import get_settings
from app.core.db import get_db, get_redis
from app.core.security import decode_access_token, now
from app.models import Membership, Organization, Role, Session, Tenant, User
from app.repositories.tenant import Repo

ADMIN_ROLES = {Role.SUPER_ADMIN, Role.ORGANIZATION_OWNER, Role.ADMIN}
MEMBER_PERMISSIONS = ["chat", "documents.write", "agents.run", "business.write", "agents.manage", "workflows.manage"]


def check_csrf(request: Request) -> None:
    if request.method in ("GET", "HEAD", "OPTIONS"):
        return
    cookie = request.cookies.get("csrf_token", "")
    header = request.headers.get("x-csrf-token", "")
    if not cookie or not secrets.compare_digest(cookie.encode(), header.encode()):
        raise HTTPException(403, "CSRF validation failed")


async def current_user(request: Request) -> User:
    claims = decode_access_token(request.cookies.get("access_token", ""))
    if not claims:
        raise HTTPException(401, "Not authenticated")
    check_csrf(request)
    session = await Session.get(PydanticObjectId(claims["sid"]))
    if not session or session.revoked or session.expires_at < now():
        raise HTTPException(401, "Session expired")
    user = await User.get(PydanticObjectId(claims["sub"]))
    if not user:
        raise HTTPException(401, "Not authenticated")
    request.state.session_id = claims["sid"]
    return user


@dataclass
class Ctx:
    user: User
    org: Organization
    role: Role

    @property
    def org_id(self) -> str:
        return str(self.org.id)

    @property
    def user_id(self) -> str:
        return str(self.user.id)

    def repo[T: Tenant](self, model: type[T]) -> Repo[T]:
        return Repo(model, self.org_id)

    def can(self, permission: str) -> bool:
        return self.role in ADMIN_ROLES or permission in self.org.member_permissions

    def require(self, permission: str) -> None:
        if not self.can(permission):
            raise HTTPException(403, f"Missing permission: {permission}")

    def require_account(self) -> None:
        """For features that visitors without an account may not use."""
        if self.user.is_guest:
            raise HTTPException(403, "Create a free account to use this feature")

    def require_admin(self) -> None:
        if self.role not in ADMIN_ROLES:
            raise HTTPException(403, "Administrator role required")


async def current_ctx(request: Request, user: User = Depends(current_user)) -> Ctx:
    org_id = request.headers.get("x-org-id", "")
    membership = None
    if org_id:
        membership = await Membership.find_one({"organization_id": org_id, "user_id": str(user.id)})
    else:
        membership = await Membership.find_one({"user_id": str(user.id)})
        org_id = membership.organization_id if membership else ""
    if not membership and not (user.is_super_admin and org_id):
        raise HTTPException(403, "Not a member of this organization")
    org = await Organization.get(PydanticObjectId(org_id)) if PydanticObjectId.is_valid(org_id) else None
    if not org:
        raise HTTPException(404, "Organization not found")
    return Ctx(user, org, Role.SUPER_ADMIN if user.is_super_admin else membership.role)


async def account_only(ctx: Ctx = Depends(current_ctx)) -> None:
    ctx.require_account()


async def _hit(name: str, window: int) -> int:
    """Counts a request in the current window and returns the total so far."""
    if get_settings().redis_url:
        redis = get_redis()
        count = await redis.incr(name)
        if count == 1:
            await redis.expire(name, window)
        return count
    doc = await get_db().rate_limits.find_one_and_update(
        {"_id": f"{name}:{int(time.time()) // window}"},
        {"$inc": {"count": 1}, "$setOnInsert": {"expires_at": now() + timedelta(seconds=window)}},
        upsert=True, return_document=ReturnDocument.AFTER)
    return doc["count"]


async def rate_limit(key: str, limit: int, window: int = 60) -> None:
    if await _hit(f"rl:{key}", window) > limit:
        raise HTTPException(429, "Too many requests, try again shortly")
