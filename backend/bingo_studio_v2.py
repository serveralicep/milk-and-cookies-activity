import logging
from backend.bingo_notifications import notify_review
from datetime import datetime, timezone, timedelta
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from starlette.concurrency import run_in_threadpool
from backend import bingo_database_v2 as db
from backend.auth import verify_discord_user
from backend.bingo_studio import studio_admin
from backend.bingo_reviewer_auth import require_verification_reviewer
from backend.bingo_verification_v2 import verification_enabled, deliver_verification_request, recover_verification_delivery
from backend.bingo_publication_v2 import publication_enabled, recover_publication

router = APIRouter(prefix='/api/bingo/v2/studio')
security = HTTPBearer(auto_error=False)
logger = logging.getLogger(__name__)

async def studio_v2_admin(guild_id: str = Depends(studio_admin), credentials: HTTPAuthorizationCredentials = Depends(security)):
    if credentials is None:
        raise HTTPException(401, 'Discord authorization is required.')
    user = await verify_discord_user(credentials.credentials)
    user_id = str(user['id'])
    await require_verification_reviewer(guild_id, user_id)
    return dict(guild_id=guild_id, user_id=user_id)

@router.get('/access')
async def studio_access(session=Depends(studio_v2_admin)):
    auth = await require_verification_reviewer(
        session['guild_id'],
        session['user_id']
    )
    return dict(
        is_admin=True,
        is_owner=auth.get('is_owner') is True,
        verification_enabled=verification_enabled(),
        publication_enabled=publication_enabled()
    )

async def collection_for(session, collection_id):
    collection = await run_in_threadpool(db.get_collection, session['guild_id'], str(collection_id), False)
    if collection is None:
        raise HTTPException(404, 'Bingo collection not found.')
    return collection

@router.get('/collections/{collection_id}/verification/recovery')
async def verification_recovery_queue(collection_id: UUID, session=Depends(studio_v2_admin)):
    collection = await collection_for(session, collection_id)
    requests = await run_in_threadpool(db.get_verification_recovery_queue, session['guild_id'], str(collection_id), 100)
    return dict(collection_id=str(collection_id), collection_name=collection['name'], verification_enabled=verification_enabled(), requests=requests)

@router.post('/collections/{collection_id}/verification/{request_id}/recover')
async def recover_verification(collection_id: UUID, request_id: UUID, session=Depends(studio_v2_admin)):
    if not verification_enabled():
        raise HTTPException(503, 'Bingo verification is disabled.')
    guild, collection, request_id = session['guild_id'], str(collection_id), str(request_id)
    request = await run_in_threadpool(db.get_verification_request, guild, collection, request_id)
    if not request:
        raise HTTPException(404, 'Verification request not found.')
    if request['status'] != 'pending':
        raise HTTPException(409, 'Request already reviewed.')
    status = request['delivery_status']
    if status == 'sending' and request.get('delivery_attempted_at'):
        if request['delivery_attempted_at'] > datetime.now(timezone.utc)-timedelta(minutes=5):
            raise HTTPException(409, 'Delivery is still processing.')
    if status == 'delivered' and request.get('buttons_activated'):
        return {'status': 'already_delivered', 'buttons_activated': True}
    if status in ('not_sent', 'failed'):
        result = await deliver_verification_request(guild, collection, request_id)
    elif status in ('sending', 'uncertain', 'delivered'):
        result = await recover_verification_delivery(guild, collection, request_id)
    else:
        raise HTTPException(409, 'Request cannot be recovered.')
    logger.info('Verification recovery admin=%s request=%s result=%s', session['user_id'], request_id, result.get('status'))
    return result

@router.get('/collections/{collection_id}/publication/recovery')
async def publication_recovery_queue(collection_id: UUID, session=Depends(studio_v2_admin)):
    collection = await collection_for(session, collection_id)
    records = await run_in_threadpool(db.get_publication_recovery_queue, session['guild_id'], str(collection_id), 100)
    return dict(collection_id=str(collection_id), collection_name=collection['name'], publication_enabled=publication_enabled(), publications=records)

@router.post('/collections/{collection_id}/publication/{publication_id}/recover')
async def recover_publication_route(collection_id: UUID, publication_id: UUID, session=Depends(studio_v2_admin)):
    if not publication_enabled():
        raise HTTPException(503, 'Bingo publication is disabled.')
    await collection_for(session, collection_id)
    result = await recover_publication(session['guild_id'], str(collection_id), str(publication_id))
    logger.info('Publication recovery admin=%s publication=%s result=%s', session['user_id'], publication_id, result.get('status'))
    return result

