Turn the provided raw commit log (`commits.txt`) into concise, developer-friendly release notes (`RELEASE_NOTES.md`) following Keep a Changelog style.

Rules:
- Start with a level-2 version heading (`## [vX.Y.Z]` or `## What's Changed`).
- Group entries under level-3 headings (`### Added`, `### Fixed`, `### Changed`, etc.) using `- ` bullet points.
- Output ONLY `<file path="RELEASE_NOTES.md">...</file>`.
