# -*- coding: utf-8 -*-
"""JSON Schema draft-07 子集校验器（零依赖，自包含必需）。

支持：type / required / properties / additionalProperties / items / $ref(本地 definitions)
      / enum / const / pattern / minLength / maxLength / minimum / maximum
      / minItems / uniqueItems

刻意不实现 default 注入与 format：契约默认值由 render.py 显式给出，
保证「同一组输入重跑字节一致」不依赖校验器的隐式行为。
"""
import json
import re


def _type_ok(value, expected):
    if expected == 'object':
        return isinstance(value, dict)
    if expected == 'array':
        return isinstance(value, list)
    if expected == 'string':
        return isinstance(value, str)
    if expected == 'integer':
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == 'number':
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if expected == 'boolean':
        return isinstance(value, bool)
    if expected == 'null':
        return value is None
    raise ValueError(f'unsupported schema type: {expected}')


def _resolve(ref, root):
    if not ref.startswith('#/'):
        raise ValueError(f'only local $ref supported: {ref}')
    node = root
    for part in ref[2:].split('/'):
        node = node[part.replace('~1', '/').replace('~0', '~')]
    return node


def validate(instance, schema, root=None, path='$'):
    """返回错误字符串列表；空列表表示通过。"""
    root = root or schema
    errors = []
    if '$ref' in schema:
        return validate(instance, _resolve(schema['$ref'], root), root, path)

    if 'type' in schema and not _type_ok(instance, schema['type']):
        errors.append(f'{path}: expected {schema["type"]}, got {type(instance).__name__}')
        return errors

    if 'const' in schema and instance != schema['const']:
        errors.append(f'{path}: must be {schema["const"]!r}, got {instance!r}')
    if 'enum' in schema and instance not in schema['enum']:
        errors.append(f'{path}: must be one of {schema["enum"]}, got {instance!r}')

    if isinstance(instance, str):
        if 'minLength' in schema and len(instance) < schema['minLength']:
            errors.append(f'{path}: shorter than minLength {schema["minLength"]}')
        if 'maxLength' in schema and len(instance) > schema['maxLength']:
            errors.append(f'{path}: longer than maxLength {schema["maxLength"]}')
        if 'pattern' in schema and not re.search(schema['pattern'], instance):
            errors.append(f'{path}: does not match pattern {schema["pattern"]}')

    if isinstance(instance, (int, float)) and not isinstance(instance, bool):
        if 'minimum' in schema and instance < schema['minimum']:
            errors.append(f'{path}: below minimum {schema["minimum"]}')
        if 'maximum' in schema and instance > schema['maximum']:
            errors.append(f'{path}: above maximum {schema["maximum"]}')

    if isinstance(instance, dict):
        for key in schema.get('required', []):
            if key not in instance:
                errors.append(f'{path}.{key}: required')
        props = schema.get('properties', {})
        if schema.get('additionalProperties') is False:
            for key in instance:
                if key not in props:
                    errors.append(f'{path}.{key}: additional property not allowed')
        for key, sub in props.items():
            if key in instance:
                errors.extend(validate(instance[key], sub, root, f'{path}.{key}'))

    if isinstance(instance, list):
        if 'minItems' in schema and len(instance) < schema['minItems']:
            errors.append(f'{path}: fewer than minItems {schema["minItems"]}')
        if schema.get('uniqueItems'):
            seen = [json.dumps(v, sort_keys=True, ensure_ascii=False) for v in instance]
            if len(seen) != len(set(seen)):
                errors.append(f'{path}: items are not unique')
        if 'items' in schema:
            for i, item in enumerate(instance):
                errors.extend(validate(item, schema['items'], root, f'{path}[{i}]'))

    return errors


def load_schema(path):
    with open(path, 'r', encoding='utf-8') as f:
        return json.load(f)
