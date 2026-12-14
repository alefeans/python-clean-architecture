from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.logger import setup_logger

logger = setup_logger(__name__)
# Any of these means Redis is unreachable, so throttling is skipped.
UNAVAILABLE = (RedisError, OSError)

# Counts a failure and starts the window on the first one, in a single atomic step.
RECORD_FAILURE = """
local failures = redis.call('INCR', KEYS[1])
if failures == 1 then
    redis.call('EXPIRE', KEYS[1], ARGV[1])
end
return failures
"""


class RedisLoginAttempts:
    """Counts failed logins in Redis, shared by every API replica.

    Each counter expires with its window, so nothing needs cleaning up. If Redis is
    unreachable, logins are allowed: an outage weakens throttling instead of blocking
    every user.
    """

    def __init__(self, redis: Redis, max_failures: int, window_seconds: int) -> None:
        self.redis = redis
        self.max_failures = max_failures
        self.window_seconds = window_seconds
        self.record_script = redis.register_script(RECORD_FAILURE)

    @staticmethod
    def _key(key: str) -> str:
        return f"login-failures:{key}"

    async def blocked_for(self, key: str) -> int | None:
        """Return the seconds until `key` may try again, or None if it is not blocked."""
        try:
            async with self.redis.pipeline(transaction=False) as pipe:
                pipe.get(self._key(key))
                pipe.ttl(self._key(key))
                failures, ttl = await pipe.execute()
        except UNAVAILABLE:
            logger.warning("login_throttle_unavailable", operation="blocked_for")
            return None
        if failures is None or int(failures) < self.max_failures or ttl <= 0:
            return None
        return ttl

    async def record_failure(self, key: str) -> None:
        """Count a failure for `key`."""
        try:
            await self.record_script(keys=[self._key(key)], args=[self.window_seconds])
        except UNAVAILABLE:
            logger.warning("login_throttle_unavailable", operation="record_failure")

    async def reset(self, key: str) -> None:
        """Forget the failures for `key`."""
        try:
            await self.redis.delete(self._key(key))
        except UNAVAILABLE:
            logger.warning("login_throttle_unavailable", operation="reset")
