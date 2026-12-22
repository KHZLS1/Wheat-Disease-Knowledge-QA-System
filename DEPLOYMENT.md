# 小麦病害知识质量评估系统 - 部署说明

## 📋 目录
- [项目概述](#一项目概述)
- [环境要求](#二环境要求)
- [本地开发部署](#三本地开发部署)
- [生产环境部署](#四生产环境部署)
- [数据库配置](#五数据库配置)
- [Neo4j图数据库配置](#六neo4j图数据库配置)
- [Nginx反向代理](#七nginx反向代理)
- [系统服务配置](#八系统服务配置)
- [备份与监控](#九备份与监控)
- [故障排除](#十故障排除)

---

## 一、项目概述

本系统是一个基于 Flask 框架和大语言模型（LLM）的小麦病害知识质量评估系统，主要功能包括：

- 知识采集与三元组提取
- 基于 AHP 的质量评估
- 知识图谱可视化
- 用户认证与权限管理
- 数据统计与分析

### 技术栈

| 组件 | 技术选型 |
|------|----------|
| 后端框架 | Flask 2.x |
| ORM | SQLAlchemy 2.x |
| 数据库迁移 | Flask-Migrate |
| 数据库 | SQLite (开发) / MySQL/PostgreSQL (生产) |
| 图数据库 | Neo4j |
| 前端 | HTML + JavaScript + ECharts |
| NLP/ML | Transformers, PyTorch, Jieba, Scikit-learn |
| 任务队列 | (可选) Celery + Redis |

---

## 二、环境要求

### 最低配置

- **操作系统**: Windows 10+, Ubuntu 20.04+, macOS 11+
- **Python**: 3.9 或更高版本
- **内存**: 4GB RAM
- **磁盘**: 10GB 可用空间

### 推荐配置

- **操作系统**: Ubuntu 22.04 LTS
- **Python**: 3.10+
- **内存**: 8GB+ RAM
- **磁盘**: 50GB+ SSD
- **CPU**: 4 核或更多

---

## 三、本地开发部署

### 3.1 克隆或下载项目

```bash
cd /path/to/your/workspace
# 如果使用 Git
# git clone <repository-url>
cd wheat_disease_qa
```

### 3.2 创建虚拟环境

**Windows (PowerShell)**:
```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
```

**Windows (CMD)**:
```cmd
python -m venv .venv
.venv\Scripts\activate.bat
```

**Linux/macOS**:
```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 3.3 安装依赖

```bash
pip install --upgrade pip
pip install -r requirements.txt
```

### 3.4 配置环境变量

复制示例配置文件（如果有），或创建 `.env` 文件：

```env
# Flask 配置
FLASK_APP=app.py
FLASK_ENV=development
SECRET_KEY=your-secret-key-change-this-in-production!

# 数据库配置
# SQLite (默认)
DATABASE_URL=sqlite:///wheat_disease.db

# MySQL (可选)
# DATABASE_URL=mysql+pymysql://user:password@localhost:3306/wheat_disease

# PostgreSQL (可选)
# DATABASE_URL=postgresql://user:password@localhost:5432/wheat_disease

# Neo4j 配置 (可选)
NEO4J_URI=bolt://localhost:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=your-neo4j-password

# API 密钥 (用于 LLM 评估)
OPENAI_API_KEY=your-deepseek-api-key-here

# 文件上传配置
UPLOAD_FOLDER=./uploads
MAX_CONTENT_LENGTH=16777216
```

### 3.5 初始化数据库

```bash
# 启动应用会自动初始化
python app.py
```

或者手动初始化：

```python
from app import app, db
from app.db_init import init_database

with app.app_context():
    db.create_all()
    init_database()
```

### 3.6 启动开发服务器

```bash
python app.py
```

访问地址: http://127.0.0.1:5002

**默认管理员账号**:
- 用户名: `admin`
- 密码: `admin123`

⚠️ **重要**: 首次登录后请立即修改默认密码！

---

## 四、生产环境部署

### 4.1 服务器准备

#### 更新系统 (Ubuntu/Debian)

```bash
sudo apt update && sudo apt upgrade -y
sudo apt install -y python3 python3-pip python3-venv nginx git
```

#### 创建应用用户

```bash
sudo useradd -m -s /bin/bash wheatapp
sudo su - wheatapp
```

### 4.2 部署应用

```bash
# 克隆或上传项目
cd ~
# git clone <repository-url> wheat_disease_qa
cd wheat_disease_qa

# 创建虚拟环境
python3 -m venv .venv
source .venv/bin/activate

# 安装依赖
pip install --upgrade pip
pip install -r requirements.txt

# 创建必要的目录
mkdir -p uploads logs
```

### 4.3 配置生产环境

创建生产环境配置文件 `.env.production`:

```env
FLASK_APP=app.py
FLASK_ENV=production
SECRET_KEY=change-this-to-a-very-long-random-secret-key!

# 生产数据库
DATABASE_URL=postgresql://user:password@localhost:5432/wheat_disease

# Neo4j
NEO4J_URI=bolt://localhost:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=secure-neo4j-password

# API
OPENAI_API_KEY=your-production-api-key

# 文件
UPLOAD_FOLDER=/var/lib/wheatapp/uploads
MAX_CONTENT_LENGTH=16777216
```

### 4.4 使用 Gunicorn 部署

安装 Gunicorn:

```bash
pip install gunicorn
```

创建 Gunicorn 配置文件 `gunicorn_config.py`:

```python
import multiprocessing

bind = "127.0.0.1:8000"
workers = multiprocessing.cpu_count() * 2 + 1
worker_class = "sync"
worker_connections = 1000
max_requests = 1000
max_requests_jitter = 50
timeout = 120
keepalive = 5
preload_app = True
daemon = False
pidfile = "/var/run/wheatapp/gunicorn.pid"
accesslog = "/var/log/wheatapp/access.log"
errorlog = "/var/log/wheatapp/error.log"
loglevel = "info"
```

创建必要的目录:

```bash
sudo mkdir -p /var/run/wheatapp /var/log/wheatapp /var/lib/wheatapp/uploads
sudo chown -R wheatapp:wheatapp /var/run/wheatapp /var/log/wheatapp /var/lib/wheatapp
```

---

## 五、数据库配置

### 5.1 SQLite (默认)

无需额外配置，适合开发和小型部署。

### 5.2 MySQL/MariaDB

安装依赖:

```bash
pip install pymysql cryptography
```

创建数据库:

```sql
CREATE DATABASE wheat_disease CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER 'wheatapp'@'localhost' IDENTIFIED BY 'your-password';
GRANT ALL PRIVILEGES ON wheat_disease.* TO 'wheatapp'@'localhost';
FLUSH PRIVILEGES;
```

配置环境变量:

```env
DATABASE_URL=mysql+pymysql://wheatapp:your-password@localhost:3306/wheat_disease
```

### 5.3 PostgreSQL

安装依赖:

```bash
pip install psycopg2-binary
```

创建数据库:

```sql
CREATE DATABASE wheat_disease;
CREATE USER wheatapp WITH PASSWORD 'your-password';
GRANT ALL PRIVILEGES ON DATABASE wheat_disease TO wheatapp;
```

配置环境变量:

```env
DATABASE_URL=postgresql://wheatapp:your-password@localhost:5432/wheat_disease
```

---

## 六、Neo4j图数据库配置

### 6.1 安装 Neo4j (Docker 方式)

```bash
docker run -d \
    --name wheatapp-neo4j \
    -p 7474:7474 \
    -p 7687:7687 \
    -e NEO4J_AUTH=neo4j/your-password \
    -v neo4j_data:/data \
    neo4j:5
```

### 6.2 本地安装 (Ubuntu)

```bash
wget -O - https://debian.neo4j.com/neotechnology.gpg.key | sudo apt-key add -
echo 'deb https://debian.neo4j.com stable 5' | sudo tee /etc/apt/sources.list.d/neo4j.list
sudo apt update
sudo apt install neo4j
sudo systemctl enable --now neo4j
```

首次访问 http://localhost:7474 并修改密码。

### 6.3 配置应用

在 `.env` 中配置:

```env
NEO4J_URI=bolt://localhost:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=your-neo4j-password
```

---

## 七、Nginx反向代理

### 7.1 安装 Nginx

```bash
sudo apt install nginx
```

### 7.2 配置 Nginx

创建配置文件 `/etc/nginx/sites-available/wheatapp`:

```nginx
upstream wheatapp_backend {
    server 127.0.0.1:8000 fail_timeout=0;
}

server {
    listen 80;
    server_name your-domain.com www.your-domain.com;

    client_max_body_size 20M;

    access_log /var/log/nginx/wheatapp_access.log;
    error_log /var/log/nginx/wheatapp_error.log;

    location / {
        proxy_pass http://wheatapp_backend;
        proxy_redirect off;
        proxy_set_header Host $http_host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        
        proxy_connect_timeout 60s;
        proxy_send_timeout 120s;
        proxy_read_timeout 120s;
    }

    location /static {
        alias /home/wheatapp/wheat_disease_qa/static;
        expires 30d;
        add_header Cache-Control "public, immutable";
    }
}
```

启用配置:

```bash
sudo ln -s /etc/nginx/sites-available/wheatapp /etc/nginx/sites-enabled/
sudo rm -f /etc/nginx/sites-enabled/default

# 测试配置
sudo nginx -t

# 重启 Nginx
sudo systemctl restart nginx
```

### 7.3 SSL 配置 (推荐)

使用 Let's Encrypt 免费证书:

```bash
sudo apt install certbot python3-certbot-nginx
sudo certbot --nginx -d your-domain.com -d www.your-domain.com
```

---

## 八、系统服务配置

### 8.1 创建 Systemd 服务

创建 `/etc/systemd/system/wheatapp.service`:

```ini
[Unit]
Description=Wheat Disease Knowledge Quality Assessment System
After=network.target postgresql.service neo4j.service

[Service]
Type=notify
User=wheatapp
Group=wheatapp
WorkingDirectory=/home/wheatapp/wheat_disease_qa
Environment="PATH=/home/wheatapp/wheat_disease_qa/.venv/bin"
EnvironmentFile=/home/wheatapp/wheat_disease_qa/.env.production
ExecStart=/home/wheatapp/wheat_disease_qa/.venv/bin/gunicorn -c gunicorn_config.py app:app
ExecReload=/bin/kill -s HUP $MAINPID
KillMode=mixed
TimeoutStopSec=5
PrivateTmp=true
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```

### 8.2 启用服务

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now wheatapp

# 查看状态
sudo systemctl status wheatapp

# 查看日志
sudo journalctl -u wheatapp -f
```

---

## 九、备份与监控

### 9.1 数据备份脚本

创建备份脚本 `/home/wheatapp/backup.sh`:

```bash
#!/bin/bash

BACKUP_DIR="/var/backups/wheatapp"
DATE=$(date +%Y%m%d_%H%M%S)

mkdir -p $BACKUP_DIR

# 备份 SQLite/复制数据库文件
if [ -f /home/wheatapp/wheat_disease_qa/wheat_disease.db ]; then
    cp /home/wheatapp/wheat_disease_qa/wheat_disease.db $BACKUP_DIR/wheat_disease_$DATE.db
fi

# 导出数据为 JSON
/home/wheatapp/wheat_disease_qa/.venv/bin/python << 'EOF'
from app import app, db
from app.models import Disease, Triple, User
import json
from datetime import datetime

with app.app_context():
    data = {
        'exported_at': datetime.utcnow().isoformat(),
        'diseases': [{'id': d.id, 'name': d.name, 'description': d.description} for d in Disease.query.all()],
        'triples': [{'id': t.id, 'head_entity': t.head_entity, 'relation': t.relation, 'tail_entity': t.tail_entity} for t in Triple.query.all()],
        'users': [{'id': u.id, 'username': u.username, 'role': u.role} for u in User.query.all()]
    }
    with open('$BACKUP_DIR/data_$DATE.json', 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
EOF

# 备份上传文件
tar -czf $BACKUP_DIR/uploads_$DATE.tar.gz -C /var/lib/wheatapp uploads

# 保留最近 30 天的备份
find $BACKUP_DIR -type f -mtime +30 -delete

echo "Backup completed: $DATE"
```

设置执行权限:

```bash
chmod +x /home/wheatapp/backup.sh
```

添加到 crontab:

```bash
sudo crontab -e -u wheatapp
```

添加以下行（每天凌晨2点备份）:

```
0 2 * * * /home/wheatapp/backup.sh >> /var/log/wheatapp/backup.log 2>&1
```

### 9.2 日志轮转

创建 `/etc/logrotate.d/wheatapp`:

```
/var/log/wheatapp/*.log {
    daily
    rotate 14
    compress
    delaycompress
    notifempty
    create 0640 wheatapp wheatapp
    sharedscripts
    postrotate
        [ -f /var/run/wheatapp/gunicorn.pid ] && kill -USR1 $(cat /var/run/wheatapp/gunicorn.pid)
    endscript
}
```

---

## 十、故障排除

### 问题1：应用无法启动

**检查**:
```bash
# 查看服务状态
sudo systemctl status wheatapp

# 查看应用日志
sudo journalctl -u wheatapp -n 50

# 查看 Gunicorn 错误日志
sudo tail -50 /var/log/wheatapp/error.log
```

### 问题2：数据库连接失败

**检查**:
1. 数据库服务是否运行
2. 配置的用户权限是否正确
3. 防火墙设置

### 问题3：502 Bad Gateway (Nginx)

**原因**: 后端应用没有响应。

**检查**:
```bash
# 检查 Gunicorn 是否运行
ps aux | grep gunicorn

# 查看应用是否监听在正确端口
sudo netstat -tlnp | grep 8000

# 重启服务
sudo systemctl restart wheatapp
```

### 问题4：静态文件 404

**检查 Nginx 配置**:
- `alias` 路径是否正确
- 文件权限是否正确

### 问题5：上传文件失败

**检查**:
1. `UPLOAD_FOLDER` 目录存在且有写入权限
2. `MAX_CONTENT_LENGTH` 配置足够
3. Nginx 的 `client_max_body_size` 足够

---

## 十一、Docker 部署 (可选)

### Dockerfile

```dockerfile
FROM python:3.10-slim

WORKDIR /app

RUN apt update && apt install -y --no-install-recommends gcc libpq-dev && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt gunicorn

COPY . .

RUN mkdir -p uploads logs

EXPOSE 8000

CMD ["gunicorn", "-c", "gunicorn_config.py", "app:app"]
```

### Docker Compose

```yaml
version: '3.8'

services:
  web:
    build: .
    ports:
      - "8000:8000"
    environment:
      - FLASK_ENV=production
      - SECRET_KEY=${SECRET_KEY}
      - DATABASE_URL=postgresql://wheatapp:${DB_PASSWORD}@db/wheat_disease
      - NEO4J_URI=bolt://neo4j:7687
      - NEO4J_USER=neo4j
      - NEO4J_PASSWORD=${NEO4J_PASSWORD}
      - OPENAI_API_KEY=${OPENAI_API_KEY}
    volumes:
      - ./uploads:/app/uploads
      - ./logs:/app/logs
    depends_on:
      - db
      - neo4j
    restart: unless-stopped

  db:
    image: postgres:15-alpine
    environment:
      - POSTGRES_USER=wheatapp
      - POSTGRES_PASSWORD=${DB_PASSWORD}
      - POSTGRES_DB=wheat_disease
    volumes:
      - postgres_data:/var/lib/postgresql/data
    restart: unless-stopped

  neo4j:
    image: neo4j:5
    environment:
      - NEO4J_AUTH=neo4j/${NEO4J_PASSWORD}
    ports:
      - "7474:7474"
      - "7687:7687"
    volumes:
      - neo4j_data:/data
    restart: unless-stopped

  nginx:
    image: nginx:alpine
    ports:
      - "80:80"
      - "443:443"
    volumes:
      - ./nginx.conf:/etc/nginx/conf.d/default.conf:ro
      - ./static:/app/static:ro
      - ./ssl:/etc/nginx/ssl:ro
    depends_on:
      - web
    restart: unless-stopped

volumes:
  postgres_data:
  neo4j_data:
```

---

## 📚 相关文档

- [项目主README](README.md)
- [登录系统说明](LOGIN_SYSTEM_README.md)
- [数据库迁移说明](MIGRATIONS.md)
- [AHP使用说明](AHP使用说明.md)

---

**部署完成！如有问题，请参考各模块文档或提交Issue。**
