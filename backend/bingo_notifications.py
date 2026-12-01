"""Best-effort private notifications after committed verification transitions."""
import os
import logging
import asyncio
import httpx
from starlette.concurrency import run_in_threadpool
from backend import bingo_database_v2 as db
from backend.discord_members import get_member_profiles

logger = logging.getLogger(__name__)

async def notify_review(guild, collection_id, user_id, reviewer_id, status, count, reason, request_id):
    try:
        await asyncio.wait_for(_send(guild, collection_id, user_id, reviewer_id, status, count, reason), timeout=8)
    except Exception as exc:
        logger.warning("Bingo review DM unavailable: request=%s error=%s", request_id, type(exc).__name__)

async def _send(guild, collection_id, user_id, reviewer_id, status, count, reason):
    token = os.environ.get('DISCORD_TOKEN')
    if not token:
        raise RuntimeError('Missing bot token')
    collection = await run_in_threadpool(db.get_collection, guild, collection_id, False)
    name = (collection or {}).get('name', 'Bingo')
    try:
        profiles = await asyncio.wait_for(get_member_profiles(guild, [reviewer_id]), timeout=2)
        reviewer = profiles.get(str(reviewer_id), {}).get('display_name') or 'Server administrator'
    except Exception:
        reviewer = 'Server administrator'
    title, label, color, detail = {
        'approved': ('Approved', 'Verified Bingos', 0xA8B9A5, 'Your verified Bingos have been added to the leaderboard.'),
        'rejected': ('Rejected', 'Rejected Bingos', 0xC3A4A4, 'Your card progress remains unchanged. You may request verification again.'),
        'revoked': ('Approval Revoked', 'Removed verified Bingos', 0xC3A4A4, 'Your card progress remains unchanged. You may request verification again.')
    }[status]
    fields = [{'name': label, 'value': str(count), 'inline': True}, {'name': 'Reviewed by', 'value': reviewer[:1024], 'inline': True}]
    if reason:
        fields.append({'name': 'Reason', 'value': str(reason)[:1024]})
    embed = {'title': f'♡ Bingo {title} ♡', 'description': f'{name} — {detail}', 'color': color, 'fields': fields, 'footer': {'text': '୨୧ Milk and Cookies ♡'}}
    async with httpx.AsyncClient(base_url='https://discord.com/api/v10', headers={'Authorization': f'Bot {token}'}, timeout=3) as client:
        channel = await client.post('/users/@me/channels', json={'recipient_id': str(user_id)})
        channel.raise_for_status()
        result = await client.post(f"/channels/{channel.json()['id']}/messages", json={'embeds': [embed], 'allowed_mentions': {'parse': []}})
        result.raise_for_status()
