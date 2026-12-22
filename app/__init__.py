from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from flask_migrate import Migrate
from markupsafe import Markup, escape
import os
import sys
from dotenv import load_dotenv

# 确保Python使用UTF-8编码
sys.stdout.reconfigure(encoding='utf-8')
sys.stderr.reconfigure(encoding='utf-8')

# 加载环境变量
load_dotenv()

# 获取当前文件所在目录的父目录（项目根目录）
basedir = os.path.abspath(os.path.dirname(os.path.dirname(__file__)))
print(f"Basedir: {basedir}")
print(f"Template folder: {os.path.join(basedir, 'templates')}")
print(f"Static folder: {os.path.join(basedir, 'static')}")
print(f"Templates folder exists: {os.path.exists(os.path.join(basedir, 'templates'))}")
print(f"Index.html exists: {os.path.exists(os.path.join(basedir, 'templates', 'index.html'))}")

# 创建Flask应用实例，指定模板和静态文件夹路径
app = Flask(__name__, 
            template_folder=os.path.join(basedir, 'templates'),
            static_folder=os.path.join(basedir, 'static'))

# 配置数据库
# 优先使用MySQL，如果没有配置则使用SQLite作为后备
mysql_uri = os.getenv('DATABASE_URL')
if mysql_uri:
    app.config['SQLALCHEMY_DATABASE_URI'] = mysql_uri
else:
    # 使用SQLite作为后备
    app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///wheat_disease.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

# 设置secret_key，用于session和flash功能
# 优先从环境变量读取；未配置时自动生成随机密钥，避免使用可预测的占位符
app.config['SECRET_KEY'] = os.getenv('SECRET_KEY')
if not app.config['SECRET_KEY']:
    import secrets
    app.config['SECRET_KEY'] = secrets.token_hex(32)
    print("警告：未配置 SECRET_KEY，已自动生成随机密钥（重启后 session 会失效）")

# 确保模板使用UTF-8编码
app.config['JSON_AS_ASCII'] = False

# 会话 Cookie 与上传大小安全配置
app.config['SESSION_COOKIE_HTTPONLY'] = True
app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB

# 创建数据库实例
db = SQLAlchemy(app)
migrate = Migrate(app, db)

from app.utils.auth import generate_csrf_token
app.jinja_env.globals['csrf_token'] = generate_csrf_token

# 导入模型
from app.models import Disease, Triple, Evaluation, Source, SystemStats

# 导入蓝图
from app.routes import admin
from app.routes.main import main
from app.routes.knowledge_graph_enhanced import knowledge_graph_bp
from app.routes.auth import auth_bp
app.register_blueprint(auth_bp)
app.register_blueprint(admin.admin_bp)
app.register_blueprint(main)
app.register_blueprint(knowledge_graph_bp)

# 初始化Neo4j和同步服务（后台异步执行，避免阻塞应用启动）
def init_services():
    """在后台线程中异步初始化外部可选服务（Neo4j、同步与自动去重）。"""
    if os.getenv('SKIP_BG_INIT', '0') == '1':
        return
    import threading
    threading.Thread(target=_run_background_services, daemon=True).start()


def _run_background_services():
    """在应用上下文中初始化 Neo4j 与自动去重。"""
    try:
        with app.app_context():
            from app.utils.neo4j_manager import init_neo4j
            neo4j_initialized = init_neo4j()
            if neo4j_initialized:
                from app.utils.sync_service import init_sync_service
                init_sync_service()
            else:
                print("Neo4j未连接，使用 SQLite 图谱模式")
            auto_deduplication()
    except Exception as e:
        print(f"后台初始化服务失败: {e}")


def _run_auto_deduplication():
    """在应用上下文中执行自动去重（保留兼容函数名）。"""
    with app.app_context():
        auto_deduplication()


