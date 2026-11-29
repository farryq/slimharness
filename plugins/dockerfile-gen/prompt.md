Generate a lean, production-ready `Dockerfile` for the provided project artifact.

Strict security & best-practice rules:
- Pin an explicit base image tag (do NOT use `:latest`).
- Create and switch to a non-root `USER`.
- Never hardcode API keys or passwords in `ENV` or `ARG`.
- End with an explicit `CMD` or `ENTRYPOINT`.
- Output ONLY `<file path="Dockerfile">...</file>`.
