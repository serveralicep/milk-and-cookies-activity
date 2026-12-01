import logging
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
    return dict(is_admin=True, verification_enabled=verification_enabled(), publication_enabled=publication_enabled())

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
