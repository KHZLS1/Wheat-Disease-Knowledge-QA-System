from datetime import datetime
from app import db
from sqlalchemy import event

class Disease(db.Model):
    __tablename__ = 'diseases'
    
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(255), nullable=False, unique=True, index=True)
    description = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    triples = db.relationship('Triple', backref='disease', lazy=True)

class Triple(db.Model):
    __tablename__ = 'triples'
    
    id = db.Column(db.Integer, primary_key=True)
    disease_id = db.Column(db.Integer, db.ForeignKey('diseases.id'), nullable=False, index=True)
    head_entity = db.Column(db.String(255), nullable=False, index=True)
    relation = db.Column(db.String(255), nullable=False, index=True)
    tail_entity = db.Column(db.Text, nullable=False)
    source = db.Column(db.String(255), index=True)
    confidence = db.Column(db.Float, default=0.0)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, index=True)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    evaluations = db.relationship('Evaluation', backref='triple', lazy=True)


# 数据库事件监听器，实现实时同步到Neo4j
def after_insert_listener(mapper, connection, target):
    """插入后同步到Neo4j"""
    try:
        from app.utils.sync_service import sync_triple_create
        # 使用线程避免阻塞主线程
        import threading
        threading.Thread(
            target=sync_triple_create,
            args=(target.id,),
            daemon=True
        ).start()
    except Exception as e:
        print(f"同步插入事件失败: {e}")

def after_update_listener(mapper, connection, target):
    """更新后同步到Neo4j"""
    try:
        from app.utils.sync_service import sync_triple_update
        import threading
        threading.Thread(
            target=sync_triple_update,
            args=(target.id,),
            daemon=True
        ).start()
    except Exception as e:
        print(f"同步更新事件失败: {e}")

def after_delete_listener(mapper, connection, target):
    """删除后同步到Neo4j"""
    try:
        from app.utils.sync_service import sync_triple_delete
        import threading
        threading.Thread(
            target=sync_triple_delete,
            args=(target.id,),
            daemon=True
        ).start()
    except Exception as e:
        print(f"同步删除事件失败: {e}")

# 注册事件监听器
event.listen(Triple, 'after_insert', after_insert_listener)
event.listen(Triple, 'after_update', after_update_listener)
event.listen(Triple, 'after_delete', after_delete_listener)

class Evaluation(db.Model):
    __tablename__ = 'evaluations'
    
    id = db.Column(db.Integer, primary_key=True)
    triple_id = db.Column(db.Integer, db.ForeignKey('triples.id'), nullable=True, index=True)
    input_text = db.Column(db.Text, nullable=True)
    sp_score = db.Column(db.Float, default=0.0)
    fa_score = db.Column(db.Float, default=0.0)
    lc_score = db.Column(db.Float, default=0.0)
    t_score = db.Column(db.Float, default=0.0)
    total_score = db.Column(db.Float, default=0.0)
    confidence = db.Column(db.Float, default=0.0)
    explanation = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, index=True)
    
    rationality = db.Column(db.Float, default=0.0)
    completeness = db.Column(db.Float, default=0.0)
    logical_consistency = db.Column(db.Float, default=0.0)
    overall_quality = db.Column(db.Float, default=0.0)

class Source(db.Model):
    __tablename__ = 'sources'
    
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(255), nullable=False)
    url = db.Column(db.String(512))
    description = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class SystemStats(db.Model):
    __tablename__ = 'system_stats'
    
    id = db.Column(db.Integer, primary_key=True)
    total_triples = db.Column(db.Integer, default=0)
    audit_count = db.Column(db.Integer, default=0)
    last_updated = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

class User(db.Model):
    __tablename__ = 'users'
    
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(128), nullable=False)
    role = db.Column(db.String(20), default='user')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    def set_password(self, password):
        from werkzeug.security import generate_password_hash
        self.password_hash = generate_password_hash(password)
    
    def check_password(self, password):
        from werkzeug.security import check_password_hash
        return check_password_hash(self.password_hash, password)