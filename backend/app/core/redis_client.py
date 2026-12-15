"""Single shared async Redis connection pool — used for rate-limit
counters (via slowapi's storage_uri) and refresh-token session tracking."""
import redis.asyncio as redis

from app.config.settings import settings

redis_client = redis.from_url(settings.REDIS_URL, decode_responses=True)