import os
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from backend import bingo_database_v2 as db
from backend.bingo_internal_auth import require_internal_auth
from backend.bingo_reviewer_auth import validate_discord_id
from backend.bingo_api_v2 import get_bingo_session

router = APIRouter()
internal = [Depends(require_internal_auth)]

def enabled():
    if (os.getenv('BINGO_HUB_V2_ENABLED', '').lower() != 'true'
        or os.getenv('BINGO_SCHEMA_V2_ENABLED', '').lower() != 'true'):
        raise HTTPException(503, 'Permanent hub is staged.')

@router.get('/api/internal/bingo/hub/{guild_id}', dependencies=internal)
def hub(guild_id: str):
    enabled()
    guild_id = validate_discord_id(guild_id)
    settings = db.get_settings(guild_id)
    return {'channel_id': settings.get('hub_channel_id'), 'message_id': settings.get('hub_message_id'),
            'collections': [{'collection_id': c['collection_id'], 'name': c['name']} for c in db.get_hub_collections(guild_id)]}

class Bind(BaseModel):
    channel_id: str
    message_id: str
    previous_message_id: str | None = None

@router.post('/api/internal/bingo/hub/{guild_id}/bind', dependencies=internal)
def bind(guild_id: str, payload: Bind):
    enabled()
    guild, channel, message = map(validate_discord_id, (guild_id, payload.channel_id, payload.message_id))
    with db.connect() as conn:
        row = conn.execute('SELECT config FROM bingo_settings WHERE guild_id=%s FOR UPDATE', (guild,)).fetchone()
        if not row or str(row['config'].get('hub_channel_id')) != channel:
            raise HTTPException(409, 'Hub channel does not match configuration.')
        existing = row['config'].get('hub_message_id')
        previous = (
            validate_discord_id(payload.previous_message_id)
            if payload.previous_message_id is not None
            else None
        )
        if previous is not None and str(existing) != previous and str(existing) != message:
            raise HTTPException(409, 'Hub registration has changed. Retry setup.')
        if existing and str(existing) != message:
            if previous != str(existing):
                raise HTTPException(409, 'A different hub is already registered.')
        conn.execute("UPDATE bingo_settings SET config=config || jsonb_build_object('hub_message_id', %s::text) WHERE guild_id=%s", (message, guild))
    return {'bound': True}

class Intent(BaseModel):
    user_id: str
    channel_id: str
    message_id: str
    collection_id: UUID

@router.post('/api/internal/bingo/hub/{guild_id}/intent', dependencies=internal)
def intent(guild_id: str, payload: Intent):
    enabled()
    guild, user, channel, message = map(validate_discord_id, (guild_id, payload.user_id, payload.channel_id, payload.message_id))
    with db.connect() as conn:
        row = conn.execute('SELECT config FROM bingo_settings WHERE guild_id=%s', (guild,)).fetchone()
        if not row or str(row['config'].get('hub_channel_id')) != channel or str(row['config'].get('hub_message_id')) != message:
            raise HTTPException(409, 'Hub is not registered.')
        collection = conn.execute('SELECT 1 FROM bingo_collections WHERE guild_id=%s AND collection_id=%s AND is_published AND show_on_hub', (guild, payload.collection_id)).fetchone()
        if not collection:
            raise HTTPException(404, 'Collection is no longer on the hub.')
        conn.execute('DELETE FROM bingo_launch_intents WHERE expires_at <= CURRENT_TIMESTAMP')
        conn.execute("""INSERT INTO bingo_launch_intents(guild_id,user_id,collection_id,expires_at) VALUES (%s,%s,%s,CURRENT_TIMESTAMP+INTERVAL '90 seconds') ON CONFLICT(guild_id,user_id) DO UPDATE SET collection_id=EXCLUDED.collection_id,expires_at=EXCLUDED.expires_at""", (guild,user,payload.collection_id))
    return {'saved': True}

@router.post('/api/bingo/v2/launch-selection')
def consume(session=Depends(get_bingo_session)):
    enabled()
    with db.connect() as conn:
        row = conn.execute('DELETE FROM bingo_launch_intents WHERE guild_id=%s AND user_id=%s AND expires_at>CURRENT_TIMESTAMP RETURNING collection_id', (session['guild_id'],session['user_id'])).fetchone()
        if row:
            valid = conn.execute('SELECT 1 FROM bingo_collections WHERE guild_id=%s AND collection_id=%s AND is_published', (session['guild_id'],row['collection_id'])).fetchone()
            if valid:
                return {'collection_id': str(row['collection_id'])}
    return {'collection_id': None}
