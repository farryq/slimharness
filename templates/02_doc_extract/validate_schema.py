import json
import sys
from pathlib import Path
from jsonschema import validate

data = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
schema = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
validate(instance=data, schema=schema)
print("SCHEMA VALIDATION PASSED:", data["contract_id"])
