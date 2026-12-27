import os
import secrets
from datetime import timedelta

from beanie import PydanticObjectId
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pymongo.errors import DuplicateKeyError

from app.core import security
from app.core.config import get_settings
from app.core.deps import check_csrf, current_user, rate_limit
from app.models import Membership, OneTimeToken, Organization, Session, User
from app.schemas import EmailIn, Login, ProfileUpdate, Register, ResetPassword, TokenIn
from app.services import email
from app.services.orgs import create_organization
from app.utils.common import out

router = APIRouter(prefix="/auth", tags=["auth"])
REFRESH_PATH = "/api/v1/auth"
_DUMMY_HASH = security.hash_password("timing-equalizer-password")


def _ip(request: Request) -> str:
    # Vercel sets this header itself, so it is only trusted there
    if os.environ.get("VERCEL") and (forwarded := request.headers.get("x-forwarded-for")):
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else ""


def _set_cookies(response: Response, access: str, refresh: str) -> None:
    s = get_settings()
    common = {"secure": s.production, "samesite": "lax"}
    age = s.refresh_token_days * 86400
    response.set_cookie("access_token", access, httponly=True, max_age=s.access_token_minutes * 60, **common)
    response.set_cookie("refresh_token", refresh, httponly=True, max_age=age, path=REFRESH_PATH, **common)
    response.set_cookie("csrf_token", secrets.token_urlsafe(24), httponly=False, max_age=age, **common)


def _clear_cookies(response: Response) -> None:
    response.delete_cookie("access_token")
    response.delete_cookie("refresh_token", path=REFRESH_PATH)
    response.delete_cookie("csrf_token")


async def _one_time(user: User, purpose: str, hours: int) -> str:
    await OneTimeToken.find({"user_id": str(user.id), "purpose": purpose}).delete()
    token = security.new_token()
    await OneTimeToken(user_id=str(user.id), purpose=purpose, token_hash=security.token_hash(token),
                       expires_at=security.now() + timedelta(hours=hours)).insert()
    return token


async def _consume(token: str, purpose: str) -> User:
    record = await OneTimeToken.find_one({"token_hash": security.token_hash(token), "purpose": purpose})
    if not record or record.expires_at < security.now():
        raise HTTPException(400, "Invalid or expired link")
    user = await User.get(PydanticObjectId(record.user_id))
    await record.delete()
    if not user:
        raise HTTPException(400, "Invalid or expired link")
    return user


async def _send_verification(user: User) -> None:
    token = await _one_time(user, "verify", 48)
    await email.send(user.email, "Verify your email", f"{get_settings().web_url}/verify-email?token={token}")


async def _start_session(user: User, request: Request, response: Response) -> None:
    refresh = security.new_token()
    session = await Session(
        user_id=str(user.id), refresh_hash=security.token_hash(refresh), ip=_ip(request),
        user_agent=request.headers.get("user-agent", "")[:200],
        expires_at=security.now() + timedelta(days=get_settings().refresh_token_days)).insert()
    _set_cookies(response, security.create_access_token(str(user.id), str(session.id)), refresh)


@router.post("/guest", status_code=201)
async def guest(request: Request, response: Response):
    """Lets a visitor use the app without an account, in a private workspace of their own."""
    await rate_limit(f"guest:{_ip(request)}", 5, 3600)
    user = await User(email=f"{secrets.token_hex(12)}@guest.invalid", name="Guest",
                      password_hash=security.hash_password(security.new_token()), is_guest=True).insert()
    await create_organization("Guest Workspace", str(user.id))
    await _start_session(user, request, response)
    return {"ok": True}


async def _guest_of(request: Request) -> User | None:
    try:
        user = await current_user(request)
    except HTTPException:
        return None
    return user if user.is_guest else None


@router.post("/register", status_code=201)
async def register(body: Register, request: Request, response: Response):
    await rate_limit(f"register:{_ip(request)}", 10, 600)
    address = body.email.lower()
    s = get_settings()
    fields = dict(email=address, name=body.name, password_hash=security.hash_password(body.password),
                  is_super_admin=address in [e.strip().lower() for e in s.superadmin_emails.split(",") if e])
    guest_user = await _guest_of(request)  # a guest who registers keeps their workspace
    try:
        if guest_user:
            user = guest_user
            for key, value in {**fields, "is_guest": False}.items():
                setattr(user, key, value)
            await user.save()
        else:
            user = await User(**fields).insert()
    except DuplicateKeyError:
        raise HTTPException(409, "An account with this email already exists")
    if guest_user:
        await Session.find({"user_id": str(user.id)}).update({"$set": {"revoked": True}})
        _clear_cookies(response)
        if body.organization_name:
            membership = await Membership.find_one({"user_id": str(user.id)})
            org = await Organization.get(PydanticObjectId(membership.organization_id))
            org.name = body.organization_name
            await org.save()
    elif body.organization_name:
        await create_organization(body.organization_name, str(user.id))
    # a super admin must always prove ownership of the address
    if user.is_super_admin or s.verify_email_required:
        await _send_verification(user)
        return {"verification_required": True}
    await _send_verification(user)
    await _start_session(user, request, response)
    return {"verification_required": False}


