import asyncio
from backend.rate_limit import TokenBucket


def test_new_bucket_allows_five_requests():
    async def run():
        bucket = TokenBucket()
        for _ in range(5):
            assert await bucket.requested() is True

    asyncio.run(run())


def test_sixth_request_is_refused():
    async def run():
        bucket = TokenBucket()
        for _ in range(5):
            await bucket.requested()
        assert await bucket.requested() is False

    asyncio.run(run())


def test_bucket_refills_over_time():
    async def run():
        bucket = TokenBucket()
        for _ in range(5):
            await bucket.requested()
        assert await bucket.requested() is False

        bucket.last_token_time -= 4  # pretend 4 seconds passed
        assert await bucket.requested() is True
        assert await bucket.requested() is False

    asyncio.run(run())