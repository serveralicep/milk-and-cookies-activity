import os
import random
import httpx
from fastapi import APIRouter, Depends, HTTPException, Header
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel, Field, StrictBool, field_validator
from starlette.concurrency import run_in_threadpool
from backend.auth import verify_discord_user, verify_guild_membership, DISCORD_API
from backend.bingo_database import connect, get_settings, get_challenges, add_challenges, edit_challenge

router = APIRouter(prefix='/api/bingo/studio')
security = HTTPBearer(auto_error=False)

async def studio_admin(credentials: HTTPAuthorizationCredentials = Depends(security), guild_id: str = Header(..., alias='X-Guild-ID')):
    if credentials is None:
        raise HTTPException(401, 'Discord authorization is required.')
    user = await verify_discord_user(credentials.credentials)
    member = await verify_guild_membership(credentials.credentials, guild_id, str(user['id']))
    token = os.environ.get('DISCORD_TOKEN')
    if not token:
        raise HTTPException(503, 'Studio permission verification is unavailable.')
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.get(f'{DISCORD_API}/guilds/{guild_id}', headers={'Authorization': f'Bot {token}'})
    except httpx.RequestError:
        raise HTTPException(503, 'Unable to verify administrator permissions.')
    if response.status_code != 200:
        raise HTTPException(503, 'Unable to verify administrator permissions.')
    guild = response.json()
    role_ids = set(member.get('roles', [])) | {guild_id}
    is_admin = str(guild.get('owner_id')) == str(user['id']) or any(
        str(role['id']) in role_ids and int(role['permissions']) & 8
        for role in guild.get('roles', [])
    )
    if not is_admin:
        raise HTTPException(403, 'Administrator permission is required.')
    settings = await run_in_threadpool(get_settings, guild_id)
    if not settings.get('hub_channel_id'):
        raise HTTPException(403, 'Raid Bingo is not configured in this server.')
    return guild_id

class ChallengeRequest(BaseModel):
    text: str = Field(min_length=1, max_length=80)

    @field_validator('text')
    @classmethod
    def clean_text(cls, value):
        value = value.strip()
        if not value or '\n' in value or '\r' in value:
            raise ValueError('Enter one non-empty challenge per line.')
        return value

class AddRequest(BaseModel):
    challenges: list[ChallengeRequest] = Field(min_length=1, max_length=100)

class SettingsRequest(BaseModel):
    free_space: StrictBool

@router.get('/access')
async def access(guild_id=Depends(studio_admin)):
    return {'is_admin': True}

@router.get('/challenges')
def list_challenges(guild_id=Depends(studio_admin)):
    return {'challenges': get_challenges(guild_id), 'free_space': get_settings(guild_id).get('free_space', True)}

@router.post('/challenges')
def add(request: AddRequest, guild_id=Depends(studio_admin)):
    return {'added': add_challenges(guild_id, [item.text for item in request.challenges])}

@router.put('/challenges/{challenge_id}')
def edit(challenge_id: int, request: ChallengeRequest, guild_id=Depends(studio_admin)):
    if not 0 < challenge_id < 2**63:
        raise HTTPException(400, 'Invalid challenge ID.')
    if not edit_challenge(guild_id, challenge_id, request.text):
        raise HTTPException(409, 'Challenge not found or duplicate text.')
    return {'updated': True}

def lock_pool(conn, guild_id):
    conn.execute('SELECT pg_advisory_xact_lock(hashtext(%s)::bigint)', ('bingo_challenges:' + guild_id,))

def pool_settings(conn, guild_id):
    row = conn.execute('SELECT config FROM bingo_settings WHERE guild_id=%s FOR UPDATE', (guild_id,)).fetchone()
    if not row or not row[0].get('hub_channel_id'):
        raise HTTPException(409, 'Raid Bingo is not configured.')
    return row[0]

def pool_count(conn, guild_id):
    return conn.execute('SELECT count(*) FROM bingo_challenges WHERE guild_id=%s', (guild_id,)).fetchone()[0]

@router.delete('/challenges/{challenge_id}')
def delete(challenge_id: int, guild_id=Depends(studio_admin)):
    if not 0 < challenge_id < 2**63:
        raise HTTPException(400, 'Invalid challenge ID.')
    with connect() as conn:
        lock_pool(conn, guild_id)
        settings = pool_settings(conn, guild_id)
        required = 24 if settings.get('free_space', True) else 25
        if pool_count(conn, guild_id) <= required:
            raise HTTPException(409, f'Keep at least {required} challenges. Add another before deleting.')
        result = conn.execute('DELETE FROM bingo_challenges WHERE guild_id=%s AND challenge_id=%s', (guild_id, challenge_id))
        if result.rowcount != 1:
            raise HTTPException(404, 'Challenge not found.')
    return {'deleted': True}

@router.put('/settings')
def settings(request: SettingsRequest, guild_id=Depends(studio_admin)):
    with connect() as conn:
        lock_pool(conn, guild_id)
        pool_settings(conn, guild_id)
        required = 24 if request.free_space else 25
        if pool_count(conn, guild_id) < required:
            raise HTTPException(409, f'Add at least {required} challenges first.')
        conn.execute("UPDATE bingo_settings SET config=jsonb_set(config, '{free_space}', to_jsonb(%s::boolean), true), updated_at=CURRENT_TIMESTAMP WHERE guild_id=%s", (request.free_space, guild_id))
    return {'free_space': request.free_space}

@router.get('/preview')
def preview(guild_id=Depends(studio_admin)):
    free = get_settings(guild_id).get('free_space', True)
    texts = [item['text'] for item in get_challenges(guild_id)]
    required = 24 if free else 25
    if len(texts) < required:
        raise HTTPException(409, f'Add at least {required} challenges first.')
    board = random.sample(texts, required)
    if free:
        board.insert(12, None)
    return {'board': board, 'completed': [12] if free else []}
