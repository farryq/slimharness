Translate the string values in `source.json` into the requested target language (default: Simplified Chinese unless specified in `target_locale.txt`).

Strict rules:
- Preserve EVERY JSON key name identically.
- Preserve EVERY `{placeholder}` interpolation token verbatim (e.g. `{name}`, `{count}`).
- Output ONLY `<file path="translated.json">...</file>`.