@router.post("/login")
async def login(body: Login, request: Request, response: Response):
    address = body.email.lower()
    await rate_limit(f"login:{_ip(request)}", 30, 300)
    await rate_limit(f"login:{address}", 10, 300)
    user = await User.find_one({"email": address})
    if not security.verify_password(user.password_hash if user else _DUMMY_HASH, body.password) or not user:
        raise HTTPException(401, "Invalid email or password")
    if (get_settings().verify_email_required or user.is_super_admin) and not user.email_verified:
        await _send_verification(user)
        raise HTTPException(403, "Verify your email first. We sent a new link.")
    await _start_session(user, request, response)
    return {"ok": True}


@router.post("/refresh")
async def refresh(request: Request, response: Response):
    check_csrf(request)
    token = request.cookies.get("refresh_token", "")
    if not token:
        raise HTTPException(401, "Not authenticated")
    digest = security.token_hash(token)
    new = security.new_token()
    # atomic rotation: only one request can exchange a given refresh token
    doc = await Session.get_pymongo_collection().find_one_and_update(
        {"refresh_hash": digest, "revoked": False, "expires_at": {"$gt": security.now()}},
        {"$set": {"refresh_hash": security.token_hash(new), "last_used_at": security.now()},
         "$push": {"previous_hashes": {"$each": [digest], "$slice": -20}}})
    if not doc:
        # an already-rotated token was replayed: treat as theft and revoke the session
        await Session.get_pymongo_collection().update_many({"previous_hashes": digest}, {"$set": {"revoked": True}})
        raise HTTPException(401, "Session expired")
    _set_cookies(response, security.create_access_token(doc["user_id"], str(doc["_id"])), new)
    return {"ok": True}


@router.post("/logout")
async def logout(request: Request, response: Response, user: User = Depends(current_user)):
    session = await Session.get(PydanticObjectId(request.state.session_id))
    session.revoked = True
    await session.save()
    _clear_cookies(response)
    return {"ok": True}


@router.get("/me")
async def me(user: User = Depends(current_user)):
    memberships = await Membership.find({"user_id": str(user.id)}).to_list()
    ids = [PydanticObjectId(m.organization_id) for m in memberships]
    orgs = {str(o.id): o for o in await Organization.find({"_id": {"$in": ids}}).to_list()}
    return {
        "user": out(user, "password_hash"),
        "organizations": [
            {"id": m.organization_id, "name": orgs[m.organization_id].name, "role": m.role,
             "member_permissions": orgs[m.organization_id].member_permissions}
            for m in memberships if m.organization_id in orgs],
    }


@router.patch("/me")
async def update_me(body: ProfileUpdate, request: Request, user: User = Depends(current_user)):
    if user.is_guest:
        raise HTTPException(403, "Create an account first")
    if body.name:
        user.name = body.name
    if body.new_password:
        await rate_limit(f"password:{user.id}", 10, 300)
        if not security.verify_password(user.password_hash, body.current_password):
            raise HTTPException(400, "Current password is wrong")
        user.password_hash = security.hash_password(body.new_password)
        others = {"user_id": str(user.id), "_id": {"$ne": PydanticObjectId(request.state.session_id)}}
        await Session.find(others).update({"$set": {"revoked": True}})
    await user.save()
    return {"ok": True}


@router.post("/verify-email")
async def verify_email(body: TokenIn):
    user = await _consume(body.token, "verify")
    user.email_verified = True
    await user.save()
    return {"ok": True}


@router.post("/forgot-password")
async def forgot_password(body: EmailIn, request: Request):
    await rate_limit(f"forgot:{_ip(request)}", 5, 600)
    user = await User.find_one({"email": body.email.lower()})
    if user:
        token = await _one_time(user, "reset", 1)
        await email.send(user.email, "Reset your password", f"{get_settings().web_url}/reset-password?token={token}")
    return {"ok": True}  # same answer whether or not the account exists


@router.post("/reset-password")
async def reset_password(body: ResetPassword):
    user = await _consume(body.token, "reset")
    user.password_hash = security.hash_password(body.password)
    user.email_verified = True
    await user.save()
    await Session.find({"user_id": str(user.id)}).update({"$set": {"revoked": True}})
    return {"ok": True}


@router.get("/sessions")
async def sessions(request: Request, user: User = Depends(current_user)):
    items = await Session.find({"user_id": str(user.id), "revoked": False,
                                "expires_at": {"$gt": security.now()}}).sort("-last_used_at").to_list()
    return [{**out(s, "refresh_hash", "previous_hashes"), "current": str(s.id) == request.state.session_id}
            for s in items]


@router.delete("/sessions/{session_id}")
async def revoke_session(session_id: str, user: User = Depends(current_user)):
    session = await Session.get(PydanticObjectId(session_id)) if PydanticObjectId.is_valid(session_id) else None
    if not session or session.user_id != str(user.id):
        raise HTTPException(404, "Session not found")
    session.revoked = True
    await session.save()
    return {"ok": True}
