from datetime import timedelta

from beanie import PydanticObjectId
from fastapi import APIRouter, Depends, HTTPException

from app.core import security
from app.core.config import get_settings
from app.core.deps import MEMBER_PERMISSIONS, Ctx, current_ctx, current_user
from app.llm import registry
from app.llm.budget import month_usage
from app.models import ApiToken, Invitation, Membership, Organization, Role, User
from app.schemas import InviteIn, NameIn, OrgIn, OrgUpdate, ProviderKey, RoleIn, TokenIn
from app.services import email
from app.services.orgs import create_organization, log_activity
from app.utils.common import out

router = APIRouter(tags=["organizations"])
OWNERS = {Role.ORGANIZATION_OWNER, Role.SUPER_ADMIN}


@router.post("/organizations", status_code=201)
async def create(body: OrgIn, user: User = Depends(current_user)):
    if user.is_guest:
        raise HTTPException(403, "Create a free account to use this feature")
    org = await create_organization(body.name, str(user.id))
    return {"id": str(org.id), "name": org.name}


@router.post("/invitations/accept")
async def accept_invite(body: TokenIn, user: User = Depends(current_user)):
    invite = await Invitation.find_one({"token_hash": security.token_hash(body.token)})
    if not invite or invite.expires_at < security.now() or invite.email != user.email:
        raise HTTPException(400, "Invalid invitation for this account")
    if not await Membership.find_one({"organization_id": invite.organization_id, "user_id": str(user.id)}):
        await Membership(organization_id=invite.organization_id, user_id=str(user.id), role=invite.role).insert()
    await invite.delete()
    return {"organization_id": invite.organization_id}


def _org_out(org: Organization) -> dict:
    return {**out(org, "provider_keys"),
            "configured_keys": {p: ("organization" if org.provider_keys.get(p) else
                                    "server" if registry.api_key(org, p) else None) for p in registry.PROVIDERS},
            "available_permissions": MEMBER_PERMISSIONS}


@router.get("/organization")
async def get_org(ctx: Ctx = Depends(current_ctx)):
    tokens, cost = await month_usage(ctx.org_id)
    return {**_org_out(ctx.org), "role": ctx.role, "month_tokens": tokens, "month_cost": round(cost, 6)}


@router.patch("/organization")
async def update_org(body: OrgUpdate, ctx: Ctx = Depends(current_ctx)):
    ctx.require_account()
    ctx.require_admin()
    data = body.model_dump(exclude_none=True)
    if "member_permissions" in data:
        data["member_permissions"] = [p for p in data["member_permissions"] if p in MEMBER_PERMISSIONS]
    for key, value in data.items():
        setattr(ctx.org, key, value)
    await ctx.org.save()
    return _org_out(ctx.org)


@router.put("/organization/provider-key")
async def set_key(body: ProviderKey, ctx: Ctx = Depends(current_ctx)):
    ctx.require_account()
    ctx.require_admin()
    if body.api_key:
        ctx.org.provider_keys[body.provider] = security.encrypt(body.api_key.strip())
    else:
        ctx.org.provider_keys.pop(body.provider, None)
    await ctx.org.save()
    await log_activity(ctx.org_id, ctx.user_id, "provider_key.updated", body.provider)
    return _org_out(ctx.org)


@router.get("/models")
async def models(ctx: Ctx = Depends(current_ctx)):
    provider, model = registry.resolve_model(ctx.org)
    return {"default": {"provider": provider, "model": model},
            "providers": [{"name": p, "configured": bool(registry.api_key(ctx.org, p)),
                           "models": registry.models_for(p)} for p in registry.PROVIDERS]}


@router.get("/members")
async def members(ctx: Ctx = Depends(current_ctx)):
    rows = await ctx.repo(Membership).find().to_list()
    users = {str(u.id): u for u in await User.find(
        {"_id": {"$in": [PydanticObjectId(m.user_id) for m in rows]}}).to_list()}
    invites = await ctx.repo(Invitation).find().to_list() if ctx.role != Role.MEMBER else []
    return {
        "members": [{"id": str(m.id), "user_id": m.user_id, "role": m.role,
                     "name": users[m.user_id].name, "email": users[m.user_id].email}
                    for m in rows if m.user_id in users],
        "invitations": [out(i, "token_hash") for i in invites],
    }


