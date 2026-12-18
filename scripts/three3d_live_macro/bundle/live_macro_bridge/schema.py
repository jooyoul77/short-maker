"""Tiny JSON-Schema subset validator (stdlib only) for block params.

Supported keywords: type (str or list), properties, required,
additionalProperties (bool), items, minItems, maxItems, minLength, maxLength,
pattern, minimum, maximum, exclusiveMinimum, exclusiveMaximum, enum, default.
Returns (ok, errors, filled_params). errors = [{"path": "...", "message": "..."}]
"""
from __future__ import annotations

import copy
import re

_TYPES = {
    "object": lambda v: isinstance(v, dict),
    "array": lambda v: isinstance(v, list),
    "string": lambda v: isinstance(v, str),
    "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
    "integer": lambda v: isinstance(v, int) and not isinstance(v, bool),
    "boolean": lambda v: isinstance(v, bool),
    "null": lambda v: v is None,
}


def _type_ok(value, t):
    fn = _TYPES.get(t)
    return bool(fn and fn(value))


def fill_defaults(schema, value, _root=None):
    """Return a deep copy of value with schema defaults inserted (objects only)."""
    if not isinstance(schema, dict):
        return copy.deepcopy(value)
    if value is None and "default" in schema:
        return copy.deepcopy(schema["default"])
    if isinstance(value, dict) and (schema.get("type") == "object" or "properties" in schema):
        out = {}
        props = schema.get("properties") or {}
        for k, v in value.items():
            if k in props:
                out[k] = fill_defaults(props[k], v, _root)
            else:
                out[k] = copy.deepcopy(v)
        for k, ps in props.items():
            if k not in out and isinstance(ps, dict) and "default" in ps:
                out[k] = copy.deepcopy(ps["default"])
        return out
    if isinstance(value, list) and "items" in schema and isinstance(schema["items"], dict):
        return [fill_defaults(schema["items"], v, _root) for v in value]
    return copy.deepcopy(value)


def _validate(schema, value, path, errors):
    if not isinstance(schema, dict):
        return
    # type
    t = schema.get("type")
    if t is not None:
        types = t if isinstance(t, list) else [t]
        if not any(_type_ok(value, tt) for tt in types):
            errors.append({"path": path or "$", "message": "expected type %s, got %s" % (types, type(value).__name__)})
            return
    if "enum" in schema and value not in schema["enum"]:
        errors.append({"path": path or "$", "message": "value %r not in enum %r" % (value, schema["enum"])})
    if isinstance(value, str):
        if "minLength" in schema and len(value) < schema["minLength"]:
            errors.append({"path": path or "$", "message": "shorter than minLength %s" % schema["minLength"]})
        if "maxLength" in schema and len(value) > schema["maxLength"]:
            errors.append({"path": path or "$", "message": "longer than maxLength %s" % schema["maxLength"]})
        if "pattern" in schema:
            try:
                if re.search(schema["pattern"], value) is None:
                    errors.append({"path": path or "$", "message": "does not match pattern %r" % schema["pattern"]})
            except re.error:
                pass
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if "minimum" in schema and value < schema["minimum"]:
            errors.append({"path": path or "$", "message": "below minimum %s" % schema["minimum"]})
        if "maximum" in schema and value > schema["maximum"]:
            errors.append({"path": path or "$", "message": "above maximum %s" % schema["maximum"]})
        if "exclusiveMinimum" in schema and value <= schema["exclusiveMinimum"]:
            errors.append({"path": path or "$", "message": "must be > %s" % schema["exclusiveMinimum"]})
        if "exclusiveMaximum" in schema and value >= schema["exclusiveMaximum"]:
            errors.append({"path": path or "$", "message": "must be < %s" % schema["exclusiveMaximum"]})
    if isinstance(value, list):
        if "minItems" in schema and len(value) < schema["minItems"]:
            errors.append({"path": path or "$", "message": "fewer than minItems %s" % schema["minItems"]})
        if "maxItems" in schema and len(value) > schema["maxItems"]:
            errors.append({"path": path or "$", "message": "more than maxItems %s" % schema["maxItems"]})
        items = schema.get("items")
        if isinstance(items, dict):
            for i, v in enumerate(value):
                _validate(items, v, "%s[%d]" % (path, i), errors)
    if isinstance(value, dict):
        props = schema.get("properties") or {}
        for req in schema.get("required") or []:
            if req not in value:
                errors.append({"path": (path + "." + req) if path else req, "message": "missing required property"})
        for k, v in value.items():
            p = (path + "." + k) if path else k
            if k in props:
                _validate(props[k], v, p, errors)
            else:
                ap = schema.get("additionalProperties", True)
                if ap is False:
                    errors.append({"path": p, "message": "additional property not allowed"})
                elif isinstance(ap, dict):
                    _validate(ap, v, p, errors)


def validate(schema, params):
    errors = []
    _validate(schema, params, "", errors)
    return errors
