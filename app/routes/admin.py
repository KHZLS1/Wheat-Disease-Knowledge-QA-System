import math
from flask import Blueprint, render_template, request, redirect, url_for, flash
from app.models import Disease, Triple
from app.utils.data_access import DataAccess
from app.utils.auth import admin_required, validate_csrf_token

admin_bp = Blueprint('admin', __name__)


def _parse_confidence(raw_value):
    """解析并校验置信度（必须是 0~1 之间的有限浮点数）。"""
    if raw_value is None or str(raw_value).strip() == '':
        return 0.0, None
    try:
        value = float(raw_value)
    except (TypeError, ValueError):
        return None, '置信度必须是数字（0 到 1 之间）'
    if not math.isfinite(value) or not (0.0 <= value <= 1.0):
        return None, '置信度必须在 0 到 1 之间'
    return value, None


def _check_csrf():
    return validate_csrf_token(request.form.get('csrf_token'))

@admin_bp.route('/admin')
@admin_required
def admin_index():
    """管理首页"""
    # 分页逻辑
    page = request.args.get('page', 1, type=int)
    per_page = 20
    
    # 获取所有病害并分页
    from app.models import Disease
    pagination = Disease.query.paginate(page=page, per_page=per_page, error_out=False)
    diseases = pagination.items
    
    return render_template('admin/index.html', 
                        diseases=diseases,
                        page=page,
                        per_page=per_page,
                        total_pages=pagination.pages,
                        total_items=pagination.total)

@admin_bp.route('/admin/disease/<int:disease_id>')
@admin_required
def disease_detail(disease_id):
    """病害详情"""
    disease = DataAccess.get_disease_by_id(disease_id)
    if not disease:
        flash('病害不存在')
        return redirect(url_for('admin.admin_index'))
    
    # 分页逻辑
    page = request.args.get('page', 1, type=int)
    per_page = 20
    
    # 获取指定病害的三元组并分页
    from app.models import Triple
    pagination = Triple.query.filter_by(disease_id=disease_id).paginate(page=page, per_page=per_page, error_out=False)
    triples = pagination.items
    
    return render_template('admin/disease_detail.html', 
                        disease=disease,
                        triples=triples,
                        page=page,
                        per_page=per_page,
                        total_pages=pagination.pages,
                        total_items=pagination.total)

@admin_bp.route('/admin/add_triple', methods=['GET', 'POST'])
@admin_required
def add_triple():
    """添加三元组"""
    if request.method == 'POST':
        if not _check_csrf():
            flash('安全校验失败，请刷新页面后重试', 'error')
            return redirect(url_for('admin.add_triple'))

        disease_name = (request.form.get('disease_name') or '').strip()
        head_entity = (request.form.get('head_entity') or '').strip()
        relation = (request.form.get('relation') or '').strip()
        tail_entity = (request.form.get('tail_entity') or '').strip()
        source = (request.form.get('source') or 'admin').strip() or 'admin'
        raw_confidence = request.form.get('confidence', '0.0')
        confidence, conf_error = _parse_confidence(raw_confidence)

        form_data = {
            'disease_name': disease_name,
            'head_entity': head_entity,
            'relation': relation,
            'tail_entity': tail_entity,
            'source': source,
            'confidence': raw_confidence
        }

        if conf_error:
            flash(conf_error, 'error')
            diseases = DataAccess.get_all_diseases()
            return render_template('admin/add_triple.html', diseases=diseases, form_data=form_data)
        
        if disease_name and head_entity and relation and tail_entity:
            # 检查是否已存在相同的三元组
            existing_triple = Triple.query.filter_by(
                head_entity=head_entity,
                relation=relation,
                tail_entity=tail_entity
            ).first()
            
            if existing_triple:
                flash(
                    f'⚠️ 该三元组信息已存在！ID: {existing_triple.id}，'
                    f'创建时间: {existing_triple.created_at.strftime("%Y-%m-%d %H:%M")}',
                    'warning'
                )
                diseases = DataAccess.get_all_diseases()
                return render_template('admin/add_triple.html', 
                                    diseases=diseases,
                                    form_data=form_data)
            
            DataAccess.add_triple(disease_name, head_entity, relation, tail_entity, source, confidence)
            flash('✅ 三元组添加成功')
            return redirect(url_for('admin.admin_index'))
        else:
            flash('❌ 请填写完整的三元组信息', 'error')
            diseases = DataAccess.get_all_diseases()
            return render_template('admin/add_triple.html', diseases=diseases, form_data=form_data)
    
    diseases = DataAccess.get_all_diseases()
    return render_template('admin/add_triple.html', diseases=diseases)

@admin_bp.route('/admin/edit_triple/<int:triple_id>', methods=['GET', 'POST'])
@admin_required
def edit_triple(triple_id):
    """编辑三元组"""
    triple = Triple.query.get(triple_id)
    if not triple:
        flash('三元组不存在')
        return redirect(url_for('admin.admin_index'))
    
    if request.method == 'POST':
        if not _check_csrf():
            flash('安全校验失败，请刷新页面后重试', 'error')
            return redirect(url_for('admin.edit_triple', triple_id=triple_id))

        head_entity = (request.form.get('head_entity') or '').strip()
        relation = (request.form.get('relation') or '').strip()
        tail_entity = (request.form.get('tail_entity') or '').strip()
        source = (request.form.get('source') or '').strip()
        confidence, conf_error = _parse_confidence(request.form.get('confidence', '0.0'))

        if conf_error:
            flash(conf_error, 'error')
            return render_template('admin/edit_triple.html', triple=triple)
        
        if head_entity and relation and tail_entity:
            DataAccess.update_triple(
                triple_id,
                head_entity=head_entity,
                relation=relation,
                tail_entity=tail_entity,
                source=source,
                confidence=confidence
            )
            flash('三元组修改成功')
            return redirect(url_for('admin.disease_detail', disease_id=triple.disease_id))
        else:
            flash('请填写完整的三元组信息')
    
    return render_template('admin/edit_triple.html', triple=triple)

@admin_bp.route('/admin/delete_triple/<int:triple_id>', methods=['POST'])
@admin_required
def delete_triple(triple_id):
    """删除三元组"""
    if not _check_csrf():
        flash('安全校验失败，请刷新页面后重试', 'error')
        return redirect(url_for('admin.admin_index'))

    existing = Triple.query.get(triple_id)
    if not existing:
        flash('三元组不存在')
        return redirect(url_for('admin.admin_index'))

    disease_id = existing.disease_id
    DataAccess.delete_triple(triple_id)
    flash('三元组删除成功')
    return redirect(url_for('admin.disease_detail', disease_id=disease_id))

@admin_bp.route('/admin/delete_disease/<int:disease_id>', methods=['POST'])
@admin_required
def delete_disease(disease_id):
    """删除病害"""
    if not _check_csrf():
        flash('安全校验失败，请刷新页面后重试', 'error')
        return redirect(url_for('admin.admin_index'))

    disease = DataAccess.delete_disease(disease_id)
    if disease:
        flash('病害删除成功')
    else:
        flash('病害不存在')
    return redirect(url_for('admin.admin_index'))