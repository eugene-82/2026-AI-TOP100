"""Generate typed Pydantic models/methods from the supplied official OpenAPI 3.1."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = json.loads((ROOT / "cs_agent/data/actions.json").read_text(encoding="utf8"))
classes = {}


def annotation(s, name):
    if "$ref" in s:
        return s["$ref"].split("/")[-1]
    if "enum" in s:
        return "Literal[" + ", ".join(repr(x) for x in s["enum"]) + "]"
    typ = s.get("type")
    if isinstance(typ, list):
        return " | ".join(annotation({**s, "type": t}, name) for t in typ)
    if typ == "null":
        return "None"
    if typ == "object":
        if name not in classes:
            fields = []
            for key, val in s.get("properties", {}).items():
                ann = annotation(
                    val, name + "".join(x.capitalize() for x in key.split("_"))
                )
                default = "" if key in s.get("required", []) else " = None"
                if default and "None" not in ann:
                    ann += " | None"
                fields.append("    " + key + ": " + ann + default)
            classes[name] = (
                "class "
                + name
                + "(Model):\n"
                + ("\n".join(fields) if fields else "    pass")
                + "\n"
            )
        return name
    if typ == "array":
        return "list[" + annotation(s["items"], name + "Item") + "]"
    if typ == "string":
        return {"date": "date", "date-time": "datetime"}.get(s.get("format"), "str")
    return {"integer": "int", "number": "float", "boolean": "bool"}[typ]


for name, schema in spec["components"]["schemas"].items():
    annotation(schema, name)
ops = {}
methods = []
for path, item in spec["paths"].items():
    for method, op in item.items():
        if not isinstance(op, dict) or "operationId" not in op:
            continue
        oid = op["operationId"]
        cname = oid.replace("-", "").replace("resetMyActionData", "ResetData")
        props = {
            p["name"]: p["schema"]
            for p in op.get("parameters", [])
            if p["in"] in ("path", "query")
        }
        req = [
            p["name"]
            for p in op.get("parameters", [])
            if p.get("required") and p["in"] in ("path", "query")
        ]
        if "requestBody" in op:
            props["body"] = op["requestBody"]["content"]["application/json"]["schema"]
            req += ["body"] if op["requestBody"].get("required") else []
        annotation(
            {"type": "object", "properties": props, "required": req}, cname + "Input"
        )
        response = op["responses"].get("200", op["responses"].get("204"))
        schema = response.get("content", {}).get("application/json", {}).get("schema")
        out = annotation(schema, cname + "Response") if schema else "None"
        ops[oid] = {
            "method": method.upper(),
            "path": path,
            "input": cname + "Input",
            "output": out,
            "parameters": [
                (p["name"], p["in"])
                for p in op.get("parameters", [])
                if p["in"] in ("path", "query")
            ],
            "summary": op.get("summary", ""),
        }
        mname = oid.lower().replace("-", "_")
        methods.append(
            f"    async def {mname}(self, request: models.{cname}Input, *, permit=None) -> "
            + (
                "None"
                if out == "None"
                else "models." + out
                if not out.startswith("list[")
                else "list[models." + out[5:]
            )
            + f":\n        return await self.call({oid!r}, request, permit=permit)\n"
        )
header = 'from __future__ import annotations\nfrom datetime import date, datetime\nfrom typing import Literal\nfrom pydantic import BaseModel, ConfigDict, TypeAdapter\n\nclass Model(BaseModel):\n    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)\n\n'
text = (
    header
    + "\n".join(classes.values())
    + "\nfor _model in list(globals().values()):\n    if isinstance(_model,type) and issubclass(_model,Model): _model.model_rebuild()\n"
)
text += (
    "\nINPUTS = {"
    + ", ".join(repr(k) + ": " + v["input"] for k, v in ops.items())
    + "}\n"
)
text += (
    "OUTPUTS = {"
    + ", ".join(repr(k) + ": TypeAdapter(" + v["output"] + ")" for k, v in ops.items())
    + "}\n"
)
(ROOT / "cs_agent/models.py").write_text(text, encoding="utf8")
(ROOT / "cs_agent/operations.json").write_text(
    json.dumps(ops, ensure_ascii=False, indent=2), encoding="utf8"
)
(ROOT / "cs_agent/typed_methods.py").write_text(
    "from . import models\n\nclass TypedMethods:\n" + "\n".join(methods),
    encoding="utf8",
)
print(
    f"{len(ops)} operations; {len(spec['components']['schemas'])} official schemas; {len(classes)} generated classes"
)
