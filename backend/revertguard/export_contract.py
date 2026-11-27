import json
from pathlib import Path
from tempfile import TemporaryDirectory

from .api import create_app


def export() -> None:
    root = Path(__file__).resolve().parents[2]
    with TemporaryDirectory(prefix="revertguard-schema-") as directory:
        schema = create_app(f"{directory}/schema.sqlite3", step_delay=0).openapi()
    (root / "artifacts").mkdir(exist_ok=True)
    (root / "artifacts/openapi.json").write_text(json.dumps(schema, indent=2) + "\n")


if __name__ == "__main__":
    export()
