"""Der Printful-Vertrag selbst (#1728, Stufe 1 der Shop-Teststrategie).

Die Shop-Tests laufen gegen ``printful_fake.FakePrintful``, und der Fake prüft jeden Aufruf gegen
``contracts/printful/openapi-v2-excerpt.json``. Das hilft nur, solange Vertrag, Fake und Client zusammenpassen. Diese
Tests halten das fest:

- jede Operation im Vertrag hat im Fake eine Antwort, und der Fake beantwortet nichts, was nicht im Vertrag steht;
- jeder Aufruf in ``services/printful_client.py`` nennt Weg, Methode und ``operationId`` passend zum Vertrag (gelesen
  über den Syntaxbaum), und nur ``_request`` spricht httpx direkt an;
- Vertrag und ``manifest.json`` nennen dieselbe Quelle, Version und Adresse, alle ``$ref`` lösen sich auf;
- die Prüfung im Fake (``validate``) schlägt bei den Fehlern an, für die sie da ist - sonst wäre sie nur Dekoration.

Rein statisch, ohne Netz und ohne Datenbank.
"""
import ast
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


# Die Aufrufe im Client werden über den Syntaxbaum gelesen, nicht per Textsuche: so zählt jeder Aufruf von
# self._request/_get/_pages, egal wie er geschrieben ist (Reihenfolge der Argumente, Anführungszeichen, Zeilen).
HELPERS = {"_request", "_get", "_pages"}
# Die Hilfsfunktionen selbst reichen Weg und Operation nur durch.
PASSTHROUGH = {"_get", "_pages"}
# Nur hier darf der Client httpx direkt ansprechen - alles andere geht über _request und damit über den Vertrag.
HTTPX_ENTRY = {"_request"}
HTTPX_DIRECT = {"AsyncClient", "Client", "request", "get", "post", "put", "patch", "delete", "stream"}


def _functions(tree: ast.AST):
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            yield node


def _is_helper_call(node: ast.AST) -> bool:
    return (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in HELPERS
            and isinstance(node.func.value, ast.Name) and node.func.value.id == "self")


def _arg(call: ast.Call, position: int, name: str):
    for keyword in call.keywords:
        if keyword.arg == name:
            return keyword.value
    return call.args[position] if len(call.args) > position else None


def _assigned(function: ast.AST, name: str) -> list[ast.AST | None]:
    """Alle Werte, die ``name`` in der Funktion bekommt. ``None`` steht für eine Zuweisung, deren Wert der Test nicht
    lesen kann (``+=``, Schleifen, ``with … as``, ``except … as``, Tupel, Parameter der Funktion) - dann gilt die ganze
    Variable als unlesbar."""
    values = []
    arguments = function.args
    parameters = [*arguments.posonlyargs, *arguments.args, *arguments.kwonlyargs, arguments.vararg, arguments.kwarg]
    if any(parameter is not None and parameter.arg == name for parameter in parameters):
        values.append(None)  # den Wert bestimmt der Aufrufer
    for node in ast.walk(function):
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id == name:
                    values.append(node.value)
                elif any(isinstance(inner, ast.Name) and inner.id == name for inner in ast.walk(target)):
                    values.append(None)
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.target.id == name:
            values.append(node.value)
        elif isinstance(node, ast.ExceptHandler) and node.name == name:
            values.append(None)
        elif isinstance(node, (ast.AugAssign, ast.For, ast.AsyncFor, ast.withitem, ast.NamedExpr)):
            target = node.optional_vars if isinstance(node, ast.withitem) else node.target
            if target is not None and any(isinstance(inner, ast.Name) and inner.id == name
                                          for inner in ast.walk(target)):
                values.append(None)
    return values


