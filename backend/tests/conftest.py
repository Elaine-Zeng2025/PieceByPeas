import os
import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))

# 必须早于 import app：测试不碰真实数据库，也不调用真实 LLM
os.environ.setdefault('TEST_DATABASE_URL', '')
os.environ['DATABASE_URL'] = os.environ['TEST_DATABASE_URL']
os.environ['LLM_API_KEY'] = ''


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)  # 每个测试用一个全新的 meals.db
    from app import app
    from database import get_db, init_db
    init_db()
    if os.environ['TEST_DATABASE_URL']:
        conn = get_db()
        conn.cursor().execute('TRUNCATE users, meals RESTART IDENTITY CASCADE')
        conn.commit()
        conn.close()
    return app.test_client()


@pytest.fixture
def user(client):
    client.post('/api/auth/register', json={'username': 'amy', 'email': 'amy@example.com', 'password': 'secret123'})
    client.post('/api/auth/login', json={'email': 'amy@example.com', 'password': 'secret123'})
    return client
