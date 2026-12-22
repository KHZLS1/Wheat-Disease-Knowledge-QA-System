# 数据库迁移说明

## 📋 目录
- [概述](#一概述)
- [数据库初始化](#二数据库初始化)
- [模型变更流程](#三模型变更流程)
- [Flask-Migrate使用](#四flask-migrate使用)
- [常见迁移场景](#五常见迁移场景)
- [数据备份与恢复](#六数据备份与恢复)
- [故障排除](#七故障排除)

---

## 一、概述

本项目使用 **Flask-Migrate**（基于 Alembic）进行数据库版本管理，支持：
- ✅ 自动生成迁移脚本
- ✅ 数据库版本升级/降级
- ✅ 支持多种数据库后端（SQLite, MySQL, PostgreSQL）
- ✅ 迁移历史管理

### 当前数据模型

系统包含以下数据表：

| 表名 | 说明 | 主要字段 |
|------|------|----------|
| `diseases` | 病害信息 | id, name, description, created_at, updated_at |
| `triples` | 知识三元组 | id, disease_id, head_entity, relation, tail_entity, source, confidence, created_at, updated_at |
| `evaluations` | 评估记录 | id, triple_id, input_text, sp_score, fa_score, lc_score, t_score, total_score, confidence, explanation, created_at, rationality, completeness, logical_consistency, overall_quality |
| `sources` | 数据来源 | id, name, url, description, created_at |
| `system_stats` | 系统统计 | id, total_triples, audit_count, last_updated |
| `users` | 用户信息 | id, username, password_hash, role, created_at |

---

## 二、数据库初始化

### 2.1 首次初始化（自动）

系统首次启动时会自动初始化数据库：

```bash
python app.py
```

这会：
1. 自动创建所有数据表
2. 初始化默认管理员账号
3. 添加示例数据（如需要）

### 2.2 手动初始化

```python
from app import app, db
from app.db_init import init_database

with app.app_context():
    # 创建所有表
    db.create_all()
    
    # 初始化基础数据
    init_database()
```

### 2.3 删除并重新初始化（谨慎使用！）

```python
from app import app, db

with app.app_context():
    # 删除所有表！
    db.drop_all()
    
    # 重新创建
    db.create_all()
    
    print('数据库已重置！')
```

⚠️ **警告**: 这会删除所有数据！操作前请务必备份。

---

## 三、模型变更流程

当需要修改数据库模型时，按以下步骤操作：

### 标准流程

1. **修改模型文件** ([app/models.py](app/models.py))
2. **生成迁移脚本**（如果使用 Flask-Migrate）
3. **检查迁移脚本**
4. **执行迁移**
5. **验证变更**

### 不使用 Flask-Migrate 时

对于开发环境，可以使用简单的重建方式：

```python
from app import app, db

with app.app_context():
    # 方法1：删除并重建（丢失数据！）
    db.drop_all()
    db.create_all()
    
    # 方法2：如果有 db_init，可以重新调用
    from app.db_init import init_database
    init_database()
```

---

## 四、Flask-Migrate使用

### 4.1 安装

已包含在 [requirements.txt](requirements.txt) 中：

```bash
pip install Flask-Migrate
```

### 4.2 配置

确保 [app/__init__.py](app/__init__.py) 中已配置：

```python
from flask_migrate import Migrate

migrate = Migrate(app, db)
```

### 4.3 基本命令

#### 1. 初始化迁移仓库（仅第一次）

```bash
# Windows PowerShell
$env:FLASK_APP = "app"
flask db init

# 或使用完整 Python 命令
python -m flask --app app db init
```

这会创建 `migrations/` 目录。

#### 2. 创建迁移脚本

修改模型后，自动生成迁移脚本：

```bash
flask db migrate -m "描述此次变更"
```

示例：
```bash
flask db migrate -m "add email field to users table"
```

#### 3. 检查迁移脚本

检查生成的迁移脚本 `migrations/versions/<version>_.py`，确保没有问题。

#### 4. 执行迁移

```bash
flask db upgrade
```

#### 5. 回滚迁移

```bash
# 回滚上一次迁移
flask db downgrade

# 回滚到指定版本
flask db downgrade <version_id>
```

#### 6. 查看迁移历史

```bash
flask db history
```

#### 7. 查看当前版本

```bash
flask db current
```

### 4.4 完整示例

假设我们要给 `users` 表添加 `email` 字段：

**步骤1**: 修改 [app/models.py](app/models.py)

```python
class User(db.Model):
    # ... 现有字段 ...
    email = db.Column(db.String(120), unique=True)  # 新增字段
```

**步骤2**: 生成迁移

```bash
flask db migrate -m "add email column to users"
```

**步骤3**: 检查迁移脚本

打开 `migrations/versions/xxxxxx_add_email_column_to_users.py`，确认：

```python
def upgrade():
    op.add_column('users', sa.Column('email', sa.String(length=120), nullable=True))
    op.create_unique_constraint(None, 'users', ['email'])

def downgrade():
    op.drop_constraint(None, 'users', type_='unique')
    op.drop_column('users', 'email')
```

**步骤4**: 执行迁移

```bash
flask db upgrade
```

**步骤5**: 验证

```python
from app import app, db
from app.models import User

with app.app_context():
    # 检查新字段是否存在
    user = User.query.first()
    if user:
        print('User表结构正常')
        print('字段:', [c.name for c in User.__table__.columns])
```

---

## 五、常见迁移场景

### 场景1：添加新表

**模型代码**:
```python
class NewTable(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100))
```

**迁移**:
```bash
flask db migrate -m "create new_table"
flask db upgrade
```

### 场景2：添加字段

**模型代码**:
```python
class User(db.Model):
    # ...
    phone = db.Column(db.String(20))  # 新字段
```

**迁移**:
```bash
flask db migrate -m "add phone to users"
flask db upgrade
```

### 场景3：修改字段

**模型代码**:
```python
class User(db.Model):
    # 从 String(80) 改为 String(120)
    username = db.Column(db.String(120), unique=True, nullable=False)
```

**迁移**:
```bash
flask db migrate -m "increase username length"
flask db upgrade
```

### 场景4：删除字段

**模型代码**:
```python
class User(db.Model):
    # 删除旧字段
    # old_field = db.Column(...)
```

**迁移**:
```bash
flask db migrate -m "remove old_field from users"
flask db upgrade
```

⚠️ **注意**: 删除字段会丢失数据，操作前请备份！

### 场景5：添加索引

**模型代码**:
```python
class Triple(db.Model):
    # ...
    # 添加索引
    __table_args__ = (
        db.Index('idx_triple_disease', 'disease_id'),
        db.Index('idx_triple_relation', 'relation'),
    )
```

**迁移**:
```bash
flask db migrate -m "add indexes to triples"
flask db upgrade
```

---

## 六、数据备份与恢复

### 6.1 备份 SQLite 数据库

```bash
# 简单复制文件
copy wheat_disease.db wheat_disease.backup.db  # Windows
cp wheat_disease.db wheat_disease.backup.db    # Linux/Mac
```

### 6.2 备份为 SQL（通用）

```python
from app import app, db
from sqlalchemy import create_engine
import io

with app.app_context():
    # 获取数据库URL
    db_url = app.config['SQLALCHEMY_DATABASE_URI']
    
    # 对于 SQLite，可以直接复制文件
    if db_url.startswith('sqlite'):
        import shutil
        import os
        db_path = db_url.replace('sqlite:///', '')
        if os.path.exists(db_path):
            backup_path = db_path + '.backup'
            shutil.copy2(db_path, backup_path)
            print(f'备份已保存到: {backup_path}')
```

### 6.3 导出数据为 JSON

```python
from app import app, db
from app.models import Disease, Triple, Evaluation, User
import json
from datetime import datetime

def export_data():
    with app.app_context():
        data = {
            'exported_at': datetime.utcnow().isoformat(),
            'diseases': [
                {'id': d.id, 'name': d.name, 'description': d.description}
                for d in Disease.query.all()
            ],
            'triples': [
                {
                    'id': t.id,
                    'disease_id': t.disease_id,
                    'head_entity': t.head_entity,
                    'relation': t.relation,
                    'tail_entity': t.tail_entity,
                    'confidence': t.confidence
                }
                for t in Triple.query.all()
            ],
            'users': [
                {'id': u.id, 'username': u.username, 'role': u.role}
                for u in User.query.all()
            ]
        }
        
        with open('data_backup.json', 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        
        print('数据已导出到 data_backup.json')

export_data()
```

### 6.4 从 JSON 恢复数据

```python
from app import app, db
from app.models import Disease, Triple, Evaluation, User
import json

def import_data():
    with app.app_context():
        with open('data_backup.json', 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        # 导入病害
        for d_data in data.get('diseases', []):
            d = Disease(**d_data)
            db.session.add(d)
        
        # 导入三元组
        for t_data in data.get('triples', []):
            t = Triple(**t_data)
            db.session.add(t)
        
        # 导入用户（注意：密码需要重新设置！）
        for u_data in data.get('users', []):
            u = User(
                id=u_data['id'],
                username=u_data['username'],
                role=u_data['role']
            )
            u.set_password('password123')  # 需要重置密码
            db.session.add(u)
        
        db.session.commit()
        print('数据已导入！')

import_data()
```

---

## 七、故障排除

### 问题1：迁移脚本未检测到变更

**原因**: Alembic 可能无法自动检测某些变更。

**解决方案**:
1. 检查模型文件是否正确导入
2. 手动编辑迁移脚本
3. 或者使用 `db.drop_all()` + `db.create_all()`（开发环境）

### 问题2：迁移失败，数据库已锁定

**原因**: 另一个进程正在使用数据库。

**解决方案**:
1. 关闭所有连接到数据库的应用
2. 重启 Flask 应用
3. 再次尝试迁移

### 问题3：回滚失败

**原因**: 迁移脚本的 downgrade 有问题。

**解决方案**:
1. 检查迁移脚本的 downgrade 函数
2. 如果无法回滚，可以从备份恢复
3. 或者重建数据库（开发环境）

### 问题4：SQLite 和 MySQL 兼容性

**原因**: 某些字段类型在不同数据库中不兼容。

**解决方案**:
- 使用 SQLAlchemy 的通用类型
- 避免数据库特定功能
- 测试时使用与生产相同的数据库

### 问题5："No such table" 错误

**原因**: 表未创建。

**解决方案**:
```python
from app import app, db

with app.app_context():
    db.create_all()  # 确保所有表都创建
```

---

## 八、最佳实践

### 开发环境

✅ 在版本控制系统中包含 `migrations/` 目录
✅ 每次模型变更都创建迁移
✅ 迁移前备份数据库
✅ 在开发环境充分测试迁移

### 生产环境

✅ 迁移前完整备份
✅ 在测试环境验证迁移
✅ 计划维护窗口
✅ 准备回滚方案
✅ 监控迁移过程

### 版本控制

```
migrations/
├── README
├── alembic.ini
├── env.py
├── script.py.mako
└── versions/
    ├── 001_initial.py
    ├── 002_add_users.py
    └── 003_add_indexes.py
```

---

## 📚 相关文档

- [Flask-Migrate 文档](https://flask-migrate.readthedocs.io/)
- [Alembic 文档](https://alembic.sqlalchemy.org/)
- [SQLAlchemy 文档](https://docs.sqlalchemy.org/)
- [项目主README](README.md)
- [部署说明](DEPLOYMENT.md)

---

**如有问题，请参考代码注释或提交Issue！**
