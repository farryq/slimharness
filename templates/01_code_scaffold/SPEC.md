# Spec: In-Memory Token Bucket Rate Limiter

Implement a zero-dependency Python 3.11+ token bucket rate limiter in `rate_limiter.py` and a thorough pytest test suite in `test_rate_limiter.py`.

## Requirements
1. Class `TokenBucket`:
   - `__init__(self, capacity: float, refill_rate: float, clock: Callable[[], float] = time.monotonic)`
   - Raises `ValueError` if `capacity <= 0` or `refill_rate <= 0`.
   - Starts full (`tokens == capacity`).
   - `allow(self, cost: float = 1.0) -> bool`: refills tokens based on elapsed time from `clock()`, caps at `capacity`; if `cost <= 0`, raises `ValueError`; if enough tokens exist, deducts `cost` and returns `True`, else returns `False`.
   - `remaining(self) -> float`: refills based on current `clock()` and returns remaining tokens.
2. `test_rate_limiter.py`:
   - Uses a deterministic fake clock (no `time.sleep`).
   - Tests initial burst, exhaustion, gradual refill, capacity cap, and invalid inputs (`ValueError`).

Output both files using `<file path="rate_limiter.py">...</file>` and `<file path="test_rate_limiter.py">...</file>`.
