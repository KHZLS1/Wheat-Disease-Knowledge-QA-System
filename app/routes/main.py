from flask import Blueprint, render_template, request, redirect, url_for, flash, session, jsonify
from werkzeug.utils import secure_filename
import os
import shutil
from app.utils.file_handler import parse_csv, parse_excel, parse_json, save_triples
from app.utils.crawler import crawl_wheat_disease_knowledge
from app.utils.llm_evaluator import LLMEvaluator
from app.utils.metrics import calculate_precision, calculate_recall
from app.utils.auth import login_required, api_login_required, api_admin_required, validate_request_csrf
from app.utils.llm_config import get_public_llm_config, save_llm_config, test_llm_connection
from app.utils.smart_cache import llm_cache
from app.models import Triple, Disease, Evaluation
from app import db
import uuid
from sqlalchemy.orm import selectinload

ALLOWED_EXTENSIONS = {'.csv', '.xlsx', '.xls', '.txt', '.json', '.jpg', '.jpeg', '.png'}

main = Blueprint('main', __name__)

UPLOAD_FOLDER = 'uploads'
if not os.path.exists(UPLOAD_FOLDER):
    os.makedirs(UPLOAD_FOLDER)

STATIC_UPLOAD_FOLDER = 'static/uploads'
if not os.path.exists(STATIC_UPLOAD_FOLDER):
    os.makedirs(STATIC_UPLOAD_FOLDER)

RESULTS_PER_PAGE = 20

def parse_image_with_text(file_path):
    """解析图片并返回三元组和提取的文本"""
    from app.utils.image_processor import ImageProcessor
    processor = ImageProcessor()
    text = processor.extract_text_from_image(file_path)
    triples = processor.extract_triples_from_text(text)
    return triples, text

def generate_disease_suggestion_for_batch(batch_id, triples):
    """为批次生成病害防治建议"""
    evaluator = LLMEvaluator()
    disease_names = list(set([t['head_entity'] for t in triples if 'head_entity' in t]))
    disease_suggestion = evaluator.generate_disease_suggestion(disease_names, "")
    
    # 由于我们不再使用ImageAnalysis模型，直接返回病害防治建议
    return disease_suggestion


def _serialize_knowledges(triples, duplicate_ids=None):
    """将三元组与评估结果序列化为模板所需结构。"""
    duplicate_ids = duplicate_ids or set()
    return [
        {
            'id': t.id,
            'head_entity': t.head_entity,
            'relation': t.relation,
            'tail_entity': t.tail_entity,
            'source': t.source,
            'evaluation_results': [
                {
                    'rationality': e.rationality,
                    'completeness': e.completeness,
                    'logical_consistency': e.logical_consistency,
                    'overall_quality': e.overall_quality,
                    'sp_score': e.sp_score,
                    'fa_score': e.fa_score,
                    'lc_score': e.lc_score,
                    't_score': e.t_score,
                    'total_score': e.total_score,
                    'confidence': e.confidence,
                    'explanation': e.explanation
                }
                for e in t.evaluations
            ],
            'is_duplicate': t.id in duplicate_ids
        }
        for t in triples
    ]


def _paginate_list(items, page, per_page=RESULTS_PER_PAGE):
    total_items = len(items)
    total_pages = (total_items + per_page - 1) // per_page if total_items else 0
    start = (page - 1) * per_page
    end = start + per_page
    return items[start:end], total_items, total_pages


def _render_results_page(triples, batch_id, image_analysis, duplicate_ids=None, page=1):
    paginated_triples, total_items, total_pages = _paginate_list(triples, page)
    return render_template(
        'results.html',
        knowledges=_serialize_knowledges(paginated_triples, duplicate_ids),
        batch_id=batch_id,
        image_analysis=image_analysis,
        page=page,
        per_page=RESULTS_PER_PAGE,
        total_pages=total_pages,
        total_items=total_items
    )


def _fetch_batch_triples(batch_triples):
    """按本次入库ID精确回查，避免按来源查询导致串批。"""
    batch_ids = [t.id for t in batch_triples]
    if not batch_ids:
        return []
    return (
        Triple.query.options(selectinload(Triple.evaluations))
        .filter(Triple.id.in_(batch_ids))
        .order_by(Triple.id.asc())
        .all()
    )


def _build_default_evaluation():
    return {
        '合理性': 0.5,
        '完整性': 0.5,
        '逻辑一致性': 0.5,
        '总体质量': 0.5,
        '解释': '评估失败'
    }


def _save_evaluations_for_triples(triples, evaluations):
    """批量写入评估结果（同时保存 SFLT 四维分值与兼容旧字段）。"""
    for i, triple in enumerate(triples):
        evaluation = evaluations[i] if i < len(evaluations) else _build_default_evaluation()
        sp_score = float(evaluation.get('语义合理性', 0.0) or 0.0)
        fa_score = float(evaluation.get('事实准确性', 0.0) or 0.0)
        lc_score = float(evaluation.get('逻辑一致性', 0.0) or 0.0)
        t_score = float(evaluation.get('时效性', 0.0) or 0.0)
        total_score = float(evaluation.get('综合评分', evaluation.get('总体质量', 0.0)) or 0.0)
        confidence = float(evaluation.get('置信度', 0.0) or 0.0)
        eval_result = Evaluation(
            triple_id=triple.id,
            sp_score=sp_score,
            fa_score=fa_score,
            lc_score=lc_score,
            t_score=t_score,
            total_score=total_score,
            confidence=confidence,
            rationality=evaluation.get('合理性', sp_score),
            completeness=evaluation.get('完整性', fa_score),
            logical_consistency=evaluation.get('逻辑一致性', lc_score),
            overall_quality=evaluation.get('总体质量', total_score),
            explanation=evaluation.get('解释', '')
        )
        db.session.add(eval_result)


