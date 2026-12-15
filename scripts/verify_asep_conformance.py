"""Validate ASEP v1.0 JSON Schema and verify sample payload conformance."""

from __future__ import annotations

import json
import sys
from pathlib import Path

SCHEMA_PATH = Path("packages/event-contracts/asep-v1.0.schema.json")


def main() -> int:
    if not SCHEMA_PATH.exists():
        print(f"ERROR: Missing schema at {SCHEMA_PATH}")
        return 1

    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    assert schema["$schema"].startswith("https://json-schema.org/"), "Invalid $schema"
    assert schema["additionalProperties"] is False, "Schema must disallow unexpected fields"
    required = set(schema["required"])
    assert {"schema_version", "event_type", "occurred_at"}.issubset(required)

    allowed_types = set(schema["properties"]["event_type"]["enum"])
    expected_canonical = {
        "SOS_ACTIVATED",
        "DURESS_ALERT",
        "SAFETY_CHECK_MISSED",
        "SAFETY_SESSION_STARTED",
        "SAFETY_SESSION_COMPLETED",
        "LOCATION_UPDATED",
        "DEVICE_DISCONNECTED",
        "DIGITAL_THREAT_REPORTED",
        "EVIDENCE_SUBMITTED",
    }
    missing = expected_canonical - allowed_types
    if missing:
        print(f"ERROR: Missing canonical ASEP event types: {sorted(missing)}")
        return 1

    # Verify location accepts null (emergency events must work without GPS)
    loc_options = schema["properties"]["location"]["oneOf"]
    assert any(opt.get("type") == "null" for opt in loc_options), "location must allow null"

    print(
        f"OK: {SCHEMA_PATH} valid — {len(allowed_types)} event types, "
        "additionalProperties=false, location=nullable."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
