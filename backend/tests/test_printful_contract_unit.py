"""Der Printful-Vertrag selbst (#1728, Stufe 1 der Shop-Teststrategie).

Die Shop-Tests laufen gegen ``printful_fake.FakePrintful``, und der Fake prüft jeden Aufruf gegen
``contracts/printful/openapi-v2-excerpt.json``. Das hilft nur, solange Vertrag, Fake und Client zusammenpassen. Diese
Tests halten das fest:

- jede Operation im Vertrag hat im Fake eine Antwort, und der Fake beantwortet nichts, was nicht im Vertrag steht;
- jeder Aufruf in ``services/printful_client.py`` nennt Weg, Methode und ``operationId`` passend zum Vertrag;
- Vertrag und ``manifest.json`` nennen dieselbe Quelle, Version und Adresse, alle ``$ref`` lösen sich auf;
- die Prüfung im Fake (``validate``) schlägt bei den Fehlern an, für die sie da ist - sonst wäre sie nur Dekoration.

Rein statisch, ohne Netz und ohne Datenbank.
"""
import json
import pathlib
import re
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from printful_fake import (  # noqa: E402
    MANIFEST, SPEC, ContractViolation, FakePrintful, operation_for, validate)

CLIENT = pathlib.Path(__file__).resolve().parents[1] / "services" / "printful_client.py"
METHODS = ("get", "post", "put", "patch", "delete")


def contract_operations() -> dict[str, tuple[str, str]]:
    found = {}
    for template, item in SPEC["paths"].items():
        for method, operation in item.items():
            if method in METHODS:
                assert operation["operationId"] not in found, f"{operation['operationId']} doppelt im Vertrag"
                found[operation["operationId"]] = (method.upper(), template)
    return found


def fake_handlers() -> set[str]:
    return {name.removeprefix("_op_") for name in dir(FakePrintful) if name.startswith("_op_")}


# Ein Aufruf im Client: _request("POST", "/v2/…", operation="…") bzw. _get/_pages("/v2/…", operation="…").
CALL = re.compile(
    r"""self\.(?P<call>_request|_get|_pages)\(\s*(?:"(?P<method>[A-Z]+)",\s*)?f?"(?P<path>/v2/[^"]*)",\s*"""
    r"""operation=(?:"(?P<literal>\w+)"|(?P<variable>\w+))""")
ASSIGN = re.compile(r"""^\s*(\w+) = "(\w+)"\s*$""", re.MULTILINE)


def client_calls() -> list[tuple[str, str, str]]:
    source = CLIENT.read_text(encoding="utf-8")
    calls = []
    for match in CALL.finditer(source):
        method = match["method"] or "GET"
        operation = match["literal"]
        if operation is None:
            # operation=operation: die letzte Zuweisung davor (etwa operation = "getMockupTemplatesByProductId").
            before = [m for m in ASSIGN.finditer(source[: match.start()]) if m[1] == match["variable"]]
            assert before, f"{match['variable']} ohne Wert vor {match['path']}"
            operation = before[-1][2]
        # Platzhalter im f-String durch einen Beispielwert ersetzen, damit der Weg auf die Vorlage im Vertrag passt.
        path = re.sub(r"\{[^}]+\}", "1", match["path"])
        calls.append((method, path, operation))
    return calls


def test_every_contract_operation_has_an_answer_in_the_fake_and_no_more():
    operations = set(contract_operations())
    handlers = fake_handlers()
    assert operations - handlers == set(), "Operationen im Vertrag, auf die der Fake nicht antwortet"
    assert handlers - operations == set(), "Antworten im Fake ohne Operation im Vertrag"


def test_the_client_calls_only_contract_paths_under_the_right_operation():
    calls = client_calls()
    # Sonst prüft der Test nichts: der Client hat mehr als ein Dutzend feste Wege.
    assert len(calls) >= 15, calls
    for method, path, operation in calls:
        _, described, _ = operation_for(method, path)
        assert described["operationId"] == operation, f"{method} {path} heißt im Vertrag {described['operationId']}"


