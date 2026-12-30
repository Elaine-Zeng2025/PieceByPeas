import hashlib

from database import get_db
from routes.auth import hash_password, verify_password
from routes.meals import db_execute

LOGIN = {'email': 'amy@example.com', 'password': 'secret123'}


def stored_password():
    conn = get_db()
    row = db_execute(conn, 'SELECT password FROM users WHERE email = ?', (LOGIN['email'],)).fetchone()
    conn.close()
    return row['password']


def test_same_password_gets_different_hashes():
    a, b = hash_password('secret123'), hash_password('secret123')
    assert a != b
    assert verify_password(a, 'secret123') and verify_password(b, 'secret123')
    assert not verify_password(a, 'wrong')


def test_register_and_login(client):
    client.post('/api/auth/register', json={'username': 'amy', **LOGIN})
    assert stored_password().startswith('scrypt:')
    assert client.post('/api/auth/login', json={**LOGIN, 'password': 'wrong'}).status_code == 401
    assert client.post('/api/auth/login', json=LOGIN).status_code == 200


def test_legacy_sha256_user_is_upgraded_on_login(client):
    old = hashlib.sha256(LOGIN['password'].encode()).hexdigest()
    conn = get_db()
    db_execute(conn, 'INSERT INTO users (username, email, password) VALUES (?, ?, ?)', ('amy', LOGIN['email'], old))
    conn.commit()
    conn.close()

    assert client.post('/api/auth/login', json={**LOGIN, 'password': 'wrong'}).status_code == 401
    assert stored_password() == old
    assert client.post('/api/auth/login', json=LOGIN).status_code == 200
    assert stored_password().startswith('scrypt:')
    assert client.post('/api/auth/login', json=LOGIN).status_code == 200


def test_backend_files_are_not_public(client):
    for path in ('/', '/index.html', '/login.html', '/Bea.png'):
        assert client.get(path).status_code == 200
    for path in ('/backend/.env', '/backend/app.py', '/backend/meals.db', '/.git/config'):
        assert client.get(path).status_code == 404