def _paths(node: ast.AST, function: ast.AST) -> list[str]:
    """Beispielwege für ein Weg-Argument: Text, f-String (Platzhalter = 1) oder eine Variable, die einen davon bzw.
    ``self._order_path(...)`` (Nummer oder @external_id) bekommt."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return [node.value]
    if isinstance(node, ast.JoinedStr):
        return ["".join(part.value if isinstance(part, ast.Constant) else "1" for part in node.values)]
    if isinstance(node, ast.Name):
        found = []
        values = _assigned(function, node.id)
        for value in values:
            if (isinstance(value, ast.Call) and isinstance(value.func, ast.Attribute)
                    and value.func.attr == "_order_path"):
                paths = ["/v2/orders/1", "/v2/orders/@lsw-test-1"]
            else:
                paths = _paths(value, function) if value is not None else []
            if not paths:
                return []  # eine unlesbare Zuweisung macht die ganze Variable unlesbar
            found += paths
        return found
    return []


def _operation(node: ast.AST, function: ast.AST) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.Name):
        values = _assigned(function, node.id)
        if not values or not all(isinstance(value, ast.Constant) and isinstance(value.value, str) for value in values):
            return None
        names = {value.value for value in values}
        return names.pop() if len(names) == 1 else None
    return None


def client_calls() -> list[tuple[str, str, str]]:
    tree = ast.parse(CLIENT.read_text(encoding="utf-8"))
    calls, unreadable = [], []
    for function in _functions(tree):
        for node in ast.walk(function):
            if not _is_helper_call(node) or function.name in PASSTHROUGH:
                continue
            helper = node.func.attr
            method_node = _arg(node, 0, "method") if helper == "_request" else None
            if helper == "_request":
                method = method_node.value if isinstance(method_node, ast.Constant) else None
            else:
                method = "GET"
            paths = _paths(_arg(node, 1 if helper == "_request" else 0, "path"), function)
            operation = _operation(_arg(node, 99, "operation"), function)
            if not method or not paths or not operation:
                unreadable.append(f"Zeile {node.lineno} in {function.name}: {ast.unparse(node)[:90]}")
                continue
            calls += [(method, path, operation) for path in paths]
    assert unreadable == [], "Aufrufe, deren Weg oder Operation der Test nicht lesen kann"
    return calls


def test_the_client_reaches_httpx_only_through_one_function():
    tree = ast.parse(CLIENT.read_text(encoding="utf-8"))
    direct = set()
    for function in _functions(tree):
        for node in ast.walk(function):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in HTTPX_DIRECT
                    and isinstance(node.func.value, ast.Name) and node.func.value.id == "httpx"):
                direct.add(function.name)
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "request"
                    and isinstance(node.func.value, ast.Name) and node.func.value.id == "client"):
                direct.add(function.name)
    assert direct == HTTPX_ENTRY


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
    assert set(contract_operations()) - used == set()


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


# ------------------------------------------------------------- Unlesbare Variablen (QA TAB-85)

def _function(source: str) -> ast.AST:
    return next(_functions(ast.parse(source)))


@pytest.mark.parametrize("source", [
    # Parameter: der Aufrufer bestimmt den Weg, die Zuweisung im Zweig ist nur einer von mehreren Werten.
    'def f(self, path):\n    if self.x:\n        path = "/v2/orders"\n    return path\n',
    'def f(self, *, path="/v2/orders"):\n    return path\n',
    'def f(self, *path):\n    path = "/v2/orders"\n',
    'def f(self, **path):\n    path = "/v2/orders"\n',
    'def f(self, path, /):\n    path = "/v2/orders"\n',
    # ``except … as`` bindet den Namen an die Ausnahme.
    'def f(self):\n    path = "/v2/orders"\n    try:\n        pass\n    except ValueError as path:\n        pass\n',
])
def test_a_parameter_or_except_binding_makes_the_variable_unreadable(source):
    function = _function(source)
    assert None in _assigned(function, "path")
    assert _paths(ast.Name(id="path"), function) == []


def test_a_parameter_named_like_the_operation_is_unreadable_too():
    function = _function('def f(self, operation):\n    operation = "getOrder"\n')
    assert _operation(ast.Name(id="operation"), function) is None


def test_a_plain_local_assignment_stays_readable():
    function = _function('def f(self, other):\n    path = "/v2/orders"\n    return path\n')
    assert _paths(ast.Name(id="path"), function) == ["/v2/orders"]
