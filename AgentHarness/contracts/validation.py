import json
from pathlib import Path

import jsonschema

SCHEMAS = Path(__file__).parent / "schemas"


def validate_btc(value, filename):
    schema = json.loads((SCHEMAS / filename).read_text(encoding="utf-8"))
    jsonschema.validate(value, schema)
