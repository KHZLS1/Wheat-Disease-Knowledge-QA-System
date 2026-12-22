# 登录系统使用说明

## 📋 目录
- [概述](#一概述)
- [功能特性](#二功能特性)
- [快速开始](#三快速开始)
- [用户管理](#四用户管理)
- [技术实现](#五技术实现)
- [装饰器说明](#六装饰器说明)
- [故障排除](#七故障排除)
- [安全建议](#八安全建议)
- [API接口](#九api接口)

---

## 一、概述

小麦病害知识质量评估系统现已集成完整的用户认证与授权系统，提供安全的访问控制和角色权限管理。

### 设计目标

- ✅ **安全性**: 密码哈希存储、Session安全管理
- ✅ **易用性**: 简洁的登录/注册界面
- ✅ **灵活性**: 支持多种角色权限
- ✅ **可扩展**: 易于添加新的权限和角色

---

## 二、功能特性

### 用户认证
- 🔐 **安全密码存储**: 使用 Werkzeug 的安全哈希算法
- 📝 **用户注册**: 新用户自主注册账号
- 🔑 **用户登录**: Session-based 认证
- 🚪 **用户登出**: 安全退出登录
- 👤 **个人信息**: 用户信息查看与修改

### 角色权限
- **admin (管理员)**:
  - 完全访问所有功能
  - 访问管理后台
  - 用户管理
  - 系统设置

- **user (普通用户)**:
  - 知识采集与评估
  - 知识图谱浏览
  - 个人评估记录
  - 无法访问管理后台

### 页面保护
- ✅ 首页需登录后访问
- ✅ 管理后台仅管理员可访问
- ✅ 所有业务路由均有权限控制

---

## 三、快速开始

### 3.1 初始化数据库

系统首次启动会自动初始化数据库并创建默认管理员账号，也可手动确认：

```python
from app import app, db
from app.models import User

with app.app_context():
    # 检查是否已有管理员
    admin = User.query.filter_by(username='admin').first()
    if not admin:
        admin = User(username='admin', role='admin')
        admin.set_password('admin123')
        db.session.add(admin)
        db.session.commit()
        print('默认管理员创建成功！')
```

### 3.2 启动应用

```bash
python app.py
```

### 3.3 访问系统

打开浏览器访问：

| 页面 | URL | 说明 |
|------|-----|------|
| 登录页 | http://127.0.0.1:5002/login | 用户登录 |
| 注册页 | http://127.0.0.1:5002/register | 新用户注册 |
| 首页 | http://127.0.0.1:5002/ | 系统首页（需登录） |
| 管理后台 | http://127.0.0.1:5002/admin | 管理后台（仅管理员） |

### 3.4 默认登录信息

```
用户名: admin
密码: admin123
```

⚠️ **重要警告**:
- 首次登录后请立即修改默认密码！
- 不要在生产环境使用此默认密码！

---

## 四、用户管理

### 4.1 创建新用户

**方式1：通过注册页面**
1. 访问 `http://127.0.0.1:5002/register`
2. 填写用户名和密码
3. 点击"注册"按钮
4. 使用新账号登录

**方式2：通过Python代码**
```python
from app import app, db
from app.models import User

with app.app_context():
    # 创建普通用户
    user = User(username='newuser', role='user')
    user.set_password('password123')
    db.session.add(user)
    
    # 创建管理员
    admin = User(username='anotheradmin', role='admin')
    admin.set_password('securepassword')
    db.session.add(admin)
    
    db.session.commit()
```

### 4.2 修改密码

**方式1：用户自助（如前端支持）**

**方式2：管理员重置**
```python
from app import app, db
from app.models import User

with app.app_context():
    user = User.query.filter_by(username='someuser').first()
    if user:
        user.set_password('newpassword')
        db.session.commit()
        print('密码重置成功！')
```

### 4.3 删除用户

```python
from app import app, db
from app.models import User

with app.app_context():
    user = User.query.filter_by(username='someuser').first()
    if user:
        db.session.delete(user)
        db.session.commit()
        print('用户删除成功！')
```

### 4.4 查看所有用户

```python
from app import app, db
from app.models import User

with app.app_context():
    users = User.query.all()
    for user in users:
        print(f'ID: {user.id}, 用户名: {user.username}, 角色: {user.role}')
```

---

## 五、技术实现

### 5.1 文件结构

```
app/
├── __init__.py              # 应用初始化，包含默认管理员创建
├── models.py                # 数据库模型，包含 User 类
├── routes/
│   ├── __init__.py
│   ├── auth.py              # 认证路由（登录/登出/注册）
│   ├── main.py              # 主要业务路由
│   ├── admin.py             # 管理后台路由
│   └── ...
└── utils/
    └── auth.py              # 认证工具（装饰器等）
```

### 5.2 用户模型 ([models.py](app/models.py))

```python
class User(db.Model):
    __tablename__ = 'users'
    
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(128), nullable=False)
    role = db.Column(db.String(20), default='user')  # 'admin' 或 'user'
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    def set_password(self, password):
        """设置密码（自动哈希）"""
        from werkzeug.security import generate_password_hash
        self.password_hash = generate_password_hash(password)
    
    def check_password(self, password):
        """验证密码"""
        from werkzeug.security import check_password_hash
        return check_password_hash(self.password_hash, password)
```

### 5.3 密码安全

- 使用 **Werkzeug Security** 库
- 采用 **PBKDF2** 或 **scrypt** 算法（取决于Werkzeug版本）
- 每个密码都包含唯一的盐值
- 防止彩虹表攻击

### 5.4 Session管理

- 使用 **Flask Session** 管理用户状态
- Session 存储在客户端签名 Cookie 中
- 通过 `SECRET_KEY` 签名保证安全性
- 支持 Session 过期配置

---

## 六、装饰器说明

### 6.1 @login_required

保护需要登录的路由。

**使用示例**:
```python
from app.utils.auth import login_required

@app.route('/')
@login_required
def index():
    return '需要登录才能访问'
```

### 6.2 @admin_required

保护仅管理员可访问的路由。

**使用示例**:
```python
from app.utils.auth import admin_required

@app.route('/admin')
@admin_required
def admin_dashboard():
    return '仅管理员可见'
```

### 6.3 获取当前用户

在路由中获取当前登录用户：

```python
from flask import session
from app.models import User

@app.route('/profile')
@login_required
def profile():
    user_id = session.get('user_id')
    user = User.query.get(user_id)
    return f'当前用户: {user.username}'
```

---

## 七、故障排除

### 问题1：访问页面时未跳转到登录页

**可能原因**:
- 应用未正确重启
- 装饰器未正确应用

**解决方案**:
1. 重启 Flask 应用
2. 确认路由正确应用了装饰器

### 问题2：提示"用户不存在"

**可能原因**:
- 数据库未初始化
- 用户未创建

**解决方案**:
```python
# 检查并创建默认管理员
from app import app, db
from app.models import User

with app.app_context():
    admin = User.query.filter_by(username='admin').first()
    if not admin:
        admin = User(username='admin', role='admin')
        admin.set_password('admin123')
        db.session.add(admin)
        db.session.commit()
```

### 问题3：忘记管理员密码

**解决方案**: 重置密码脚本

```python
from app import app, db
from app.models import User

with app.app_context():
    admin = User.query.filter_by(username='admin').first()
    if admin:
        admin.set_password('admin123')  # 重置为默认密码
        db.session.commit()
        print('密码已重置为: admin123')
        print('⚠️ 请立即登录并修改密码！')
```

### 问题4：Session 失效太快

**解决方案**: 在 `app/__init__.py` 中配置 Session 过期时间

```python
from datetime import timedelta

app.config['PERMANENT_SESSION_LIFETIME'] = timedelta(days=7)  # 7天过期
```

### 问题5：CSRF 错误

**解决方案**: 确保表单包含 CSRF token

---

## 八、安全建议

### 8.1 生产环境部署前检查

✅ **修改默认密码**：首次使用后立即修改 admin 账号密码
✅ **使用强密码**：管理员密码应包含大小写字母、数字、特殊字符
✅ **启用 HTTPS**：生产环境必须使用 HTTPS
✅ **配置 SECRET_KEY**：使用强随机密钥
✅ **定期备份数据库**：防止用户数据丢失
✅ **限制登录尝试**：可添加登录失败次数限制
✅ **日志记录**：记录登录/登出操作
✅ **Session 超时**：设置合理的 Session 过期时间

### 8.2 配置示例

在 `.env` 文件中配置：

```env
# Flask配置
SECRET_KEY=your-very-long-random-secret-key-here-change-in-production
PERMANENT_SESSION_LIFETIME=86400  # 24小时，单位秒

# 数据库配置（可选）
DATABASE_URL=sqlite:///wheat_disease.db
```

### 8.3 禁用注册（可选）

如果是内部系统，可在 [auth.py](app/routes/auth.py) 中禁用注册：

```python
# 注释掉注册路由或添加权限检查
@auth_bp.route('/register', methods=['GET', 'POST'])
@admin_required  # 仅管理员可创建用户
def register():
    # ...
```

---

## 九、API接口

### 9.1 登录接口

**URL**: `/login`

**方法**: `GET`, `POST`

**POST参数**:
- `username`: 用户名
- `password`: 密码
- `remember`: 是否记住（可选）

**响应**:
- 成功：重定向到首页
- 失败：显示错误信息

### 9.2 注册接口

**URL**: `/register`

**方法**: `GET`, `POST`

**POST参数**:
- `username`: 用户名
- `password`: 密码
- `confirm_password`: 确认密码

**响应**:
- 成功：重定向到登录页
- 失败：显示错误信息

### 9.3 登出接口

**URL**: `/logout`

**方法**: `GET`

**响应**: 重定向到登录页

---

## 十、模板页面说明

### login.html
- 用户名输入框
- 密码输入框
- 登录按钮
- 跳转到注册页的链接

### register.html
- 用户名输入框
- 密码输入框
- 确认密码输入框
- 注册按钮
- 跳转到登录页的链接

---

## 📚 相关文档

- [Flask官方文档 - 认证](https://flask.palletsprojects.com/en/latest/patterns/viewdecorators/)
- [Werkzeug Security](https://werkzeug.palletsprojects.com/en/latest/utils/#module-werkzeug.security)
- [项目主README](README.md)
- [部署说明](DEPLOYMENT.md)

---

## 更新日志

### v1.0 (2026-05-13)
- ✨ 添加用户认证系统
- ✨ 添加角色权限控制（admin/user）
- ✨ 保护所有业务路由
- ✨ 创建登录/注册页面
- ✨ 自动初始化默认管理员账号
- 🔒 使用安全密码哈希
- 🔐 Session管理

---

**如有问题，请参考代码注释或提交Issue！**