def auto_deduplication():
    """
    启动时自动去重历史数据中的重复三元组
    保留创建时间最早的记录，删除后续重复记录
    """
    try:
        from app.models import Triple, Evaluation
        from app import db
        
        # 查找所有重复的三元组
        all_triples = Triple.query.all()
        seen = {}
        duplicate_ids = []
        
        for triple in all_triples:
            key = f"{triple.head_entity}|{triple.relation}|{triple.tail_entity}"
            
            if key in seen:
                # 发现重复，标记为待删除
                duplicate_ids.append(triple.id)
                
                # 如果当前这个更早，替换保留的ID
                if (seen[key]['created_at'] and triple.created_at and 
                    triple.created_at < seen[key]['created_at']):
                    duplicate_ids.remove(seen[key]['id'])
                    duplicate_ids.append(seen[key]['id'])
                    seen[key] = {
                        'id': triple.id,
                        'created_at': triple.created_at
                    }
            else:
                seen[key] = {
                    'id': triple.id,
                    'created_at': triple.created_at
                }
        
        if len(duplicate_ids) > 0:
            print(f"发现 {len(duplicate_ids)} 个重复三元组，正在自动清理...")
            
            # 删除重复的三元组及其关联的评估数据
            for triple_id in duplicate_ids:
                Evaluation.query.filter_by(triple_id=triple_id).delete()
                triple = Triple.query.get(triple_id)
                if triple:
                    db.session.delete(triple)
            
            db.session.commit()
            print(f"成功清理 {len(duplicate_ids)} 个重复三元组")
        else:
            print("数据库中没有重复的三元组")
            
    except Exception as e:
        db.session.rollback()
        print(f"自动去重失败: {e}")

def init_default_admin():
    """初始化默认管理员账号"""
    try:
        from app.models import User
        
        # 检查是否已存在管理员账号
        existing_admin = User.query.filter_by(username='admin').first()
        
        if not existing_admin:
            # 初始密码优先从环境变量读取，未配置时回退到默认值并给出强提示
            admin_password = os.getenv('ADMIN_INITIAL_PASSWORD', 'admin123')
            admin = User(username='admin', role='admin')
            admin.set_password(admin_password)
            db.session.add(admin)
            db.session.commit()
            if admin_password == 'admin123':
                print("默认管理员账号已创建: admin / admin123")
                print("⚠️  强烈建议登录后立即修改默认密码，或在 .env 中配置 ADMIN_INITIAL_PASSWORD")
            else:
                print("默认管理员账号已创建: admin（密码来自环境变量 ADMIN_INITIAL_PASSWORD）")
        else:
            print("管理员账号已存在")
            
    except Exception as e:
        print(f"初始化管理员账号失败: {e}")
        db.session.rollback()

# 在应用上下文中初始化服务
with app.app_context():
    init_services()
    init_default_admin()

