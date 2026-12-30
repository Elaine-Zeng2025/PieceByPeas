import json
import re
from pathlib import Path

import pytest

import suggestions
from database import get_db
from routes.meals import db_execute
from suggestions import TIPS, parse_reply, template_suggestion

URL = '/api/meals/ai-suggestion'
MEAL = {'title': 'Tofu rice bowl', 'type': 'lunch', 'time': '12:30',
        'includes': ['grains', 'protein'], 'tags': ['balanced']}
GOOD_REPLY = json.dumps({
    'summary': 'Nice start.',
    'suggestions': [{'food_group': 'fruits', 'text': 'Add an orange.'}],
})


def add_meal(client):
    client.post('/api/meals/', json=MEAL)
    return client.get('/api/meals/').get_json()[0]


def test_tags_are_saved(user):
    assert add_meal(user)['tags'] == ['balanced']


def test_template_lists_unchecked_groups():
    groups = [s['food_group'] for s in template_suggestion([MEAL])['suggestions']]
    assert groups == ['vegetables', 'fruits', 'dairy', 'snacks']


def test_python_tips_match_frontend():
    js = (Path(__file__).resolve().parents[2] / 'i18n.js').read_text(encoding='utf-8')
    found = re.findall(r"tip_(\w+): '(.*)',", js)
    assert found == [*TIPS['en'].items(), *TIPS['zh'].items()]


def test_login_required(client):
    assert client.post(URL, json={'date': '2026-01-01'}).status_code == 401


def test_bad_date_and_empty_day(user):
    assert user.post(URL, json={'date': 'today'}).status_code == 400
    assert user.post(URL, json={'date': '2020-01-01'}).status_code == 400


def test_evening_meal_belongs_to_local_day(user):
    meal_id = add_meal(user)['id']
    conn = get_db()  # UTC 1 月 6 日 01:30 = 多伦多 1 月 5 日 20:30
    db_execute(conn, 'UPDATE meals SET created_at = ? WHERE id = ?', ('2026-01-06 01:30:00', meal_id))
    conn.commit()
    conn.close()
    assert user.post(URL, json={'date': '2026-01-05', 'tz_offset': 300}).status_code == 200
    assert user.post(URL, json={'date': '2026-01-06', 'tz_offset': 300}).status_code == 400


def test_ai_reply_is_returned_without_identity(user, monkeypatch):
    sent = []
    monkeypatch.setenv('LLM_API_KEY', 'test')
    monkeypatch.setattr(suggestions, 'call_llm', lambda messages: sent.append(messages) or GOOD_REPLY)
    day = add_meal(user)['created_at'][:10]

    body = user.post(URL, json={'date': day, 'lang': 'en'}).get_json()
    assert body['source'] == 'ai'
    assert body['suggestions'][0]['food_group'] == 'fruits'
    assert 'Tofu rice bowl' in str(sent)
    assert 'amy' not in str(sent)


def test_falls_back_to_template(user, monkeypatch):
    day = add_meal(user)['created_at'][:10]
    assert user.post(URL, json={'date': day}).get_json()['source'] == 'template'  # 没有 key

    monkeypatch.setenv('LLM_API_KEY', 'test')
    monkeypatch.setattr(suggestions, 'call_llm', lambda messages: 'Sure! Eat more fruit.')
    assert user.post(URL, json={'date': day}).get_json()['source'] == 'template'  # 不是 JSON


@pytest.mark.parametrize('reply', [
    None, '', '[]', '{"summary": "hi"}',
    '{"summary": "hi", "suggestions": [{"food_group": "pizza", "text": "x"}]}',
    '{"summary": "hi", "suggestions": [{"food_group": "fruits", "text": 5}]}',
])
def test_bad_replies_are_rejected(reply):
    with pytest.raises(ValueError):
        parse_reply(reply)