def _finalize_batch_result(batch_id, all_triples, duplicate_triples, message_prefix, image_analysis):
    """提交事务、刷新统计并统一渲染批次结果。"""
    db.session.commit()

    from app.utils.data_access import DataAccess
    DataAccess.update_audit_count()
    DataAccess.update_total_triples()

    updated_triples = _fetch_batch_triples(all_triples)
    updated_duplicate_ids = {t.id for t in duplicate_triples}
    session['current_batch_ids'] = [t.id for t in updated_triples]

    flash(f'{message_prefix} {len(all_triples)} 条知识（其中 {len(duplicate_triples)} 条重复）')
    page = request.args.get('page', 1, type=int)
    return _render_results_page(
        updated_triples,
        batch_id,
        image_analysis,
        duplicate_ids=updated_duplicate_ids,
        page=page
    )


def _handle_manual_triple_input(batch_id):
    head_entity = request.form['head_entity']
    relation = request.form['relation']
    tail_entity = request.form['tail_entity']
    reference_text = request.form.get('reference_text', '')

    print(f"收到手动输入三元组：头实体={head_entity}, 关系={relation}, 尾实体={tail_entity}")
    if reference_text:
        print(f"收到原文本参考信息（长度：{len(reference_text)}字符）")

    if not (head_entity and relation and tail_entity):
        flash('添加失败')
        return redirect(url_for('main.index'))

    triples = [{
        'head_entity': head_entity,
        'relation': relation,
        'tail_entity': tail_entity
    }]
    print(f"创建三元组对象：{triples}")

    batch_id_str, saved_triples, duplicate_triples = save_triples(triples, source='manual')
    all_triples = saved_triples + duplicate_triples
    print(f"保存三元组结果：{len(all_triples)} 条成功")

    if not (batch_id_str and all_triples):
        flash('添加失败')
        return redirect(url_for('main.index'))

    evaluator = LLMEvaluator()
    triples_for_eval = [{'head_entity': t.head_entity, 'relation': t.relation, 'tail_entity': t.tail_entity} for t in all_triples]
    if reference_text:
        evaluations = evaluator.batch_evaluate_with_context(triples_for_eval, reference_text)
    else:
        evaluations = evaluator.batch_evaluate(triples_for_eval)

    _save_evaluations_for_triples(all_triples, evaluations)

    disease_suggestion = generate_disease_suggestion_for_batch(batch_id, triples)
    print("数据库提交成功")
    return _finalize_batch_result(
        batch_id,
        all_triples,
        duplicate_triples,
        '成功添加并评估',
        {'disease_suggestion': disease_suggestion}
    )


def _handle_crawl_input(batch_id):
    crawl_url = request.form.get('crawl_url', '').strip()
    crawl_file = request.files.get('crawl_file')

    print(f"爬取链接：{crawl_url}")
    print(f"爬取文件：{crawl_file.filename if crawl_file else '无'}")

    if not crawl_url and not (crawl_file and crawl_file.filename):
        flash('请输入需要爬取的链接或上传文件')
        return redirect(url_for('main.index'))

    if crawl_url:
        from app.utils.crawler import WheatDiseaseCrawler
        ok_url, err_url = WheatDiseaseCrawler.validate_public_url(crawl_url)
        if not ok_url:
            flash(f'链接校验未通过：{err_url}', 'danger')
            return redirect(url_for('main.index'))

    triples = crawl_wheat_disease_knowledge(url=crawl_url, file=crawl_file)
    batch_id_str, saved_triples, duplicate_triples = save_triples(triples, source='crawler')
    all_triples = saved_triples + duplicate_triples
    if not (batch_id_str and all_triples):
        flash('爬取失败')
        return redirect(url_for('main.index'))

    evaluator = LLMEvaluator()
    triples_for_eval = [{'head_entity': t.head_entity, 'relation': t.relation, 'tail_entity': t.tail_entity} for t in all_triples]
    evaluations = evaluator.batch_evaluate(triples_for_eval)
    _save_evaluations_for_triples(all_triples, evaluations)

    disease_suggestion = generate_disease_suggestion_for_batch(batch_id, triples)
    return _finalize_batch_result(
        batch_id,
        all_triples,
        duplicate_triples,
        '成功爬取并评估',
        {'disease_suggestion': disease_suggestion}
    )


