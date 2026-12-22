from flask import Blueprint, render_template, request, redirect, url_for, flash, session, jsonify
from urllib.parse import urlparse
from app.models import User
from app import db
from app.utils.auth import (
    login_user,
    logout_user,
    get_current_user,
    api_login_required,
    validate_request_csrf,
)

auth_bp = Blueprint('auth', __name__)


def _is_safe_redirect(target):
    """校验跳转目标是否为站内相对路径，防止开放重定向。"""
    if not target:
        return False
    parsed = urlparse(target)
    # 必须是相对路径（无 scheme、无 netloc），且以单个 / 开头
    return not parsed.scheme and not parsed.netloc and target.startswith('/')


@auth_bp.route('/login', methods=['GET', 'POST'])
def login():
    if get_current_user():
        return redirect(url_for('main.index'))
    
    if request.method == 'POST':
        if not validate_request_csrf():
            flash('安全校验失败，请刷新页面后重试', 'danger')
            return render_template('login.html'), 400

        username = (request.form.get('username') or '').strip()
        password = request.form.get('password') or ''
        remember = request.form.get('remember') == 'on'
        
        if not username or not password:
            flash('请输入用户名和密码', 'danger')
            return render_template('login.html')
        
        user = User.query.filter_by(username=username).first()
        
        if user and user.check_password(password):
            login_user(user, remember=remember)
            flash(f'欢迎回来，{user.username}！', 'success')
            next_page = request.args.get('next')
            # 仅允许站内相对路径，防止开放重定向
            if next_page and _is_safe_redirect(next_page):
                return redirect(next_page)
            return redirect(url_for('main.index'))
        else:
            flash('用户名或密码错误', 'danger')
    
    return render_template('login.html')

@auth_bp.route('/logout')
def logout():
    logout_user()
    flash('您已成功退出登录', 'success')
    return redirect(url_for('auth.login'))

@auth_bp.route('/register', methods=['GET', 'POST'])
def register():
    if get_current_user():
        return redirect(url_for('main.index'))
    
    if request.method == 'POST':
        if not validate_request_csrf():
            flash('安全校验失败，请刷新页面后重试', 'danger')
            return render_template('register.html'), 400

        username = (request.form.get('username') or '').strip()
        password = request.form.get('password') or ''
        password_confirm = request.form.get('password_confirm') or ''
        
        if not username or not password:
            flash('请填写所有字段', 'danger')
            return render_template('register.html')

        if len(username) < 3 or len(username) > 50:
            flash('用户名长度需为 3 ~ 50 个字符', 'danger')
            return render_template('register.html')

        if len(password) < 6:
            flash('密码长度不能少于 6 位', 'danger')
            return render_template('register.html')
        
        if password != password_confirm:
            flash('两次输入的密码不一致', 'danger')
            return render_template('register.html')
        
        if User.query.filter_by(username=username).first():
            flash('用户名已存在', 'danger')
            return render_template('register.html')
        
        user = User(username=username, role='user')
        user.set_password(password)
        db.session.add(user)
        db.session.commit()
        
        flash('注册成功，请登录', 'success')
        return redirect(url_for('auth.login'))
    
    return render_template('register.html')


@auth_bp.route('/api/change-password', methods=['POST'])
@api_login_required
def change_password():
    """当前登录用户在线修改密码（校验原密码与 CSRF Token）。"""
    if not validate_request_csrf():
        return jsonify({'success': False, 'error': '安全校验失败，请刷新页面后重试'}), 403

    data = request.get_json(silent=True) or {}
    old_password = data.get('old_password') or ''
    new_password = data.get('new_password') or ''
    confirm_password = data.get('confirm_password') or ''

    if not old_password or not new_password:
        return jsonify({'success': False, 'error': '请填写当前密码和新密码'}), 400

    if len(new_password) < 6:
        return jsonify({'success': False, 'error': '新密码长度不能少于 6 位'}), 400

    if new_password != confirm_password:
        return jsonify({'success': False, 'error': '两次输入的新密码不一致'}), 400

    if old_password == new_password:
        return jsonify({'success': False, 'error': '新密码不能与当前密码相同'}), 400

    user = get_current_user()
    if not user or not user.check_password(old_password):
        return jsonify({'success': False, 'error': '当前密码不正确'}), 400

    user.set_password(new_password)
    db.session.commit()
    return jsonify({'success': True, 'message': '密码修改成功，下次登录请使用新密码'})