def test_every_contract_operation_is_used_by_the_client():
    # Der Vertrag ist ein Ausschnitt: nur, was der Client benutzt. Ein Weg ohne Aufruf ist veraltet oder vergessen.
    used = {operation for _, _, operation in client_calls()}
    # GET /v2/orders/{id} und DELETE baut der Client über _order_path (Nummer oder @external_id) - ohne festen Text.
    built_elsewhere = {"getOrder", "deleteOrder"}
    source = CLIENT.read_text(encoding="utf-8")
    for operation in built_elsewhere:
        assert f'operation="{operation}"' in source, operation
    assert set(contract_operations()) - used - built_elsewhere == set()


def test_manifest_and_contract_describe_the_same_api():
    assert MANIFEST["provider"] == "printful"
    assert MANIFEST["spec_version"] == SPEC["info"]["version"]
    assert [server["url"] for server in SPEC["servers"]] == [MANIFEST["base_url"]]
    assert MANIFEST["source"].startswith("https://developers.printful.com/")
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", MANIFEST["retrieved"])
    webhook = SPEC["x-webhooks"]
    assert webhook["signature"]["header"] == "x-pf-webhook-signature"
    assert set(webhook["event"]["required"]) == {"type", "occurred_at", "retries", "store_id", "data"}


def test_every_reference_in_the_contract_resolves():
    schemas = SPEC["components"]["schemas"]
    refs = re.findall(r'"\$ref":\s*"#/components/schemas/([^"]+)"', json.dumps(SPEC))
    assert refs, "der Vertrag benutzt $ref"
    assert sorted({ref for ref in refs if ref not in schemas}) == []


def test_every_operation_describes_its_success_answer():
    for operation_id, (method, template) in contract_operations().items():
        responses = SPEC["paths"][template][method.lower()]["responses"]
        assert "200" in responses or "204" in responses, operation_id
        if "200" in responses:
            assert "schema" in responses["200"]["content"]["application/json"], operation_id


# ------------------------------------------------------------- Die Prüfung im Fake prüft wirklich

SCHEMA = {"type": "object", "additionalProperties": False, "required": ["id", "status"],
          "properties": {"id": {"type": "integer"}, "status": {"type": "string", "enum": ["draft", "pending"]},
                         "note": {"type": "string", "nullable": True},
                         "items": {"type": "array", "items": {"type": "integer", "minimum": 1}}}}


def test_validate_accepts_a_matching_value():
    validate({"id": 1, "status": "draft", "note": None, "items": [1, 2]}, SCHEMA)


@pytest.mark.parametrize("value, hint", [
    ({"status": "draft"}, "Pflichtfeld id"),
    ({"id": 1, "status": "draft", "confirm": True}, "Feld confirm"),
    ({"id": "1", "status": "draft"}, "Ganzzahl"),
    ({"id": True, "status": "draft"}, "Ganzzahl"),
    ({"id": 1, "status": "fulfilled"}, "steht nicht in"),
    ({"id": 1, "status": None}, "null"),
    ({"id": 1, "status": "draft", "items": [0]}, "unter"),
])
def test_validate_rejects_what_the_contract_forbids(value, hint):
    with pytest.raises(ContractViolation, match=hint):
        validate(value, SCHEMA)


def test_creating_an_order_with_confirm_breaks_the_contract():
    # Die Falle aus v1: beim Anlegen gleich bestätigen. Der Vertrag lässt kein Feld dafür zu.
    create = SPEC["paths"]["/v2/orders"]["post"]["requestBody"]["content"]["application/json"]["schema"]
    create = SPEC["components"]["schemas"][create["$ref"].rsplit("/", 1)[-1]] if "$ref" in create else create
    assert create.get("additionalProperties") is False
    assert "confirm" not in create.get("properties", {})