def _handle_file_upload(batch_id, file_type, delimiter, reference_text):
    if 'file' not in request.files:
        flash('请选择要上传的文件')
        return redirect(url_for('main.index'))

    file = request.files['file']
    if not file.filename:
        flash('请选择要上传的文件')
        return redirect(url_for('main.index'))

    original_name = os.path.basename((file.filename or '').replace('\\', '/'))
    stem, ext = os.path.splitext(original_name)
    ext = ext.lower()
    if ext not in ALLOWED_EXTENSIONS:
        flash('不支持的文件格式')
        return redirect(url_for('main.index'))

    safe_stem = secure_filename(stem) or 'upload'
    unique_filename = f"{batch_id}_{safe_stem}{ext}"
    print(f"收到文件：{original_name}")
    file_path = os.path.join(UPLOAD_FOLDER, unique_filename)
    file.save(file_path)
    print(f"文件已保存到：{file_path}")

    is_image = False
    extracted_text = ""
    triples = []

    if file_type == 'csv' or (file_type == 'auto' and ext == '.csv'):
        print("解析CSV文件")
        triples = parse_csv(file_path, delimiter=delimiter)
    elif file_type == 'excel' or (file_type == 'auto' and ext in ('.xlsx', '.xls')):
        print("解析Excel文件")
        triples = parse_excel(file_path)
    elif file_type == 'txt' or (file_type == 'auto' and ext == '.txt'):
        print("解析TXT文件")
        from app.utils.file_handler import parse_txt
        triples = parse_txt(file_path, delimiter=delimiter)
    elif file_type == 'json' or (file_type == 'auto' and ext == '.json'):
        print("解析JSON文件")
        triples = parse_json(file_path)
    elif file_type == 'image' or (file_type == 'auto' and ext in ('.jpg', '.jpeg', '.png')):
        print("解析图片文件")
        is_image = True
        static_image_path = os.path.join(STATIC_UPLOAD_FOLDER, unique_filename)
        shutil.copy(file_path, static_image_path)
        print(f"图片已复制到静态目录：{static_image_path}")
        triples, extracted_text = parse_image_with_text(file_path)
        print(f"提取的文本：{extracted_text}")
        print(f"解析到的三元组：{triples}")
    else:
        flash('不支持的文件格式')
        return redirect(url_for('main.index'))

    if is_image and not triples:
        evaluator = LLMEvaluator()
        disease_suggestion = evaluator.generate_disease_suggestion([], extracted_text)
        flash('图片已上传，但未识别到有效的三元组格式' if extracted_text else '图片已上传，但 OCR 未识别出文本（请检查 Tesseract-OCR 配置）')
        return _render_results_page(
            [],
            batch_id,
            {
                'original_image_path': f"uploads/{unique_filename}",
                'extracted_text': extracted_text,
                'disease_suggestion': disease_suggestion
            },
            page=1
        )

    if not triples:
        flash('未从文件中提取到有效数据，请检查文件格式')
        return redirect(url_for('main.index'))

    batch_id_str, saved_triples, duplicate_triples = save_triples(triples, source='file')
    all_triples = saved_triples + duplicate_triples
    if not (batch_id_str and all_triples):
        flash('保存数据失败')
        return redirect(url_for('main.index'))

    evaluator = LLMEvaluator()
    triples_for_eval = [{'head_entity': t.head_entity, 'relation': t.relation, 'tail_entity': t.tail_entity} for t in all_triples]
    context_text = reference_text if is_image else reference_text
    if is_image and not context_text:
        context_text = extracted_text

    if context_text:
        evaluations = evaluator.batch_evaluate_with_context(triples_for_eval, context_text)
    else:
        evaluations = evaluator.batch_evaluate(triples_for_eval)
    _save_evaluations_for_triples(all_triples, evaluations)

    if is_image:
        disease_names = list(set([t['head_entity'] for t in triples if 'head_entity' in t]))
        disease_suggestion = evaluator.generate_disease_suggestion(disease_names, extracted_text)
    else:
        disease_suggestion = generate_disease_suggestion_for_batch(batch_id, triples)

    image_analysis = {'disease_suggestion': disease_suggestion}
    if is_image:
        image_analysis.update({
            'original_image_path': f"uploads/{unique_filename}",
            'extracted_text': extracted_text
        })
    return _finalize_batch_result(
        batch_id,
        all_triples,
        duplicate_triples,
        '成功上传并评估',
        image_analysis
    )

@main.route('/')
@login_required
def index():
    """首页"""
    from app.utils.data_access import DataAccess
    from app.models import Disease
    stats = DataAccess.get_system_stats()
    disease_count = Disease.query.count()
    diseases = Disease.query.all()
    return render_template('index.html', stats=stats, disease_count=disease_count, diseases=diseases)

@main.route('/upload', methods=['GET', 'POST'])
@login_required
def upload():
    """处理文件上传和分页"""
    try:
        # 如果是GET请求，处理分页
        if request.method == 'GET':
            page = request.args.get('page', 1, type=int)
            
            # 获取当前批次的三元组ID
            current_batch_ids = session.get('current_batch_ids', [])
            
            if current_batch_ids:
                # 获取当前批次的三元组
                all_triples = (
                    Triple.query.options(selectinload(Triple.evaluations))
                    .filter(Triple.id.in_(current_batch_ids))
                    .order_by(Triple.id.asc())
                    .all()
                )
                
                # 生成病害防治建议
                evaluator = LLMEvaluator()
                disease_names = list(set([t.head_entity for t in all_triples]))
                disease_suggestion = evaluator.generate_disease_suggestion(disease_names, "")
                
                return _render_results_page(
                    all_triples,
                    str(uuid.uuid4()),
                    {'disease_suggestion': disease_suggestion},
                    page=page
                )
            else:
                # 如果没有当前批次，重定向到首页
                flash('没有找到当前批次的评估结果')
                return redirect(url_for('main.index'))
        
        # 下面处理POST请求，校验 CSRF Token
        if not validate_request_csrf():
            flash('表单安全校验失败，请刷新页面后重试', 'danger')
            return redirect(url_for('main.index'))

        batch_id = str(uuid.uuid4())
        
        # 获取表单参数
        dataset_name = request.form.get('dataset_name', '')
        file_type = request.form.get('file_type', 'auto')
        delimiter = request.form.get('delimiter', ',')
        
        # 获取原文本参考信息（文件上传时）
        reference_text_file_upload = request.form.get('reference_text', '')
        
        print(f"数据集名称：{dataset_name}")
        print(f"文件类型：{file_type}")
        print(f"分隔符：{delimiter}")
        if reference_text_file_upload:
            print(f"收到原文本参考信息（长度：{len(reference_text_file_upload)}字符）")
        
        if 'file' in request.files:
            return _handle_file_upload(batch_id, file_type, delimiter, reference_text_file_upload)
        
        elif 'head_entity' in request.form and 'relation' in request.form and 'tail_entity' in request.form:
            return _handle_manual_triple_input(batch_id)
        
        elif 'crawl' in request.form:
            return _handle_crawl_input(batch_id)
        
        # 如果没有任何匹配的条件，返回首页
        return redirect(url_for('main.index'))
    
    except Exception as e:
        print(f"上传处理失败：{e}")
        import traceback
        traceback.print_exc()
        flash(f'处理失败：{str(e)}')
        return redirect(url_for('main.index'))

