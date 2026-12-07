"""Validate against the shared OpenAPI JSON Schema to avoid duplicate field definitions."""
import json
import re
from datetime import datetime
from pathlib import Path
from jsonschema import Draft202012Validator, FormatChecker

SPEC = json.loads((Path(__file__).resolve().parents[1] / 'contracts/openapi.json').read_text())
FORMAT_CHECKER = FormatChecker()


# 功能：检查时间字符串是否符合带时区的日期时间格式。
@FORMAT_CHECKER.checks('date-time')
def is_zoned_datetime(value):
    if not isinstance(value, str):
        return True
    if not re.fullmatch(r'\d{4}-\d{2}-\d{2}[Tt]\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:[Zz]|[+-]\d{2}:\d{2})', value):
        return False
    try:
        parsed = datetime.fromisoformat(value.upper().replace('Z', '+00:00'))
        return parsed.utcoffset() is not None
    except ValueError:
        return False


# Unrequested measurements have no task ID; preserve null in alert sources instead of inventing an ID.
measurement_source = SPEC['components']['schemas']['AlertSource']['oneOf'][1]
measurement_source['properties']['mearsument_request_id']['type'] = ['string', 'null']

UUID_SCHEMA = {'type': 'string', 'pattern': '^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$'}


class APIError(Exception):
    # 功能：保存统一业务异常的状态码、错误类型和英文说明。
    def __init__(self, status, code, message, details=None):
        self.status = status
        self.code = code
        self.message = message
        self.details = details or {}


# 功能：按共享接口定义检查必填项、类型、枚举和格式，区分输入错误与依赖错误。
def validate(name, value, dependency=False):
    schema = {'$ref': '#/components/schemas/' + name, 'components': SPEC['components']}
    errors = list(Draft202012Validator(schema, format_checker=FORMAT_CHECKER).iter_errors(value))
    if errors:
        # Do not expose patient text or upstream response contents in validation errors.
        fields = ['.'.join(str(part) for part in error.absolute_path) for error in errors]
        raise APIError(503 if dependency else 422, 'INVALID_DEPENDENCY' if dependency else 'INVALID_REQUEST',
                       'The fields do not match the API contract.', {'fields': fields})


# 功能：校验业务编号必须是小写第四版通用唯一标识。
def validate_uuid(value):
    if not Draft202012Validator(UUID_SCHEMA).is_valid(value):
        raise APIError(422, 'INVALID_REQUEST', 'IDs must be lowercase UUID v4 values.')


# 功能：列出启动资料缺失或无效的具体字段，不在错误响应中泄露患者原值。
def prerequisite_issues(context):
    issues = []
    patient = context.get('patient') or {}
    allowed = {'sex': ('F', 'M', 'other', 'not_provided', 'not provided'),
               'pregnancy_status': ('pregnant', 'not_pregnant', 'not_applicable', 'prefer_not_to_say')}
    for field in ('age', 'sex', 'pregnancy_status'):
        value = patient.get(field)
        reason = 'missing' if field not in patient else 'unknown' if value in (None, 'unknown') else None
        valid = (type(value) is int and value >= 0) if field == 'age' else value in allowed[field]
        if reason or not valid:
            issues.append(dict(field='patient.' + field, reason=reason or 'invalid'))
    return issues


# 功能：生成统一的前置资料错误，提供字段列表和原因但不返回实际病人数据。
def missing_prerequisites(issues):
    return APIError(503, 'CONTEXT_PREREQUISITES_MISSING',
        'The backend must complete the required consultation context before interviewing.',
        dict(fields=[item['field'] for item in issues], issues=issues))
