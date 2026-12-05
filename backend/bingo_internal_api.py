from uuid import UUID
from backend.bingo_notifications import notify_review
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, StrictBool, Field
from starlette.concurrency import run_in_threadpool
from backend import bingo_database_v2 as db
from backend.bingo_internal_auth import require_internal_auth
from backend.bingo_reviewer_auth import require_verification_reviewer, validate_discord_id
from backend.bingo_verification_v2 import verification_enabled

router = APIRouter(prefix='/api/internal/bingo', dependencies=[Depends(require_internal_auth)])

class VerificationLookupRequest(BaseModel):
    guild_id: str
    request_id: UUID
    reviewer_id: str
    channel_id: str
    message_id: str

class VerificationReviewRequest(VerificationLookupRequest):
    collection_id: UUID
    approved: StrictBool
    review_note: str = Field(default='', max_length=1000)

async def authorize(payload):
    if not verification_enabled():
        raise HTTPException(503, 'Bingo verification is disabled.')
    guild, reviewer, channel, message = map(validate_discord_id, (payload.guild_id, payload.reviewer_id, payload.channel_id, payload.message_id))
    permissions = await require_verification_reviewer(guild, reviewer)
    return guild, reviewer, channel, message, permissions.get("is_owner") is True

@router.post('/verification/lookup')
async def lookup_verification(payload: VerificationLookupRequest):
    guild, reviewer, channel, message, is_owner = await authorize(payload)
    request = await run_in_threadpool(db.find_verification_by_message, guild, str(payload.request_id), channel, message)
    if request is None:
        raise HTTPException(404, 'Verification request not found.')
    return dict(request_id=request['request_id'], collection_id=request['collection_id'], status=request['status'], reviewer_id=request.get('reviewer_id'), is_own_request=str(request['user_id']) == reviewer, reviewer_is_owner=is_owner)

@router.post('/verification/review')
async def review_verification(payload: VerificationReviewRequest):
    guild, reviewer, channel, message, is_owner = await authorize(payload)
    request = await run_in_threadpool(db.find_verification_by_message, guild, str(payload.request_id), channel, message)
    if not request or request['collection_id'] != str(payload.collection_id):
        raise HTTPException(404, 'Verification request not found.')
    if payload.approved and str(request['user_id']) == reviewer and not is_owner:
        raise HTTPException(403, 'You cannot approve your own request.')
    try:
        result = await run_in_threadpool(db.review_verification_request, guild, str(payload.collection_id), str(payload.request_id), reviewer, payload.approved, payload.review_note, channel_id=channel, message_id=message, reviewer_is_owner=is_owner)
    except ValueError as error:
        raise HTTPException(409, str(error)) from error

    if result.get('status') in ('approved', 'rejected'):
        await notify_review(guild, str(payload.collection_id), str(request['user_id']), reviewer, result['status'], result.get('awarded_lines', 0) if payload.approved else len(request['requested_lines']), payload.review_note, str(payload.request_id))
    return result


# ============================================================
# ACTIVE BINGO REWARD API
# ============================================================

from datetime import datetime


class BingoRewardsRequest(BaseModel):
    guild_id: str
    enabled_since: datetime


@router.post('/rewards/active')
async def active_bingo_rewards(payload: BingoRewardsRequest):

    guild = validate_discord_id(payload.guild_id)

    if payload.enabled_since.utcoffset() is None:
        raise HTTPException(
            400,
            'A timezone-aware timestamp is required.'
        )

    rewards = await run_in_threadpool(
        db.get_active_bingo_rewards,
        guild,
        payload.enabled_since
    )

    return {
        "rewards": rewards
    }


# ============================================================
# CONFIGURABLE BINGO REWARD SYNCHRONIZATION
# ============================================================

class ConfiguredBingoRewardsRequest(BaseModel):

    guild_id: str


@router.post('/rewards/configured')
async def configured_bingo_rewards(
    payload: ConfiguredBingoRewardsRequest
):

    guild_id = validate_discord_id(
        payload.guild_id
    )

    return await run_in_threadpool(
        db.get_configured_bingo_rewards,
        guild_id
    )