@main.route('/api/evaluate', methods=['POST'])
@api_login_required
def evaluate_api():
    """单条三元组评估 API 接口"""
    data = request.get_json(silent=True) or {}
    head_entity = (data.get('head_entity') or '').strip()
    relation = (data.get('relation') or '').strip()
    tail_entity = (data.get('tail_entity') or '').strip()
    reference_text = (data.get('reference_text') or '').strip() or None

    if not (head_entity and relation and tail_entity):
        return jsonify({
            'success': False,
            'error': '缺少必填字段：head_entity、relation、tail_entity'
        }), 400

    evaluator = LLMEvaluator()
    evaluation = evaluator.evaluate_triple(
        head_entity,
        relation,
        tail_entity,
        reference_text=reference_text
    )
    return jsonify({
        'success': True,
        'status': 'success',
        'triple': {
            'head_entity': head_entity,
            'relation': relation,
            'tail_entity': tail_entity,
        },
        'evaluation': evaluation
    })


@main.route('/api/llm-config', methods=['GET'])
@api_login_required
def get_llm_config_api():
    """获取当前 AI 大模型脱敏配置及常见厂商预设列表。"""
    return jsonify({
        'success': True,
        'config': get_public_llm_config()
    })


@main.route('/api/llm-config', methods=['POST'])
@api_admin_required
def update_llm_config_api():
    """保存 AI 大模型配置并立即生效（仅管理员）。"""
    if not validate_request_csrf():
        return jsonify({'success': False, 'error': '安全校验失败，请刷新页面后重试'}), 403

    payload = request.get_json(silent=True) or {}
    ok, msg, public_cfg = save_llm_config(payload)
    if ok:
        try:
            llm_cache.clear()
        except Exception:
            pass
        return jsonify({
            'success': True,
            'message': msg,
            'config': public_cfg
        })
    return jsonify({
        'success': False,
        'error': msg,
        'config': public_cfg
    }), 400


@main.route('/api/llm-config/test', methods=['POST'])
@api_admin_required
def test_llm_config_api():
    """测试大模型接口连通性（仅管理员）。"""
    if not validate_request_csrf():
        return jsonify({'success': False, 'error': '安全校验失败，请刷新页面后重试'}), 403

    payload = request.get_json(silent=True) or {}
    result = test_llm_connection(payload)
    return jsonify(result), (200 if result.get('success') else 400)


@main.route('/api/dashboard-analytics', methods=['GET'])
@api_login_required
def get_dashboard_analytics():
    """工作台真实统计分析接口：趋势（支持活跃期/近7日）、SFLT 均值雷达、质量等级分布。"""
    try:
        from datetime import datetime, timedelta
        from sqlalchemy import func

        mode = request.args.get('mode', 'recent_active').strip()
        if mode not in ('recent_active', 'last_7_days'):
            mode = 'recent_active'

        # 1. 趋势数据
        daily_evaluations = db.session.query(
            func.date(Evaluation.created_at).label('d'),
            func.count(Evaluation.id).label('cnt')
        ).group_by(func.date(Evaluation.created_at)).all()

        daily_triples = db.session.query(
            func.date(Triple.created_at).label('d'),
            func.count(Triple.id).label('cnt')
        ).group_by(func.date(Triple.created_at)).all()

        eval_map = {str(r.d): int(r.cnt) for r in daily_evaluations if r.d}
        triple_map = {str(r.d): int(r.cnt) for r in daily_triples if r.d}

        dates = []
        triple_counts = []
        evaluation_counts = []
        today = datetime.now().date()

        if mode == 'recent_active':
            active_dates = sorted(set(eval_map.keys()) | set(triple_map.keys()))
            if active_dates:
                selected_dates = active_dates[-7:]
                for ds in selected_dates:
                    try:
                        dt = datetime.strptime(ds, '%Y-%m-%d').date()
                        label = f"{dt.month}/{dt.day}" if dt.year == today.year else f"{dt.year}/{dt.month}/{dt.day}"
                    except ValueError:
                        label = ds
                    dates.append(label)
                    triple_counts.append(triple_map.get(ds, 0))
                    evaluation_counts.append(eval_map.get(ds, 0))
            else:
                mode = 'last_7_days'

        if mode == 'last_7_days' and not dates:
            seven_days_ago = today - timedelta(days=6)
            for i in range(7):
                d = seven_days_ago + timedelta(days=i)
                ds = d.strftime('%Y-%m-%d')
                dates.append(f"{d.month}/{d.day}")
                triple_counts.append(triple_map.get(ds, 0))
                evaluation_counts.append(eval_map.get(ds, 0))

        # 2. SFLT 四维平均分与质量等级分布（全量真实数据）
        all_evals = Evaluation.query.all()
        total_evals = len(all_evals)
        sp_vals, fa_vals, lc_vals, t_vals = [], [], [], []
        dist = {'优秀': 0, '良好': 0, '一般': 0, '较差': 0}

        for e in all_evals:
            sp = float(e.sp_score) if (e.sp_score is not None and e.sp_score > 0) else float(e.rationality or 0.0)
            fa = float(e.fa_score) if (e.fa_score is not None and e.fa_score > 0) else float(e.completeness or 0.0)
            lc = float(e.lc_score) if (e.lc_score is not None and e.lc_score > 0) else float(e.logical_consistency or 0.0)
            t = float(e.t_score) if (e.t_score is not None and e.t_score > 0) else float(e.overall_quality or 0.0)
            sp_vals.append(sp)
            fa_vals.append(fa)
            lc_vals.append(lc)
            t_vals.append(t)

            score = float(e.total_score) if (e.total_score is not None and e.total_score > 0) else float(e.overall_quality or 0.0)
            if score >= 0.8:
                dist['优秀'] += 1
            elif score >= 0.6:
                dist['良好'] += 1
            elif score >= 0.4:
                dist['一般'] += 1
            else:
                dist['较差'] += 1

        def _avg(vals):
            return round(sum(vals) / len(vals), 3) if vals else 0.0

        return jsonify({
            'success': True,
            'mode': mode,
            'total_evaluations': total_evals,
            'dates': dates,
            'triple_counts': triple_counts,
            'evaluation_counts': evaluation_counts,
            'radar': {
                'sp': _avg(sp_vals),
                'fa': _avg(fa_vals),
                'lc': _avg(lc_vals),
                't': _avg(t_vals),
            },
            'distribution': [
                {'name': '优秀', 'value': dist['优秀']},
                {'name': '良好', 'value': dist['良好']},
                {'name': '一般', 'value': dist['一般']},
                {'name': '较差', 'value': dist['较差']},
            ]
        })
    except Exception as e:
        print(f"获取工作台分析数据失败：{e}")
        return jsonify({
            'success': False,
            'error': str(e),
            'dates': [],
            'triple_counts': [],
            'evaluation_counts': [],
            'radar': {'sp': 0.0, 'fa': 0.0, 'lc': 0.0, 't': 0.0},
            'distribution': []
        }), 500

