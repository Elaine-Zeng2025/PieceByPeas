from flask import Blueprint, request, jsonify, session
import json
from datetime import date, datetime, timedelta
from database import get_db, DATABASE_URL
from suggestions import GROUPS, ai_suggestion, template_suggestion

meals_bp = Blueprint('meals', __name__)

VALID_TYPES = {'breakfast', 'brunch', 'lunch', 'dinner', 'snack'}
VALID_INCLUDES = {'grains', 'protein', 'vegetables', 'fruits', 'dairy', 'snacks'}

def login_required(f):
    
    from functools import wraps
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user_id' not in session:
            return jsonify({'error': 'Please log in first'}), 401
        return f(*args, **kwargs)
    return decorated

def db_execute(conn, sql, params=()):
    if DATABASE_URL:
        sql = sql.replace('?', '%s')
        cursor = conn.cursor()
        cursor.execute(sql, params)
        return cursor
    else:
        return conn.execute(sql, params)

@meals_bp.route('/', methods=['POST'])
@login_required
def add_meal():
    data = request.get_json()
    title     = data.get('title', '').strip()
    meal_type = data.get('type', '')
    meal_time = data.get('time', '')
    includes  = data.get('includes', [])
    tags      = data.get('tags', [])

    if not title or not meal_type or not meal_time:
        return jsonify({'error': 'Title, type, and time cannot be empty'}), 400
    if meal_type not in VALID_TYPES:
        return jsonify({'error': 'Invalid meal type'}), 400

# 过滤非法的食物分类，并把数组序列化为 JSON 字符串存入数据库
    valid_includes = [i for i in includes if i in VALID_INCLUDES]
    includes_str = json.dumps(valid_includes)
    tags_str = json.dumps(tags)  

    conn = get_db()
    cursor = db_execute(conn,
        'INSERT INTO meals (user_id, title, type, meal_time, includes, tags) VALUES (?, ?, ?, ?, ?, ?)',
        (session['user_id'], title, meal_type, meal_time, includes_str, tags_str)
    )
    conn.commit()

    if DATABASE_URL:
        cursor.execute('SELECT lastval()')
        new_id = cursor.fetchone()['lastval']
        cursor.close()
    else:
        new_id = cursor.lastrowid

    conn.close()
    return jsonify({'message': 'The record has been saved', 'id': new_id}), 201

# ── 获取当前用户所有记录 ───────────────────────────
def fetch_meals(user_id):
    conn = get_db()
    cursor = db_execute(conn,
        'SELECT * FROM meals WHERE user_id = ? ORDER BY created_at DESC',
        (user_id,)
    )
    rows = cursor.fetchall()
    if DATABASE_URL:
        cursor.close()
    conn.close()

    meals = []
    for row in rows:
        row = dict(row)
        meals.append({
            'id':         row['id'],
            'title':      row['title'],
            'type':       row['type'],
            'time':       row['meal_time'],
            'includes':   json.loads(row['includes']),
            'tags':       json.loads(row['tags']),
            'created_at': str(row['created_at'])
        })
    return meals

@meals_bp.route('/', methods=['GET'])
@login_required
def get_meals():
    return jsonify(fetch_meals(session['user_id']))

# ── AI 建议 ───────────────────────────────────────
@meals_bp.route('/ai-suggestion', methods=['POST'])
@login_required
def create_ai_suggestion():
    data = request.get_json(silent=True) or {}
    lang = 'zh' if data.get('lang') == 'zh' else 'en'
    try:
        day = date.fromisoformat(data.get('date', ''))
        # 浏览器与 UTC 相差的分钟数，多伦多冬天是 300
        offset = timedelta(minutes=int(data.get('tz_offset', 0)))
    except (TypeError, ValueError, OverflowError):
        return jsonify({'error': 'Invalid date or tz_offset'}), 400

    # 餐食从数据库按当前用户读取，不相信前端传来的内容
    # created_at 是 UTC，先换算成用户本地日期
    all_meals = fetch_meals(session['user_id'])
    for m in all_meals:
        m['day'] = (datetime.fromisoformat(m['created_at']) - offset).date()
    today = [m for m in all_meals if m['day'] == day]
    if not today:
        return jsonify({'error': 'No meals recorded on this date'}), 400

    # 前 7 天里，每个类别出现在几天中
    week = {day - timedelta(days=i) for i in range(1, 8)}
    history = {
        g: len({m['day'] for m in all_meals if m['day'] in week and g in m['includes']})
        for g in GROUPS
    }

    try:
        result = ai_suggestion(today, history, lang)
        source = 'ai'
    except Exception as e:
        # 没配 key、超时、限流、格式不对：都退回模板版，页面照常可用
        print(f"AI suggestion failed: {type(e).__name__}: {e}")
        result = template_suggestion(today, lang)
        source = 'template'
    return jsonify({'source': source, **result})

# ── 删除一条记录 ───────────────────────────────────
@meals_bp.route('/<int:meal_id>', methods=['DELETE'])
@login_required
def delete_meal(meal_id):
    conn = get_db()
    cursor = db_execute(conn,
        'DELETE FROM meals WHERE id = ? AND user_id = ?',
        (meal_id, session['user_id'])
    )
    conn.commit()
    affected = cursor.rowcount
    if DATABASE_URL:
        cursor.close()
    conn.close()

    if affected == 0:
        return jsonify({'error': 'Record does not exist or you are not the owner'}), 404
    return jsonify({'message': 'Deleted successfully'})

# ── 编辑一条记录 ───────────────────────────────
@meals_bp.route('/<int:meal_id>', methods=['PUT'])
@login_required
def update_meal(meal_id):
    data = request.get_json()
    title     = data.get('title', '').strip()
    meal_type = data.get('type', '')
    meal_time = data.get('time', '')
    includes  = data.get('includes', [])
    tags      = data.get('tags', [])

    if not title or not meal_type or not meal_time:
        return jsonify({'error': '标题、类型、时间不能为空'}), 400

    valid_includes = [i for i in includes if i in VALID_INCLUDES]
    includes_str = json.dumps(valid_includes)
    tags_str = json.dumps(tags)

    conn = get_db()
    cursor = db_execute(conn,
        'UPDATE meals SET title=?, type=?, meal_time=?, includes=?, tags=? WHERE id=? AND user_id=?',
        (title, meal_type, meal_time, includes_str, tags_str, meal_id, session['user_id'])
    )
    conn.commit()
    affected = cursor.rowcount
    if DATABASE_URL: cursor.close()
    conn.close()

    if affected == 0:
        return jsonify({'error': '记录不存在或无权修改'}), 404
    return jsonify({'message': '已更新'})