from functools import wraps
import hmac
import secrets
from flask import session, redirect, url_for, flash, jsonify, request

def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            flash('请先登录', 'warning')
            return redirect(url_for('auth.login'))
        return f(*args, **kwargs)
    return decorated_function


def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            flash('请先登录', 'warning')
            return redirect(url_for('auth.login'))
        if session.get('user_role') != 'admin':
            flash('您没有权限访问该页面', 'danger')
            return redirect(url_for('main.index'))
        return f(*args, **kwargs)
    return decorated_function


def api_login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            return jsonify({'success': False, 'error': '请先登录'}), 401
        return f(*args, **kwargs)
    return decorated_function


def api_admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            return jsonify({'success': False, 'error': '请先登录'}), 401
        if session.get('user_role') != 'admin':
            return jsonify({'success': False, 'error': '无权执行该操作'}), 403
        return f(*args, **kwargs)
    return decorated_function


def generate_csrf_token():
    token = session.get('_csrf_token')
    if not token:
        token = secrets.token_urlsafe(32)
        session['_csrf_token'] = token
    return token


def validate_csrf_token(submitted_token):
    expected_token = session.get('_csrf_token')
    if not expected_token or not submitted_token:
        return False
    return hmac.compare_digest(str(expected_token), str(submitted_token))


def get_request_csrf_token():
    """从请求头、表单或 JSON 体中提取 CSRF Token。"""
    token = request.headers.get('X-CSRF-Token') or request.form.get('csrf_token')
    if not token and request.is_json:
        data = request.get_json(silent=True) or {}
        if isinstance(data, dict):
            token = data.get('csrf_token')
    return token


def validate_request_csrf():
    return validate_csrf_token(get_request_csrf_token())


def get_current_user():
    from app.models import User
    if 'user_id' in session:
        return User.query.get(session['user_id'])
    return None


def login_user(user, remember=False):
    session['user_id'] = user.id
    session['username'] = user.username
    session['user_role'] = user.role
    if remember:
        session.permanent = True


def logout_user():
    session.pop('user_id', None)
    session.pop('username', None)
    session.pop('user_role', None)
