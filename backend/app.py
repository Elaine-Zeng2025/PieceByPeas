import os
from pathlib import Path
from dotenv import load_dotenv

# 必须在 import database 之前执行，因为它一导入就会读取 DATABASE_URL
load_dotenv(Path(__file__).parent / '.env')

from flask import Flask, send_from_directory
from flask_cors import CORS
from database import init_db
from routes.auth import auth_bp
from routes.meals import meals_bp

FRONTEND_DIR = Path(__file__).resolve().parent.parent
PUBLIC_TYPES = {'.html', '.js', '.css', '.png'}

app = Flask(__name__, static_folder=None)
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'dev-secret-key-change-in-production')

# Render 会自动设置 RENDER=true
IS_PROD = os.environ.get('RENDER') == 'true'
app.config['SESSION_COOKIE_SECURE'] = IS_PROD
app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'
app.config['SESSION_COOKIE_HTTPONLY'] = True

CORS(app, 
     supports_credentials=True,
     origins=['http://localhost:5000',
               'https://piecebypeas.onrender.com', 
               'https://Elaine-Zeng2025.github.io'])

init_db()

app.register_blueprint(auth_bp, url_prefix='/api/auth')
app.register_blueprint(meals_bp, url_prefix='/api/meals')

@app.route('/api/health')
def health():
    return {'status': 'ok'}

@app.route('/')
def home():
    return send_from_directory(FRONTEND_DIR, 'index.html')

@app.route('/<path:path>')
def serve_static(path):
    if path.startswith('api/'):
        return {'error': 'not found'}, 404
    # 只公开根目录下的前端文件，避免 backend/.env、meals.db 被直接下载
    if '/' in path or Path(path).suffix not in PUBLIC_TYPES:
        return {'error': 'not found'}, 404
    return send_from_directory(FRONTEND_DIR, path)

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(debug=not IS_PROD, host='0.0.0.0', port=port)