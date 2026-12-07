"""Verify English API messages, demo output, and Swagger documentation."""
import re

from core.app.worker import run_once
from test_api import setup, start, post, message

HAN_TEXT = re.compile(r'[\u3400-\u9fff]')


# 功能：构造或执行 assert_no_chinese_text 测试辅助步骤，供相邻断言复用。
def assert_no_chinese_text(value):
    if isinstance(value, dict):
        for key, item in value.items():
            assert not HAN_TEXT.search(key), key
            assert_no_chinese_text(item)
    elif isinstance(value, list):
        for item in value:
            assert_no_chinese_text(item)
    elif isinstance(value, str):
        assert not HAN_TEXT.search(value), value


# 功能：测试：验证 api_errors_use_english 场景的行为和回归结果。
def test_api_errors_use_english(setup):
    client, _, _, _ = setup
    response = client.post('/v1/consultations', json={}, headers={'Authorization': 'Bearer invalid'})
    assert response.status_code == 401
    assert response.json()['error']['message'] == 'The service token is invalid.'
    response = post(client, '/v1/consultations', {'consultation_id': 'invalid'})
    assert response.status_code == 422
    assert response.json()['error']['message'] == 'The fields do not match the API contract.'
    assert_no_chinese_text(response.json())


# 功能：测试：验证 demo_questions_and_summary_use_english 场景的行为和回归结果。
def test_demo_questions_and_summary_use_english(setup):
    client, service, received, _ = setup
    path, first = start(client)
    assert first['question'] == 'Please describe the health concern you would like to discuss today. (API demo)'
    response = post(client, path + '/messages', message('Cough for three days.', first['question_id']))
    assert response.json()['question'] == 'Is there anything else you would like to add? (API demo)'
    response = post(client, path + '/messages', message('/summary', response.json()['question_id']))
    assert response.json()['message'] == 'The consultation summary is being prepared.'
    run_once(service)
    assert received[-1][1]['patient_confirmation_text'] == 'Cough for three days.\n\nPlease check whether this summary is accurate.'
    assert_no_chinese_text(received[-1][1])


# 功能：测试：验证 swagger_descriptions_and_examples_use_english 场景的行为和回归结果。
def test_swagger_descriptions_and_examples_use_english(setup):
    client, _, _, _ = setup
    spec = client.get('/openapi.json').json()
    assert spec['paths']['/v1/consultations']['post']['summary'] == 'Start a consultation'
    assert_no_chinese_text(spec)