@router.post("/members/invite", status_code=201)
async def invite(body: InviteIn, ctx: Ctx = Depends(current_ctx)):
    ctx.require_account()  # anonymous visitors must not be able to send email
    ctx.require_admin()
    if body.role == Role.SUPER_ADMIN or (body.role == Role.ORGANIZATION_OWNER and ctx.role not in OWNERS):
        raise HTTPException(403, "You cannot grant that role")
    address = body.email.lower()
    repo = ctx.repo(Invitation)
    await repo.find({"email": address}).delete()
    token = security.new_token()
    await repo.add(email=address, role=body.role, token_hash=security.token_hash(token), invited_by=ctx.user_id,
                   expires_at=security.now() + timedelta(days=7))
    link = f"{get_settings().web_url}/accept-invite?token={token}"
    await email.send(address, f"Join {ctx.org.name}", link)
    await log_activity(ctx.org_id, ctx.user_id, "member.invited", address)
    # the inviter is an admin of this org, so they may share the link directly
    return {"invite_link": link, "email_sent": bool(get_settings().smtp_host)}


@router.delete("/invitations/{invite_id}")
async def cancel_invite(invite_id: str, ctx: Ctx = Depends(current_ctx)):
    ctx.require_admin()
    await ctx.repo(Invitation).delete(invite_id)
    return {"ok": True}


async def _guard_owner(ctx: Ctx, member: Membership, new_role: Role | None) -> None:
    if (member.role == Role.ORGANIZATION_OWNER or new_role == Role.ORGANIZATION_OWNER) and ctx.role not in OWNERS:
        raise HTTPException(403, "Only an owner can change owners")
    if member.role == Role.ORGANIZATION_OWNER and new_role != Role.ORGANIZATION_OWNER:
        if await ctx.repo(Membership).count({"role": Role.ORGANIZATION_OWNER}) <= 1:
            raise HTTPException(400, "An organization needs at least one owner")


@router.patch("/members/{member_id}")
async def change_role(member_id: str, body: RoleIn, ctx: Ctx = Depends(current_ctx)):
    ctx.require_account()
    ctx.require_admin()
    if body.role == Role.SUPER_ADMIN:
        raise HTTPException(403, "You cannot grant that role")
    repo = ctx.repo(Membership)
    member = await repo.get(member_id)
    await _guard_owner(ctx, member, body.role)
    await repo.update(member, role=body.role)
    await log_activity(ctx.org_id, ctx.user_id, "member.role_changed", body.role)
    return {"ok": True}


@router.delete("/members/{member_id}")
async def remove_member(member_id: str, ctx: Ctx = Depends(current_ctx)):
    ctx.require_account()
    member = await ctx.repo(Membership).get(member_id)
    if member.user_id != ctx.user_id:
        ctx.require_admin()
    await _guard_owner(ctx, member, None)
    await member.delete()
    return {"ok": True}


@router.get("/api-tokens")
async def list_tokens(ctx: Ctx = Depends(current_ctx)):
    ctx.require_account()
    ctx.require_admin()
    return [out(t, "token_hash") for t in await ctx.repo(ApiToken).find().to_list()]


@router.post("/api-tokens", status_code=201)
async def create_token(body: NameIn, ctx: Ctx = Depends(current_ctx)):
    ctx.require_account()
    ctx.require_admin()
    token = "cpk_" + security.new_token()
    await ctx.repo(ApiToken).add(name=body.name, token_hash=security.token_hash(token), prefix=token[:10],
                                 created_by=ctx.user_id)
    return {"token": token}


@router.delete("/api-tokens/{token_id}")
async def delete_token(token_id: str, ctx: Ctx = Depends(current_ctx)):
    ctx.require_account()
    ctx.require_admin()
    await ctx.repo(ApiToken).delete(token_id)
    return {"ok": True}


@router.get("/admin/organizations")
async def all_organizations(user: User = Depends(current_user)):
    if not user.is_super_admin:
        raise HTTPException(403, "Super admin only")
    return [out(o, "provider_keys") for o in await Organization.find().limit(500).to_list()]
