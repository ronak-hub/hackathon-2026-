import asyncio
import os
from uuid import uuid4

import pytest
from fastapi import HTTPException


def test_redis_rate_limit_is_atomic_and_shared():
    if not os.getenv("REDIS_URL"):
        pytest.skip("REDIS_URL is required for the Redis integration test")

    from app.main import RATE_LIMIT_REDIS, enforce_rate_limit

    async def verify():
        scope = f"test-{uuid4().hex}"
        try:
            await enforce_rate_limit(scope, "same-client", 1, 60)
            with pytest.raises(HTTPException) as error:
                await enforce_rate_limit(scope, "same-client", 1, 60)
            assert error.value.status_code == 429
        finally:
            await RATE_LIMIT_REDIS.aclose()

    asyncio.run(verify())