@main.route('/api/results/<batch_id>')
@api_login_required
def get_results(batch_id):
    """获取评估结果数据，优先按当前会话批次过滤，避免串批。"""
    try:
        print(f"API请求：/api/results/{batch_id}")
        current_batch_ids = session.get('current_batch_ids') or []
        if current_batch_ids:
            triples = Triple.query.filter(Triple.id.in_(current_batch_ids)).order_by(Triple.id.asc()).all()
            evaluations = Evaluation.query.filter(Evaluation.triple_id.in_(current_batch_ids)).order_by(Evaluation.id.asc()).all()
            scope = 'current_batch'
        else:
            triples = Triple.query.all()
            evaluations = Evaluation.query.all()
            scope = 'all'
        
        print(f"数据库查询结果：{len(triples)} 条三元组，{len(evaluations)} 条评估记录")
        
        # 计算精确率和召回率
        # 将总体质量低于0.4的视为错误三元组（模型判定）
        threshold = 0.4
        
        # 计算TP, FP, FN
        # 假设：我们将模型的评估结果作为判断依据
        # 模型判定为错误的三元组：overall_quality < threshold
        # 模型判定为正确的三元组：overall_quality >= threshold
        
        # 由于我们没有真实标签，这里采用一种合理的近似方法：
        # 1. 对于模型判定为错误的三元组，假设其中一部分是真正的错误（TP）
        # 2. 另一部分是误判（FP）
        # 3. 对于模型判定为正确的三元组，假设其中可能有漏判的错误（FN）
        
        # 基于评估分数的分布来计算
        total_evaluations = len(evaluations)
        if total_evaluations == 0:
            precision = 0.0
            recall = 0.0
        else:
            model_predicted_errors = len([e for e in evaluations if e.overall_quality < threshold])
            model_predicted_correct = total_evaluations - model_predicted_errors
            
            # 计算TP, FP, FN
            # 这里我们使用评估分数的分布来估计
            # 分数越低，越可能是真正的错误
            tp = len([e for e in evaluations if e.overall_quality < threshold and e.overall_quality < 0.3])
            fp = model_predicted_errors - tp
            fn = len([e for e in evaluations if e.overall_quality >= threshold and e.overall_quality < 0.5])
            
            # 计算精确率和召回率
            precision = calculate_precision(tp, fp)
            recall = calculate_recall(tp, fn)
        
        # 构建响应数据
        result_data = {
            'scope': scope,
            'triples': [{
                'head_entity': t.head_entity,
                'relation': t.relation,
                'tail_entity': t.tail_entity
            } for t in triples],
            'metrics': {
                'rationality': [e.rationality for e in evaluations],
                'completeness': [e.completeness for e in evaluations],
                'logical_consistency': [e.logical_consistency for e in evaluations],
                'overall_quality': [e.overall_quality for e in evaluations],
                'sp_score': [e.sp_score for e in evaluations],
                'fa_score': [e.fa_score for e in evaluations],
                'lc_score': [e.lc_score for e in evaluations],
                't_score': [e.t_score for e in evaluations],
                'total_score': [e.total_score for e in evaluations],
                'precision': precision,
                'recall': recall,
                'is_estimated': True
            },
            'error_types': {
                'rationality_error': len([e for e in evaluations if e.rationality < 0.4]),
                'completeness_error': len([e for e in evaluations if e.completeness < 0.4]),
                'logical_consistency_error': len([e for e in evaluations if e.logical_consistency < 0.4]),
                'no_error': len([e for e in evaluations if e.overall_quality >= 0.7])
            }
        }
        
        print(f"构建响应数据：{result_data}")
        return result_data
    except Exception as e:
        print(f"获取结果数据失败：{e}")
        import traceback
        traceback.print_exc()
        return {
            'triples': [],
            'metrics': {
                'rationality': [],
                'completeness': [],
                'logical_consistency': [],
                'overall_quality': [],
                'precision': 0.0,
                'recall': 0.0
            },
            'error_types': {
                'rationality_error': 0,
                'completeness_error': 0,
                'logical_consistency_error': 0,
                'no_error': 0
            }
        }

