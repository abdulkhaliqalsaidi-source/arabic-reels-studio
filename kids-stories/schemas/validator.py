"""Lightweight JSON Schema validator for kids-stories (works with zero external deps)."""
import json
import os
import re


def _type_ok(val, expected):
    if expected == 'object':
        return isinstance(val, dict)
    if expected == 'array':
        return isinstance(val, list)
    if expected == 'string':
        return isinstance(val, str)
    if expected == 'integer':
        return isinstance(val, int) and not isinstance(val, bool)
    if expected == 'number':
        return isinstance(val, (int, float)) and not isinstance(val, bool)
    if expected == 'boolean':
        return isinstance(val, bool)
    return True


def validate_against_schema(data, schema, path='$'):
    errors = []
    if 'type' in schema and not _type_ok(data, schema['type']):
        errors.append(f'{path}: expected {schema["type"]}, got {type(data).__name__}')
        return errors

    if 'enum' in schema and data not in schema['enum']:
        errors.append(f'{path}: value {data!r} not in {schema["enum"]}')

    if isinstance(data, str):
        if 'minLength' in schema and len(data) < schema['minLength']:
            errors.append(f'{path}: length {len(data)} < minLength {schema["minLength"]}')
        if 'pattern' in schema and not re.search(schema['pattern'], data):
            errors.append(f'{path}: {data!r} failed pattern {schema["pattern"]}')

    if isinstance(data, (int, float)) and not isinstance(data, bool):
        if 'minimum' in schema and data < schema['minimum']:
            errors.append(f'{path}: {data} < minimum {schema["minimum"]}')
        if 'maximum' in schema and data > schema['maximum']:
            errors.append(f'{path}: {data} > maximum {schema["maximum"]}')

    if isinstance(data, dict):
        for req in schema.get('required', []):
            if req not in data:
                errors.append(f'{path}: missing required key {req!r}')
        props = schema.get('properties', {})
        add_props = schema.get('additionalProperties')
        for k, v in data.items():
            if k in props:
                errors.extend(validate_against_schema(v, props[k], f'{path}.{k}'))
            elif isinstance(add_props, dict):
                errors.extend(validate_against_schema(v, add_props, f'{path}.{k}'))

    if isinstance(data, list):
        if 'minItems' in schema and len(data) < schema['minItems']:
            errors.append(f'{path}: len {len(data)} < minItems {schema["minItems"]}')
        item_schema = schema.get('items')
        if item_schema:
            for idx, item in enumerate(data):
                errors.extend(validate_against_schema(item, item_schema, f'{path}[{idx}]'))

    return errors


def validate_file(data, schema_path):
    with open(schema_path, encoding='utf8') as fh:
        schema = json.load(fh)
    return validate_against_schema(data, schema)
