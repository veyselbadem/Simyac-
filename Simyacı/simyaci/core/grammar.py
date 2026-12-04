"""Grammar utilities for JSON schema to GBNF conversion and JSON output validation."""

from __future__ import annotations

import json
from typing import Any, Dict, Optional, Type

from pydantic import BaseModel


def json_schema_to_gbnf(schema: Dict[str, Any]) -> str:
    """Basit Pydantic JSON schema -> GBNF (GBNF - Grammar-Based NF) dönüştürücü.

    Pydantic JSON schema'yi GBNF formatına dönüştürür.
    GBNF, JSON Schema'den türetilen kısıtlamalı bir dil biçimidir.

    Dönüşüm kuralları:
    - string -> @string (ve enum/format kısıtlamaları)
    - integer -> @integer (min/max kısıtlamaları)
    - number -> @number (min/max kısıtlamaları)
    - boolean -> @boolean
    - array -> @array (items kısıtlaması)
    - object -> @object (properties kısıtlaması)
    """

    if not schema:
        return ""

    gbnf_parts: list[str] = []

    def convert_type(schema_part: Dict[str, Any]) -> str:
        """Bir JSON Schema fragmentını GBNF'a dönüştürür."""
        type_ = schema_part.get("type", "")
        parts: list[str] = []

        if type_ == "string":
            parts.append("@string")
            # Enum kısıtlaması
            if "enum" in schema_part:
                enum_vals = schema_part["enum"]
                if len(enum_vals) <= 10:
                    literals = " | ".join(json.dumps(v) for v in enum_vals)
                    parts.append(f"({literals})")
            # Format kısıtlaması
            if "format" in schema_part:
                parts.append(schema_part["format"])

        elif type_ == "integer":
            parts.append("@integer")
            if "minimum" in schema_part:
                parts.append(f"@min({schema_part['minimum']})")
            if "maximum" in schema_part:
                parts.append(f"@max({schema_part['maximum']})")

        elif type_ == "number":
            parts.append("@number")
            if "minimum" in schema_part:
                parts.append(f"@min({schema_part['minimum']})")
            if "maximum" in schema_part:
                parts.append(f"@max({schema_part['maximum']})")

        elif type_ == "boolean":
            parts.append("@boolean")

        elif type_ == "array":
            parts.append("@array")
            if "items" in schema_part:
                item_gbnf = convert_type(schema_part["items"])
                parts.append(f"({item_gbnf})*")

        elif type_ == "object":
            parts.append("@object")
            properties = schema_part.get("properties", {})
            if properties:
                prop_gnbf_parts: list[str] = []
                for prop_name, prop_schema in properties.items():
                    prop_gbnf = convert_type(prop_schema)
                    prop_gnbf_parts.append(f"{prop_name}: {prop_gbnf}")
                if prop_gnbf_parts:
                    parts.append("{" + ", ".join(prop_gnbf_parts) + "}")

        return " ".join(parts)

    # Şemayi işle
    gbnf_parts.append(convert_type(schema))
    return " ".join(gbnf_parts) if gbnf_parts else ""


def validate_json_output(raw: str, model_cls: Type[BaseModel]) -> Any:
    """Ham JSON çıktısı verisini Pydantic modeline parse et ve validate et.

    Args:
        raw: Parse edilecek ham JSON dizgesi
        model_cls: Validate edilecek Pydantic model sınıfı

    Returns:
        model_cls türünde bir örnek

    Raises:
        ValueError: JSON geçersizse veya model validasyonsu başarısızsa
    """
    try:
        data = json.loads(raw)
        model = model_cls(**data)
        return model
    except (json.JSONDecodeError, Exception) as e:
        raise ValueError(f"JSON validate hatası: {e}") from None


# Testler
if __name__ == "__main__":
    # Test json_schema_to_gbnf
    schema: Dict[str, Any] = {
        "type": "object",
        "properties": {
            "name": {"type": "string"},
            "age": {"type": "integer", "minimum": 0, "maximum": 150},
            "email": {"type": "string", "format": "email"},
        }
    }
    gbnf = json_schema_to_gbnf(schema)
    print(f"GBNF: {gbnf}")

    # Test validate_json_output
    class Person(BaseModel):
        name: str
        age: int
        email: Optional[str] = None

    valid_json = '{"name": "Ahmet", "age": 30, "email": "ahmet@test.com"}'
    try:
        person = validate_json_output(valid_json, Person)
        print(f"Valid: {person}")
    except ValueError as e:
        print(f"Error: {e}")

    invalid_json = '{"name": "Ahmet", "age": -5}'
    try:
        person = validate_json_output(invalid_json, Person)
        print("Unexpectedly valid")
    except ValueError as e:
        print(f"Expected error: {e}")