@main.route('/api/disease/<int:disease_id>')
@api_login_required
def get_disease_detail(disease_id):
    """获取病害详情"""
    try:
        from app.models import Disease, Triple
        disease = Disease.query.get(disease_id)
        if not disease:
            return {'error': '病害不存在'}
        
        # 获取病害相关的三元组
        triples = Triple.query.filter_by(head_entity=disease.name).all()
        
        # 构建响应数据
        disease_detail = {
            'id': disease.id,
            'name': disease.name,
            'description': disease.description or '',
            'triples': [{
                'id': t.id,
                'relation': t.relation,
                'tail_entity': t.tail_entity
            } for t in triples]
        }
        
        return disease_detail
    except Exception as e:
        print(f"获取病害详情失败：{e}")
        import traceback
        traceback.print_exc()
        return {'error': '获取病害详情失败'}


@main.route('/knowledge-graph')
@login_required
def knowledge_graph():
    """知识图谱可视化页面"""
    return render_template('knowledge_graph.html')


@main.route('/api/search-entities')
@api_login_required
def search_entities():
    """搜索实体"""
    try:
        keyword = request.args.get('keyword', '').strip()
        print(f"接收到搜索请求: {keyword}")
        
        # 输入验证
        if not keyword:
            print("搜索关键词为空")
            return {'entities': []}
        
        # 防止SQL注入和XSS，清理输入
        import re
        # 只允许字母、数字、中文和常见标点
        clean_keyword = re.sub(r'[^\w\u4e00-\u9fa5\s,，。！？!?.]', '', keyword)
        if not clean_keyword:
            print("搜索关键词包含无效字符")
            return {'entities': []}
        
        # 限制关键词长度
        if len(clean_keyword) > 100:
            clean_keyword = clean_keyword[:100]
        
        # 首先尝试从Neo4j搜索
        try:
            from app.utils.neo4j_manager import neo4j_manager
            entities = neo4j_manager.search_entities(clean_keyword)
            print(f"Neo4j搜索结果: {len(entities)} 个实体")
            if entities:
                # 清理返回结果
                safe_entities = []
                for entity in entities:
                    safe_entity = {
                        'name': re.sub(r'[^\w\u4e00-\u9fa5\s]', '', entity.get('name', '')),
                        'type': re.sub(r'[^\w]', '', entity.get('type', 'other'))
                    }
                    if safe_entity['name']:
                        safe_entities.append(safe_entity)
                return {'entities': safe_entities[:20]}
        except Exception as e:
            print(f"Neo4j搜索失败，尝试从SQLite搜索：{e}")
        
        # 如果Neo4j搜索失败或无结果，从SQLite数据库搜索
        from app.models import Triple
        all_entities = set()
        triples = Triple.query.limit(1000).all()
        print(f"从SQLite查询到 {len(triples)} 条三元组")
        
        for triple in triples:
            if triple.head_entity:
                all_entities.add(triple.head_entity)
            if triple.tail_entity:
                all_entities.add(triple.tail_entity)
        print(f"提取到 {len(all_entities)} 个唯一实体")
        
        # 过滤匹配的实体
        keyword_lower = clean_keyword.lower()
        matching_entities = []
        for entity in all_entities:
            if entity and keyword_lower in entity.lower():
                # 简单分类实体类型
                entity_type = 'disease' if '病' in entity else 'other'
                # 清理实体名称
                clean_entity = re.sub(r'[^\w\u4e00-\u9fa5\s]', '', entity)
                if clean_entity:
                    matching_entities.append({
                        'name': clean_entity,
                        'type': entity_type
                    })
        
        print(f"找到 {len(matching_entities)} 个匹配的实体")
        # 限制返回数量
        matching_entities = matching_entities[:20]
        print(f"返回前 {len(matching_entities)} 个实体")
        return {'entities': matching_entities}
    except Exception as e:
        print(f"搜索实体失败：{e}")
        import traceback
        traceback.print_exc()
        return {'entities': []}


@main.route('/api/sync-status')
@api_login_required
def get_sync_status():
    """获取数据库同步状态"""
    try:
        from app.utils.sync_service import sync_service
        status = sync_service.get_sync_status()
        return status
    except Exception as e:
        print(f"获取同步状态失败：{e}")
        import traceback
        traceback.print_exc()
        return {
            'sqlite_count': 0,
            'neo4j_count': 0,
            'is_synced': False,
            'error': str(e)
        }


@main.route('/api/sync-databases', methods=['POST'])
@api_admin_required
def sync_databases():
    """手动触发数据库同步"""
    try:
        from app.utils.sync_service import sync_service
        result = sync_service.sync_sqlite_to_neo4j()
        return result
    except Exception as e:
        print(f"同步数据库失败：{e}")
        import traceback
        traceback.print_exc()
        return {
            'success': False,
            'message': f'同步失败: {str(e)}'
        }