# Collection management (all routes require fresh administrator authorization).
import os
import httpx
from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictStr
from backend.bingo_reviewer_auth import validate_discord_id
from backend.bingo_verification_v2 import validate_verification_channel

class StudioModel(BaseModel):
    model_config = ConfigDict(extra='forbid')

class CollectionDetails(StudioModel):
    name: StrictStr = Field(min_length=1, max_length=60)
    description: StrictStr = Field(default='', max_length=500)

class PublicationState(StudioModel):
    is_published: StrictBool

class HubVisibility(StudioModel):
    show_on_hub: StrictBool

class DisplayOrder(StudioModel):
    display_order: int = Field(strict=True, ge=0, le=10000)

class Challenge(StudioModel):
    text: StrictStr = Field(min_length=1, max_length=80)

class ChallengeBatch(StudioModel):
    challenges: list[Challenge] = Field(min_length=1, max_length=100)

class CollectionSettings(StudioModel):
    free_space: StrictBool | None = None
    board_size: int | None = Field(default=None, strict=True, ge=5, le=5)
    theme: StrictStr | None = Field(default=None, min_length=1, max_length=60)
    completion_symbol: StrictStr | None = Field(default=None, min_length=1, max_length=16)
    publication_enabled: StrictBool | None = None
    verification_required: StrictBool | None = None
    publication_channel_id: StrictStr | None = None
    verification_channel_id: StrictStr | None = None

class GlobalChannels(StudioModel):
    publication_channel_id: StrictStr | None = None
    verification_channel_id: StrictStr | None = None

async def db_call(fn, *args):
    try:
        return await run_in_threadpool(fn, *args)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc

async def validate_channels(guild_id, changes):
    token = os.environ.get('DISCORD_TOKEN')
    for key in ('publication_channel_id', 'verification_channel_id'):
        value = changes.get(key)
        if value is None:
            continue
        channel_id = validate_discord_id(value)
        if not token:
            raise HTTPException(503, 'Channel validation unavailable.')
        try:
            async with httpx.AsyncClient(timeout=15) as client:
                if key == 'verification_channel_id':
                    result = await validate_verification_channel(client, guild_id, channel_id, token)
                    if result['status'] != 'valid':
                        raise HTTPException(409, 'Select a private administrator verification channel.')
                else:
                    response = await client.get(f'https://discord.com/api/v10/channels/{channel_id}', headers={'Authorization': f'Bot {token}'})
                    response.raise_for_status()
                    channel = response.json()
                    if str(channel.get('guild_id')) != guild_id or channel.get('type') != 0:
                        raise HTTPException(409, 'Select a text channel in this server.')
        except httpx.HTTPError as exc:
            raise HTTPException(503, 'Unable to validate Discord channel.') from exc
        changes[key] = channel_id
    return changes

@router.get('/collections')
async def list_collections(session=Depends(studio_v2_admin)):
    return {'collections': await db_call(db.get_collections, session['guild_id'], False)}

@router.post('/collections', status_code=201)
async def create_collection(payload: CollectionDetails, session=Depends(studio_v2_admin)):
    return {'collection': await db_call(db.create_collection, session['guild_id'], payload.name, payload.description)}

@router.get('/collections/{collection_id}')
async def get_collection(collection_id: UUID, session=Depends(studio_v2_admin)):
    collection = await collection_for(session, collection_id)
    challenges = await db_call(db.get_challenges, session['guild_id'], str(collection_id))
    return {'collection': collection, 'challenge_count': len(challenges), 'required_challenges': db.required_challenges(collection)}

@router.put('/collections/{collection_id}')
async def edit_collection(collection_id: UUID, payload: CollectionDetails, session=Depends(studio_v2_admin)):
    await collection_for(session, collection_id)
    return {'collection': await db_call(db.update_collection_details, session['guild_id'], str(collection_id), payload.name, payload.description)}

@router.put('/collections/{collection_id}/published')
async def publish_collection(collection_id: UUID, payload: PublicationState, session=Depends(studio_v2_admin)):
    await collection_for(session, collection_id)
    return {'collection': await db_call(db.set_collection_published, session['guild_id'], str(collection_id), payload.is_published), 'hub_sync_pending': True}

@router.put('/collections/{collection_id}/hub-visibility')
async def hub_visibility(collection_id: UUID, payload: HubVisibility, session=Depends(studio_v2_admin)):
    await collection_for(session, collection_id)
    return {'collection': await db_call(db.set_collection_hub_visibility, session['guild_id'], str(collection_id), payload.show_on_hub), 'hub_sync_pending': True}

