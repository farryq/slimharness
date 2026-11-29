Generate a clean, valid OpenAPI 3.1 specification (`openapi.yaml`) matching the provided API description.

Rules:
- Include `openapi: "3.1.0"`, `info` (`title`, `version`), and `paths` with explicit HTTP methods, `summary`, and `responses` (including `200`/`201` and error responses).
- Output ONLY `<file path="openapi.yaml">...</file>`.