@main.route('/api/deduplication-stats')
@api_login_required
def get_deduplication_stats():
    """获取三元组去重统计信息"""
    try:
        from app.utils.deduplication_service import get_deduplication_stats
        stats = get_deduplication_stats()
        return stats
    except Exception as e:
        print(f"获取去重统计信息失败：{e}")
        import traceback
        traceback.print_exc()
        return {
            'total_triples': 0,
            'unique_triples': 0,
            'duplicates_found': 0,
            'duplication_rate': 0,
            'error': str(e)
        }


@main.route('/api/daily-statistics')
@api_login_required
def get_daily_statistics():
    """获取近七天的统计数据（每天评估次数和三元组数量）"""
    try:
        from app.models import Evaluation, Triple
        from datetime import datetime, timedelta
        from sqlalchemy import func, Date
        
        # 计算近7天的日期范围
        today = datetime.now().date()
        seven_days_ago = today - timedelta(days=6)
        
        # 查询每天的评估次数
        daily_evaluations = db.session.query(
            func.date(Evaluation.created_at).label('date'),
            func.count(Evaluation.id).label('count')
        ).filter(
            func.date(Evaluation.created_at) >= seven_days_ago
        ).group_by(
            func.date(Evaluation.created_at)
        ).all()
        
        # 查询每天新增的三元组数量
        daily_triples = db.session.query(
            func.date(Triple.created_at).label('date'),
            func.count(Triple.id).label('count')
        ).filter(
            func.date(Triple.created_at) >= seven_days_ago
        ).group_by(
            func.date(Triple.created_at)
        ).all()
        
        # 转换为字典
        eval_dict = {str(row.date): row.count for row in daily_evaluations}
        triple_dict = {str(row.date): row.count for row in daily_triples}
        
        # 生成近7天的完整数据
        dates = []
        evaluation_counts = []
        triple_counts = []
        
        for i in range(7):
            date = (seven_days_ago + timedelta(days=i))
            date_str = date.strftime('%Y-%m-%d')
            display_date = f"{date.month}/{date.day}"
            
            dates.append(display_date)
            evaluation_counts.append(eval_dict.get(date_str, 0))
            triple_counts.append(triple_dict.get(date_str, 0))
        
        return {
            'success': True,
            'dates': dates,
            'evaluation_counts': evaluation_counts,
            'triple_counts': triple_counts,
            'message': '成功获取近七天统计数据'
        }
        
    except Exception as e:
        print(f"获取每日统计失败：{e}")
        import traceback
        traceback.print_exc()
        return {
            'success': False,
            'error': str(e),
            'dates': [],
            'evaluation_counts': [],
            'triple_counts': []
        }


@main.route('/api/preview-deduplication', methods=['POST'])
@api_login_required
def preview_deduplication():
    """预览去重结果（不实际删除）"""
    try:
        from app.utils.deduplication_service import preview_deduplication
        result = preview_deduplication()
        return result
    except Exception as e:
        print(f"预览去重失败：{e}")
        import traceback
        traceback.print_exc()
        return {
            'success': False,
            'message': f'预览失败: {str(e)}'
        }


@main.route('/api/execute-deduplication', methods=['POST'])
@api_admin_required
def execute_deduplication():
    """执行去重操作"""
    try:
        from app.utils.deduplication_service import execute_deduplication
        result = execute_deduplication()
        return result
    except Exception as e:
        print(f"执行去重失败：{e}")
        import traceback
        traceback.print_exc()
        return {
            'success': False,
            'message': f'执行失败: {str(e)}'
        }


@main.route('/api/knowledge-graph')
@api_login_required
def get_knowledge_graph():
    """获取知识图谱数据"""
    try:
        # 直接从SQLite获取数据
        from collections import defaultdict
        from app.models import Triple
        from app.routes.knowledge_graph_enhanced import build_entity_types_map, classify_entity

        triples = Triple.query.all()
        entity_type_map = build_entity_types_map(triples)
        nodes = set()
        edges = []
        relation_counts = defaultdict(int)

        for triple in triples:
            nodes.add(triple.head_entity)
            nodes.add(triple.tail_entity)
            relation_counts[triple.relation] += 1
            edges.append({
                'source': triple.head_entity,
                'target': triple.tail_entity,
                'relation': triple.relation,
                'confidence': triple.confidence if triple.confidence is not None else 0.5
            })

        # 转换节点为列表（同时提供 type 与 category 兼容前后端）
        node_list = []
        for node in nodes:
            node_type = entity_type_map.get(node) or classify_entity(node)
            node_list.append({
                'id': node,
                'name': node,
                'type': node_type,
                'category': node_type
            })

        relation_types = [
            {'type': rel, 'count': cnt}
            for rel, cnt in sorted(relation_counts.items(), key=lambda x: x[1], reverse=True)
        ]

        return {
            'success': True,
            'nodes': node_list,
            'edges': edges,
            'relation_types': relation_types,
            'stats': {
                'node_count': len(node_list),
                'edge_count': len(edges),
                'relation_types': relation_types
            }
        }
    except Exception as e:
        print(f"获取知识图谱数据失败：{e}")
        import traceback
        traceback.print_exc()
        return {
            'success': False,
            'nodes': [],
            'edges': [],
            'relation_types': [],
            'stats': {'node_count': 0, 'edge_count': 0, 'relation_types': []}
        }