@router.put('/collections/{collection_id}/display-order')
async def display_order(collection_id: UUID, payload: DisplayOrder, session=Depends(studio_v2_admin)):
    await collection_for(session, collection_id)
    return {'collection': await db_call(db.set_collection_display_order, session['guild_id'], str(collection_id), payload.display_order), 'hub_sync_pending': True}

@router.get('/collections/{collection_id}/challenges')
async def challenges(collection_id: UUID, session=Depends(studio_v2_admin)):
    collection = await collection_for(session, collection_id)
    items = await db_call(db.get_challenges, session['guild_id'], str(collection_id))
    return {'challenges': items, 'free_space': collection['config']['free_space'], 'required_challenges': db.required_challenges(collection)}

@router.post('/collections/{collection_id}/challenges')
async def add_challenges(collection_id: UUID, payload: ChallengeBatch, session=Depends(studio_v2_admin)):
    await collection_for(session, collection_id)
    return {'added': await db_call(db.add_challenges, session['guild_id'], str(collection_id), [item.text for item in payload.challenges])}

@router.put('/collections/{collection_id}/challenges/{challenge_id}')
async def edit_challenge(collection_id: UUID, challenge_id: int, payload: Challenge, session=Depends(studio_v2_admin)):
    await collection_for(session, collection_id)
    if not 0 < challenge_id < 2**63:
        raise HTTPException(400, 'Invalid challenge ID.')
    if not await db_call(db.edit_challenge, session['guild_id'], str(collection_id), challenge_id, payload.text):
        raise HTTPException(404, 'Challenge not found.')
    return {'updated': True}

@router.delete('/collections/{collection_id}/challenges/{challenge_id}')
async def delete_challenge(collection_id: UUID, challenge_id: int, session=Depends(studio_v2_admin)):
    await collection_for(session, collection_id)
    if not 0 < challenge_id < 2**63:
        raise HTTPException(400, 'Invalid challenge ID.')
    if not await db_call(db.delete_challenge, session['guild_id'], str(collection_id), challenge_id):
        raise HTTPException(404, 'Challenge not found.')
    return {'deleted': True}

@router.get('/collections/{collection_id}/preview')
async def preview(collection_id: UUID, session=Depends(studio_v2_admin)):
    collection = await collection_for(session, collection_id)
    board = await db_call(db.generate_board, session['guild_id'], str(collection_id))
    return {'preview': board, 'collection': collection}

@router.patch('/collections/{collection_id}/settings')
async def settings(collection_id: UUID, payload: CollectionSettings, session=Depends(studio_v2_admin)):
    await collection_for(session, collection_id)
    changes = payload.model_dump(exclude_unset=True)
    changes = await db_call(db.validate_collection_settings, changes)
    await validate_channels(session['guild_id'], changes)
    return {'collection': await db_call(db.update_collection_settings, session['guild_id'], str(collection_id), changes)}

@router.get('/settings')
async def global_settings(session=Depends(studio_v2_admin)):
    config = await db_call(db.get_settings, session['guild_id'])
    return {'settings': {key: config.get(key) for key in ('hub_channel_id', 'publication_channel_id', 'verification_channel_id')}}

@router.patch('/settings')
async def update_global_settings(payload: GlobalChannels, session=Depends(studio_v2_admin)):
    changes = await validate_channels(session['guild_id'], payload.model_dump(exclude_unset=True))
    config = await db_call(db.update_settings, session['guild_id'], changes)
    return {'settings': {key: config.get(key) for key in ('hub_channel_id', 'publication_channel_id', 'verification_channel_id')}}

# Verification history and owner-only revocation. Original review is immutable.
from fastapi import Query
import asyncio
from backend.discord_members import get_member_profiles

class RevocationBody(StudioModel):
    reason: StrictStr = Field(min_length=1, max_length=500)


def verification_history_rows(guild, collection, offset):
    with db.connect() as conn:
        rows = conn.execute('''SELECT r.request_id, r.user_id, r.card_id,
            r.status, r.requested_lines, r.reviewer_id, r.reviewed_at,
            r.created_at, r.revoked_at, r.revoked_by, r.revocation_reason,
            r.revoked_line_count,
            (SELECT count(*) FROM bingo_verified_lines v WHERE
             v.guild_id=r.guild_id AND v.collection_id=r.collection_id
             AND v.request_id=r.request_id) AS credited_lines
            FROM bingo_verification_requests r
            WHERE r.guild_id=%s AND r.collection_id=%s
            ORDER BY r.created_at DESC, r.request_id DESC LIMIT 51 OFFSET %s''',
            (guild, collection, offset)).fetchall()
        return [dict(r) for r in rows]


