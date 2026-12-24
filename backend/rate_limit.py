import time
import asyncio
from fastapi import HTTPException

class TokenBucket:

    def __init__(self):
        self.capacity = 5
        self.curr_capacity = 5
        self.refill_rate = 0.3
        self.last_token_time = time.monotonic()
        self.lock = asyncio.Lock()

    async def requested(self):

        async with self.lock:

            now = time.monotonic()

            self.curr_capacity = min(
                self.capacity,
                self.curr_capacity + self.refill_rate * (now - self.last_token_time)
            )

            self.last_token_time = now

            if self.curr_capacity < 1:
                return False

            self.curr_capacity -= 1
            return True
limiter = TokenBucket()            