@main.route('/api/entity-details')
@api_login_required
def get_entity_details():
    """获取实体详情"""
    try:
        from flask import request
        entity = request.args.get('entity')
        if not entity:
            return {
                'success': False,
                'relations': []
            }
        
        from app.models import Triple
        from app import db
        
        # 查找与该实体相关的所有三元组
        relations = []
        
        # 作为头实体的三元组
        head_triples = Triple.query.filter_by(head_entity=entity).all()
        for triple in head_triples:
            relations.append({
                'relation': triple.relation,
                'target': triple.tail_entity
            })
        
        # 作为尾实体的三元组
        tail_triples = Triple.query.filter_by(tail_entity=entity).all()
        for triple in tail_triples:
            relations.append({
                'relation': f"被{triple.relation}",
                'target': triple.head_entity
            })
        
        return {
            'success': True,
            'relations': relations
        }
    except Exception as e:
        print(f"获取实体详情失败：{e}")
        import traceback
        traceback.print_exc()
        return {
            'success': False,
            'relations': []
        }


@main.route('/api/batch_evaluate', methods=['POST'])
@api_login_required
def batch_evaluate_api():
    """批量评估API接口
    - 接收上传的CSV文件（每行一条知识）
    - 逐条调用评估函数（可并行）
    - 返回JSON结果列表
    - 将评估记录存入MySQL
    """
    try:
        from flask import request
        from app.utils.evaluation_service import evaluation_service
        
        # 检查是否有文件上传
        if 'file' not in request.files:
            return {
                'success': False,
                'error': '没有上传文件'
            }
        
        file = request.files['file']
        
        if file.filename == '':
            return {
                'success': False,
                'error': '文件名为空'
            }
        
        # 检查文件类型
        if not file.filename.endswith('.csv'):
            return {
                'success': False,
                'error': '只支持CSV文件'
            }
        
        # 获取并行参数（限制范围防止资源耗尽）
        parallel = request.form.get('parallel', 'true').lower() == 'true'
        try:
            max_workers = max(1, min(10, int(request.form.get('max_workers', 5))))
        except (TypeError, ValueError):
            return jsonify({'success': False, 'error': 'max_workers 必须是整数'}), 400
        
        print(f"开始批量评估，parallel={parallel}, max_workers={max_workers}")
        
        # 执行批量评估
        results = evaluation_service.batch_evaluate_from_csv(file, parallel=parallel, max_workers=max_workers)
        
        if 'error' in results and len(results) == 1:
            return {
                'success': False,
                'error': results['error']
            }
        
        return {
            'success': True,
            'total': len(results),
            'results': results
        }
        
    except Exception as e:
        print(f"批量评估失败：{e}")
        import traceback
        traceback.print_exc()
        return {
            'success': False,
            'error': str(e)
        }


@main.route('/api/evaluate_with_confidence', methods=['POST'])
@api_login_required
def evaluate_with_confidence_api():
    """带置信度的单条评估API接口
    - 对同一文本调用评估函数n次，计算各次总分的方差
    - 返回平均总分、置信度和置信区间
    """
    try:
        from flask import request
        from app.utils.evaluation_service import evaluation_service
        
        data = request.get_json()
        
        if not data or 'text' not in data:
            return {
                'success': False,
                'error': '缺少text参数'
            }
        
        text = data['text']
        try:
            n = max(1, min(10, int(data.get('n', 3))))  # 默认调用3次，限制1-10次
        except (TypeError, ValueError):
            return jsonify({'success': False, 'error': 'n 必须是整数'}), 400
        
        print(f"开始带置信度的评估，text={text[:50]}..., n={n}")
        
        # 执行评估
        result = evaluation_service.evaluate_with_confidence(text, n=n)
        
        return {
            'success': True,
            'result': result
        }
        
    except Exception as e:
        print(f"评估失败：{e}")
        import traceback
        traceback.print_exc()
        return {
            'success': False,
            'error': str(e)
        }


@main.route('/history')
@login_required
def history():
    """历史记录页面 - 展示所有评估记录"""
    # 在函数开始时导入所有需要的模块
    from app.models import Evaluation
    
    try:
        page = request.args.get('page', 1, type=int)
        per_page = 10
        
        # 获取分页的评估记录
        pagination = Evaluation.query.order_by(Evaluation.created_at.desc()).paginate(
            page=page, 
            per_page=per_page, 
            error_out=False
        )
        
        evaluations = pagination.items
        total_pages = pagination.pages
        
        return render_template('history.html', 
                            evaluations=evaluations, 
                            page=page, 
                            total_pages=total_pages)
    except Exception as e:
        print(f"获取历史记录失败：{e}")
        import traceback
        traceback.print_exc()

        # 禁止在请求中自动删库重建，避免误删业务数据
        if 'no such column' in str(e):
            flash('数据库结构与代码不一致，请先执行数据库迁移/初始化脚本后重试')
        else:
            flash('获取历史记录失败')
        return redirect(url_for('main.index'))


@main.route('/history/<int:evaluation_id>')
@login_required
def history_detail(evaluation_id):
    """历史记录详情页面"""
    # 在函数开始时导入所有需要的模块
    from app.models import Evaluation
    
    try:
        evaluation = Evaluation.query.get_or_404(evaluation_id)
        return render_template('history_detail.html', evaluation=evaluation)
    except Exception as e:
        print(f"获取评估详情失败：{e}")
        import traceback
        traceback.print_exc()

        # 禁止在请求中自动删库重建，避免误删业务数据
        if 'no such column' in str(e):
            flash('数据库结构与代码不一致，请先执行数据库迁移/初始化脚本后重试')
        else:
            flash('获取评估详情失败')
        return redirect(url_for('main.history'))

@main.route('/api/health')
def health_check():
    """健康检查端点"""
    from app.utils.monitoring import HealthChecker
    status = HealthChecker.get_system_status()
    return jsonify(status)