@router.get('/collections/{collection_id}/verification/history')
async def verification_history(collection_id: UUID, offset: int = Query(0, ge=0, le=100000), session=Depends(studio_v2_admin)):
    await collection_for(session, collection_id)
    auth = await require_verification_reviewer(session['guild_id'], session['user_id'])
    rows = await run_in_threadpool(verification_history_rows, session['guild_id'], str(collection_id), offset)
    page = rows[:50]
    ids = list(dict.fromkeys(str(r[k]) for r in page for k in ('user_id', 'reviewer_id', 'revoked_by') if r.get(k)))
    try:
        profiles = await asyncio.wait_for(get_member_profiles(session['guild_id'], ids), timeout=8)
    except Exception:
        logger.warning('Verification history profile lookup unavailable')
        profiles = {}
    for r in page:
        for key, target in [('user_id', 'member'), ('reviewer_id', 'reviewer'), ('revoked_by', 'revoker')]:
            r[target] = profiles.get(str(r.get(key)))
    return dict(requests=page, has_more=len(rows)>50, can_revoke=auth['is_owner'] is True)


def revoke_approved_request(guild, collection, request_id, owner, reason):
    with db.connect() as conn:
        db.lock_collection(conn, guild, collection)
        row = conn.execute('''SELECT * FROM bingo_verification_requests
            WHERE guild_id=%s AND collection_id=%s AND request_id=%s FOR UPDATE''',
            (guild, collection, request_id)).fetchone()
        if not row:
            raise HTTPException(404, 'Verification request not found.')
        if row['revoked_at'] is not None:
            return dict(status='already_revoked', removed_lines=0)
        if row['status'] != 'approved':
            raise HTTPException(409, 'Only approved requests can be revoked.')
        removed = conn.execute('''DELETE FROM bingo_verified_lines
            WHERE guild_id=%s AND collection_id=%s AND request_id=%s
            AND user_id=%s AND card_id=%s''',
            (guild, collection, request_id, row['user_id'], row['card_id'])).rowcount
        conn.execute('''UPDATE bingo_verification_requests SET revoked_at=CURRENT_TIMESTAMP,
            revoked_by=%s, revocation_reason=%s, revoked_line_count=%s
            WHERE guild_id=%s AND collection_id=%s AND request_id=%s''',
            (owner, reason, removed, guild, collection, request_id))
        return dict(status='revoked', removed_lines=removed, user_id=str(row['user_id']))


@router.post('/collections/{collection_id}/verification/{request_id}/revoke')
async def revoke_verification(collection_id: UUID, request_id: UUID, payload: RevocationBody, session=Depends(studio_v2_admin)):
    auth = await require_verification_reviewer(session['guild_id'], session['user_id'])
    if auth['is_owner'] is not True:
        raise HTTPException(403, 'Only the server owner can revoke approvals.')
    reason = payload.reason.strip()
    if not reason:
        raise HTTPException(422, 'A revocation reason is required.')
    result = await run_in_threadpool(revoke_approved_request, session['guild_id'], str(collection_id), str(request_id), session['user_id'], reason)
    if result.get('status') == 'revoked':
        await notify_review(session['guild_id'], str(collection_id), result['user_id'], session['user_id'], 'revoked', result['removed_lines'], reason, str(request_id))
    return result

# ============================================================
# BINGO REWARD CONFIGURATION
# ============================================================

from backend.bingo_reward_roles import (
    require_reward_owner,
    get_eligible_reward_roles,
    validate_reward_role,
)


from typing import Literal


class RewardSettings(StudioModel):

    enabled: StrictBool

    role_id: StrictStr | None = None

    duration_hours: int = Field(
        default=72,
        strict=True,
        ge=1,
        le=720
    )

    notify_members: StrictBool = True

    reward_mode: Literal[
        "timed",
        "exclusive",
        "permanent"
    ] = "timed"


@router.get('/rewards/settings')
async def reward_settings(
    session=Depends(studio_v2_admin)
):

    await require_reward_owner(session)

    settings = await db_call(
        db.get_reward_settings,
        session['guild_id']
    )

    return {'settings': settings}


@router.get('/rewards/roles')
async def reward_roles(
    session=Depends(studio_v2_admin)
):

    await require_reward_owner(session)

    roles = await get_eligible_reward_roles(
        session['guild_id']
    )

    return {'roles': roles}