@app.template_filter('format_suggestion')
def format_suggestion(text):
    """格式化建议文本，每个要点单独一段，并高亮标题"""
    import re
    if not text:
        return text
    
    # 清理文本
    text = re.sub(r'\*+', '', text)
    text = re.sub(r'#+', '', text)
    text = re.sub(r'---+', '', text)
    text = text.strip()
    
    # 按病害分割文本
    disease_map = {}
    
    # 定义病害名称的正则表达式，更准确地匹配病害名称
    # 只匹配以"小麦"开头，中间是病害名称，最后以"病"结尾的字符串
    # 避免将"小麦杨花期是最易感病"这样的句子误识别为病害名称
    disease_pattern = r'(小麦(?:白粉|赤霉|条锈|纹枯|全蚀|叶锈|秆锈|黑穗|病毒|黄矮|丛矮|根腐|颖枯|叶枯)病)'
    
    # 分割文本为病害段落
    disease_matches = list(re.finditer(disease_pattern, text))
    disease_positions = [(match.start(), match.group(1)) for match in disease_matches]
    
    # 定义要点类型和关键词
    point_types = [
        {'title': '识别要点', 'keywords': ['识别要点', '症状', '表现', '特征', '病状', '病变']},
        {'title': '发病条件', 'keywords': ['发病条件', '易发病', '湿度', '温度', '气候', '环境', '条件']},
        {'title': '防治措施', 'keywords': ['防治措施', '防治', '喷施', '选用', '合理', '治疗', '预防', '措施']},
        {'title': '注意事项', 'keywords': ['注意事项', '注意', '避免', '需', '禁忌', '事项']}
    ]
    
    # 如果找到了病害信息
    if disease_positions:
        # 处理每个病害
        for i, (pos, disease_name) in enumerate(disease_positions):
            # 找到下一个病害的开始位置
            if i < len(disease_positions) - 1:
                next_pos = disease_positions[i+1][0]
                content = text[pos:next_pos].strip()
            else:
                content = text[pos:].strip()
            
            # 提取真正的内容（去除病害名称）
            if content.startswith(disease_name):
                real_content = content[len(disease_name):].strip()
            else:
                real_content = content
            
            # 如果有内容
            if real_content:
                # 分割内容为句子，使用更全面的分隔符
                sentences = re.split(r'[。；;！!？?]', real_content)
                
                # 为每个句子找到合适的要点类型
                for sentence in sentences:
                    sentence = sentence.strip()
                    if not sentence:
                        continue
                    
                    # 为句子找到最合适的要点类型
                    best_match = None
                    max_score = 0
                    
                    for point_type in point_types:
                        score = 0
                        for keyword in point_type['keywords']:
                            if keyword in sentence:
                                score += 1
                        
                        if score > max_score:
                            max_score = score
                            best_match = point_type
                    
                    # 初始化病害信息
                    if disease_name not in disease_map:
                        disease_map[disease_name] = {
                            '识别要点': '',
                            '发病条件': '',
                            '防治措施': '',
                            '注意事项': '',
                            '其他信息': ''
                        }
                    
                    # 如果找到匹配的要点类型
                    if best_match:
                        # 检查内容是否已存在，避免重复
                        existing_content = disease_map[disease_name][best_match['title']]
                        if not existing_content:
                            disease_map[disease_name][best_match['title']] = sentence
                        elif sentence not in existing_content:
                            # 进一步检查是否是重复的要点内容
                            # 例如"发病条件：适宜温度为15-20℃"和"适宜温度为15-20℃"视为重复
                            is_duplicate = False
                            if sentence in existing_content:
                                is_duplicate = True
                            elif best_match['title'] in sentence and existing_content:
                                # 如果句子包含要点标题，且已有内容，可能是重复
                                is_duplicate = True
                            
                            if not is_duplicate:
                                disease_map[disease_name][best_match['title']] += '。' + sentence
                    else:
                        # 如果没有找到匹配的要点类型，添加到其他信息
                        existing_content = disease_map[disease_name]['其他信息']
                        if not existing_content:
                            disease_map[disease_name]['其他信息'] = sentence
                        elif sentence not in existing_content:
                            disease_map[disease_name]['其他信息'] += '。' + sentence
    else:
        # 如果没有找到病害信息，尝试按要点类型分割
        # 初始化默认病害
        disease_map['病害防治建议'] = {
            '识别要点': '',
            '发病条件': '',
            '防治措施': '',
            '注意事项': '',
            '其他信息': ''
        }
        
        # 分割内容为句子
        sentences = re.split(r'[。；;！!？?]', text)
        
        for sentence in sentences:
            sentence = sentence.strip()
            if not sentence:
                continue
            
            # 为句子找到最合适的要点类型
            best_match = None
            max_score = 0
            
            for point_type in point_types:
                score = 0
                for keyword in point_type['keywords']:
                    if keyword in sentence:
                        score += 1
                
                if score > max_score:
                    max_score = score
                    best_match = point_type
            
            # 如果找到匹配的要点类型
            if best_match:
                # 检查内容是否已存在，避免重复
                existing_content = disease_map['病害防治建议'][best_match['title']]
                if not existing_content:
                    disease_map['病害防治建议'][best_match['title']] = sentence
                elif sentence not in existing_content:
                    # 进一步检查是否是重复的要点内容
                    is_duplicate = False
                    if sentence in existing_content:
                        is_duplicate = True
                    elif best_match['title'] in sentence and existing_content:
                        # 如果句子包含要点标题，且已有内容，可能是重复
                        is_duplicate = True
                    
                    if not is_duplicate:
                        disease_map['病害防治建议'][best_match['title']] += '。' + sentence
            else:
                # 如果没有找到匹配的要点类型，添加到其他信息
                existing_content = disease_map['病害防治建议']['其他信息']
                if not existing_content:
                    disease_map['病害防治建议']['其他信息'] = sentence
                elif sentence not in existing_content:
                    disease_map['病害防治建议']['其他信息'] += '。' + sentence
    
    # 生成HTML（对所有动态文本进行HTML转义，防止XSS）
    disease_items = []
    for disease_name, points in disease_map.items():
        disease_html = f'<div class="disease-item">'
        disease_html += f'<div class="disease-name"><i class="fas fa-leaf"></i>{escape(disease_name)}</div>'
        
        # 按固定顺序显示要点
        display_order = ['识别要点', '发病条件', '防治措施', '注意事项', '其他信息']
        has_content = False
        
        for title in display_order:
            content = points.get(title, '')
            # 进一步清理内容，移除重复的要点标题
            content = re.sub(rf'{title}：?', '', content)
            content = re.sub(rf'{title}：?', '', content)
            # 删除识别要点和其他信息中的"】"和"【"符号
            if title == '识别要点' or title == '其他信息':
                content = content.replace('】', '')
                content = content.replace('【', '')
            content = content.strip()
            
            # 移除重复的句子
            sentences = content.split('。')
            unique_sentences = []
            seen = set()
            
            # 针对防治措施进行特殊处理，整合重复的农业防治、化学防治等
            if title == '防治措施':
                # 分类防治措施
                control_types = {}
                # 定义固定的防治类型顺序
                control_order = ['农业防治', '化学防治', '生物防治']
                
                for sent in sentences:
                    sent = sent.strip()
                    if not sent:
                        continue
                    
                    # 清理句子中的编号
                    sent = re.sub(r'^\d+\.\s*', '', sent)
                    
                    # 识别防治类型
                    if '农业防治' in sent:
                        if '农业防治' not in control_types:
                            control_types['农业防治'] = []
                        # 提取具体内容
                        content_part = sent.replace('农业防治：', '').replace('农业防治', '').strip()
                        # 再次清理编号
                        content_part = re.sub(r'^\d+\.\s*', '', content_part)
                        if content_part:
                            control_types['农业防治'].append(content_part)
                    elif '化学防治' in sent:
                        if '化学防治' not in control_types:
                            control_types['化学防治'] = []
                        # 提取具体内容
                        content_part = sent.replace('化学防治：', '').replace('化学防治', '').strip()
                        # 再次清理编号
                        content_part = re.sub(r'^\d+\.\s*', '', content_part)
                        if content_part:
                            control_types['化学防治'].append(content_part)
                    elif '生物防治' in sent:
                        if '生物防治' not in control_types:
                            control_types['生物防治'] = []
                        # 提取具体内容
                        content_part = sent.replace('生物防治：', '').replace('生物防治', '').strip()
                        # 再次清理编号
                        content_part = re.sub(r'^\d+\.\s*', '', content_part)
                        if content_part:
                            control_types['生物防治'].append(content_part)
                    else:
                        # 其他防治措施
                        if sent not in seen:
                            seen.add(sent)
                            unique_sentences.append(sent)
                
                # 按固定顺序生成整合后的防治措施，使用统一编号
                all_control_items = []
                for control_type in control_order:
                    if control_type in control_types and control_types[control_type]:
                        # 去重
                        unique_items = []
                        item_seen = set()
                        for item in control_types[control_type]:
                            if item not in item_seen:
                                item_seen.add(item)
                                unique_items.append(item)
                        
                        # 添加到总列表
                        for item in unique_items:
                            all_control_items.append(f"{control_type}：{item}")
                
                # 为所有防治措施生成统一编号
                if all_control_items:
                    numbered_items = [f"{i+1}. {item}" for i, item in enumerate(all_control_items)]
                    unique_sentences = numbered_items
            else:
                # 其他要点的常规处理
                for sent in sentences:
                    sent = sent.strip()
                    if not sent:
                        continue
                    
                    # 清理句子中的编号
                    sent = re.sub(r'^\d+\.\s*', '', sent)
                    
                    if sent not in seen:
                        seen.add(sent)
                        unique_sentences.append(sent)
                
                # 为其他信息添加编号（如果有内容）
                if title == '其他信息' and unique_sentences:
                    numbered_items = [f"{i+1}. {item}" for i, item in enumerate(unique_sentences)]
                    unique_sentences = numbered_items
            
            cleaned_content = '。'.join(unique_sentences)
            
            # 如果内容为空，显示"无"
            if not cleaned_content:
                cleaned_content = '无'
            
            has_content = True
            disease_html += f'<div class="suggestion-point">'
            disease_html += f'<div class="suggestion-point-title">{escape(title)}</div>'
            disease_html += f'<div class="suggestion-point-content"><p>{escape(cleaned_content)}</p></div>'
            disease_html += '</div>'
        
        if not has_content:
            # 如果没有提取到要点，直接显示原始内容
            disease_html += f'<div class="suggestion-point">'
            disease_html += f'<div class="suggestion-point-title">详细信息</div>'
            disease_html += f'<div class="suggestion-point-content"><p>{escape(text)}</p></div>'
            disease_html += '</div>'
        
        disease_html += '</div>'
        disease_items.append(disease_html)
    
    return Markup('\n'.join(disease_items))
