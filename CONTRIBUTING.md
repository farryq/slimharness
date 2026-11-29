# Contributing to `slimharness`

```bash
git clone https://github.com/farryq/slimharness.git
cd slimharness
pip install -e ".[dev]"
ruff check src tests plugins
pytest -v
```

New plugins belong in `plugins/<name>/` with `plugin.yaml`, `prompt.md`, and deterministic `verify.py`.
