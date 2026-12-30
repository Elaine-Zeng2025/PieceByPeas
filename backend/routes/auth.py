from flask import Blueprint, request, jsonify, session
from database import get_db, DATABASE_URL
from werkzeug.security import generate_password_hash, check_password_hash
import hashlib
import hmac
import re


auth_bp = Blueprint('auth', __name__)

def hash_password(password):
    """加盐慢哈希（werkzeug 默认 scrypt）。同一个密码每次生成的结果都不同。"""
    return generate_password_hash(password)

def is_legacy_hash(stored):
    """旧版 SHA-256 是 64 位十六进制；werkzeug 的格式是 'scrypt:...$盐$哈希'"""
    return re.fullmatch(r'[0-9a-f]{64}', stored) is not None

def verify_password(stored, password):
    if is_legacy_hash(stored):
        old = hashlib.sha256(password.encode()).hexdigest()
        return hmac.compare_digest(stored, old)
    return check_password_hash(stored, password)

def is_valid_email(email):
    return re.match(r'^[^@]+@[^@]+\.[^@]+$', email)

# ── 注册 ──────────────────────────────────────────
@auth_bp.route('/register', methods=['POST'])
def register():
    data = request.get_json()
    username = data.get('username', '').strip()
    email    = data.get('email', '').strip()
    password = data.get('password', '')

    if not username or not email or not password:
        return jsonify({'error': 'All fields are required'}), 400
    if not is_valid_email(email):
        return jsonify({'error': 'Invalid email format'}), 400
    if len(password) < 6:
        return jsonify({'error': 'Password must be at least 6 characters long'}), 400

    conn = get_db()
    try:
        if DATABASE_URL:
            cursor = conn.cursor()
            cursor.execute(
                'INSERT INTO users (username, email, password) VALUES (%s, %s, %s)',
                (username, email, hash_password(password))
            )
            cursor.close()
        else:
            conn.execute(
                'INSERT INTO users (username, email, password) VALUES (?, ?, ?)',
                (username, email, hash_password(password))
            )
        conn.commit()
        return jsonify({'message': 'Registration successful'}), 201
    except Exception as e:
        print(f"Register error: {e}")
        return jsonify({'error': 'Username or email already in use'}), 409
    finally:
        conn.close()

# ── 登录 ──────────────────────────────────────────
@auth_bp.route('/login', methods=['POST'])
def login():
    data = request.get_json()
    email    = data.get('email', '').strip()
    password = data.get('password', '')

    # 加盐后同一密码的哈希每次都不同，不能再写 WHERE password = ?
    # 所以先按邮箱取出用户，再在 Python 里校验
    conn = get_db()
    try:
        if DATABASE_URL:
            cursor = conn.cursor()
            cursor.execute('SELECT * FROM users WHERE email = %s', (email,))
            user = cursor.fetchone()
            cursor.close()
        else:
            user = conn.execute('SELECT * FROM users WHERE email = ?', (email,)).fetchone()

        if not user or not verify_password(user['password'], password):
            return jsonify({'error': 'Incorrect email address or password'}), 401

        user = dict(user)

        # 老用户登录成功的这一刻才有明文密码，顺手升级成新哈希
        if is_legacy_hash(user['password']):
            new_hash = hash_password(password)
            if DATABASE_URL:
                cursor = conn.cursor()
                cursor.execute('UPDATE users SET password = %s WHERE id = %s', (new_hash, user['id']))
                cursor.close()
            else:
                conn.execute('UPDATE users SET password = ? WHERE id = ?', (new_hash, user['id']))
            conn.commit()
    finally:
        conn.close()

    session['user_id'] = user['id']
    session['username'] = user['username']

    return jsonify({
        'message': 'Login successful',
        'user': {'id': user['id'], 'username': user['username'], 'email': user['email']}
    })

# ── 登出 ──────────────────────────────────────────
@auth_bp.route('/logout', methods=['POST'])
def logout():
    session.clear()
    return jsonify({'message': 'Logout successful'})

# ── 检查当前登录状态 ───────────────────────────────
@auth_bp.route('/me', methods=['GET'])
def me():
    if 'user_id' not in session:
        return jsonify({'error': 'Not logged in'}), 401
    return jsonify({'user_id': session['user_id'], 'username': session['username']})

# ── 更新个人资料 ───────────────────────────────────
@auth_bp.route('/profile', methods=['PUT'])
def update_profile():
    if 'user_id' not in session:
        return jsonify({'error': 'Not logged in'}), 401
 
    data = request.get_json()
    username = data.get('username', '').strip()
    email    = data.get('email', '').strip()
    password = data.get('password', '')
 
    if not username or not email:
        return jsonify({'error': 'Username and email cannot be empty'}), 400
    if not is_valid_email(email):
        return jsonify({'error': 'Invalid email format'}), 400
 
    conn = get_db()
    try:
        if password:
            # 更新包含密码
            if DATABASE_URL:
                cursor = conn.cursor()
                cursor.execute(
                    'UPDATE users SET username=%s, email=%s, password=%s WHERE id=%s',
                    (username, email, hash_password(password), session['user_id'])
                )
                cursor.close()
            else:
                conn.execute(
                    'UPDATE users SET username=?, email=?, password=? WHERE id=?',
                    (username, email, hash_password(password), session['user_id'])
                )
        else:
            # 不更新密码
            if DATABASE_URL:
                cursor = conn.cursor()
                cursor.execute(
                    'UPDATE users SET username=%s, email=%s WHERE id=%s',
                    (username, email, session['user_id'])
                )
                cursor.close()
            else:
                conn.execute(
                    'UPDATE users SET username=?, email=? WHERE id=?',
                    (username, email, session['user_id'])
                )
        conn.commit()
 
        # 更新 session
        session['username'] = username
 
        return jsonify({
            'message': 'Profile updated',
            'user': {'username': username, 'email': email}
        })
    except Exception as e:
        print(f"Profile update error: {e}")
        return jsonify({'error': 'Username or email already in use'}), 409
    finally:
        conn.close()