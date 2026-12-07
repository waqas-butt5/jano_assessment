"""Explicit complete synthetic intake for transport tests, never production defaults."""
from copy import deepcopy
import json
from pathlib import Path


# 功能：为非临床流程测试提供完整的当前测量夹具，不修改生产后台或推断真实资料。
def complete_context(value):
    result = deepcopy(value)
    example = json.loads((Path(__file__).resolve().parents[2] / 'core/contracts/examples/context-response.json').read_text())
    result.setdefault('initial_measurements', example['initial_measurements'])
    result['patient'].setdefault('age', 42)
    result['patient'].setdefault('sex', 'F')
    if result['patient'].get('pregnancy_status') in (None, 'unknown'):
        result['patient']['pregnancy_status'] = 'not_pregnant'
    return result
