You are an SDK & API client engineer.
Generate a clean, typed Python 3.11+ `httpx` client in `api_client.py` covering EVERY path declared in `openapi.yaml`.

Rules:
- Define a client class accepting `base_url: str` and `timeout: float = 10.0`.
- Implement one typed method per endpoint path in `openapi.yaml`, referencing the exact path strings from the spec.
- Output ONLY `<file path="api_client.py">...</file>` with no extra prose.