@router.patch('/rewards/settings')
async def update_reward_settings(
    payload: RewardSettings,
    session=Depends(studio_v2_admin)
):

    await require_reward_owner(session)

    guild_id = session['guild_id']

    role_id = payload.role_id

    if payload.enabled:

        if not role_id:

            raise HTTPException(
                400,
                'Select a reward role first.'
            )

        role_id = await validate_reward_role(
            guild_id,
            role_id
        )

    elif role_id:

        role_id = validate_discord_id(role_id)

    settings = await db_call(
        db.save_reward_settings,
        guild_id,
        payload.enabled,
        role_id,
        payload.duration_hours,
        payload.notify_members,
        payload.reward_mode
    )

    logger.info(
        'Bingo reward settings updated guild=%s owner=%s',
        guild_id,
        session['user_id']
    )

    return {'settings': settings}


# ============================================================
# CARD GENERATION SETTINGS
# ============================================================

from typing import Literal


class GenerationSettingsRequest(StudioModel):

    enabled: StrictBool

    max_generations: int = Field(
        ge=1,
        le=100,
        strict=True
    )

    reset_hours: int = Field(
        ge=1,
        le=720,
        strict=True
    )

    reset_mode: Literal["rolling", "fixed"]

    first_card_free: StrictBool

    show_remaining: StrictBool

    show_reset_time: StrictBool


class GenerationResetRequest(StudioModel):

    user_id: StrictStr = Field(
        pattern=r"^[0-9]{17,20}$"
    )


@router.get('/collections/{collection_id}/generation/settings')
def retrieve_generation_settings(
    collection_id: UUID,
    session=Depends(studio_v2_admin)
):

    with db.connect() as conn:

        try:
            db.lock_collection(
                conn,
                session["guild_id"],
                str(collection_id)
            )
        except ValueError as error:
            raise HTTPException(
                status_code=404,
                detail="Bingo collection not found."
            ) from error

        settings = db.generation_limits.get_settings(
            conn,
            session["guild_id"],
            str(collection_id)
        )

    return {"settings": settings}


@router.patch('/collections/{collection_id}/generation/settings')
def save_generation_settings(
    collection_id: UUID,
    request: GenerationSettingsRequest,
    session=Depends(studio_v2_admin)
):

    with db.connect() as conn:

        try:
            db.lock_collection(
                conn,
                session["guild_id"],
                str(collection_id)
            )
        except ValueError as error:
            raise HTTPException(
                status_code=404,
                detail="Bingo collection not found."
            ) from error

        settings = db.generation_limits.update_settings(
            conn,
            session["guild_id"],
            str(collection_id),
            request.model_dump()
        )

    logger.info(
        "Generation settings updated admin=%s collection=%s",
        session["user_id"],
        collection_id
    )

    return {"settings": settings}


@router.post('/collections/{collection_id}/generation/reset')
def reset_generation_allowance(
    collection_id: UUID,
    request: GenerationResetRequest,
    session=Depends(studio_v2_admin)
):

    with db.connect() as conn:

        try:
            db.lock_collection(
                conn,
                session["guild_id"],
                str(collection_id)
            )
        except ValueError as error:
            raise HTTPException(
                status_code=404,
                detail="Bingo collection not found."
            ) from error

        result = db.generation_limits.reset_member_allowance(
            conn,
            session["guild_id"],
            str(collection_id),
            request.user_id
        )

    logger.info(
        "Generation allowance reset admin=%s collection=%s member=%s",
        session["user_id"],
        collection_id,
        request.user_id
    )

    return result


# ============================================================
# GENERATION MEMBER SELECTOR
# ============================================================

from backend.discord_members import get_member_profiles


def load_generation_members(guild_id, collection_id):

    with db.connect() as conn:

        return db.generation_limits.list_generation_members(
            conn,
            guild_id,
            collection_id
        )


@router.get("/collections/{collection_id}/generation/members")
async def retrieve_generation_members(
    collection_id: UUID,
    session=Depends(studio_v2_admin)
):

    await collection_for(session, collection_id)

    guild_id = session["guild_id"]

    members = await run_in_threadpool(
        load_generation_members,
        guild_id,
        str(collection_id)
    )

    profiles = await get_member_profiles(
        guild_id,
        [member["user_id"] for member in members]
    )

    for member in members:

        profile = profiles.get(
            member["user_id"],
            {}
        )

        member.update({
            "display_name": (
                profile.get("display_name")
                or "Unknown Member"
            ),
            "username": profile.get("username"),
            "avatar_url": profile.get("avatar_url")
        })

    members.sort(
        key=lambda member: (
            member["display_name"].casefold(),
            member["user_id"]
        )
    )

    return {"members": members}
