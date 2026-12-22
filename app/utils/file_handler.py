import pandas as pd
import os
from app.models import Triple, Disease
from app import db
from app.utils.image_processor import ImageProcessor
import uuid

def parse_csv(file_path, delimiter=','):
    """解析CSV文件，返回三元组列表"""
    try:
        df = pd.read_csv(file_path, delimiter=delimiter)
        triples = []
        
        # 检查列名，支持中英文列名
        head_key = None
        relation_key = None
        tail_key = None
        
        # 尝试不同的列名组合
        if 'head_entity' in df.columns and 'relation' in df.columns and 'tail_entity' in df.columns:
            head_key = 'head_entity'
            relation_key = 'relation'
            tail_key = 'tail_entity'
        elif '头实体' in df.columns and '关系' in df.columns and '尾实体' in df.columns:
            head_key = '头实体'
            relation_key = '关系'
            tail_key = '尾实体'
        elif 'head' in df.columns and 'relation' in df.columns and 'tail' in df.columns:
            head_key = 'head'
            relation_key = 'relation'
            tail_key = 'tail'
        
        if head_key and relation_key and tail_key:
            for _, row in df.iterrows():
                triples.append({
                    'head_entity': str(row[head_key]),
                    'relation': str(row[relation_key]),
                    'tail_entity': str(row[tail_key])
                })
        
        return triples
    except Exception as e:
        print(f"解析CSV文件失败: {e}")
        return []

def parse_txt(file_path, delimiter=','):
    """解析TXT文件，返回三元组列表"""
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            lines = f.readlines()
        
        triples = []
        for line in lines:
            line = line.strip()
            if line:
                parts = line.split(delimiter)
                if len(parts) >= 3:
                    triples.append({
                        'head_entity': parts[0].strip(),
                        'relation': parts[1].strip(),
                        'tail_entity': delimiter.join(parts[2:]).strip()
                    })
        return triples
    except Exception as e:
        print(f"解析TXT文件失败: {e}")
        return []

def parse_excel(file_path):
    """解析Excel文件，返回三元组列表"""
    try:
        df = pd.read_excel(file_path)
        triples = []
        
        # 检查列名，支持中英文列名
        head_key = None
        relation_key = None
        tail_key = None
        
        # 尝试不同的列名组合
        if 'head_entity' in df.columns and 'relation' in df.columns and 'tail_entity' in df.columns:
            head_key = 'head_entity'
            relation_key = 'relation'
            tail_key = 'tail_entity'
        elif '头实体' in df.columns and '关系' in df.columns and '尾实体' in df.columns:
            head_key = '头实体'
            relation_key = '关系'
            tail_key = '尾实体'
        elif 'head' in df.columns and 'relation' in df.columns and 'tail' in df.columns:
            head_key = 'head'
            relation_key = 'relation'
            tail_key = 'tail'
        
        if head_key and relation_key and tail_key:
            for _, row in df.iterrows():
                triples.append({
                    'head_entity': str(row[head_key]),
                    'relation': str(row[relation_key]),
                    'tail_entity': str(row[tail_key])
                })
        
        return triples
    except Exception as e:
        print(f"解析Excel文件失败: {e}")
        return []

def parse_json(file_path):
    """解析JSON文件，返回三元组列表"""
    try:
        import json
        with open(file_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        triples = []
        
        # 支持多种JSON格式
        if isinstance(data, list):
            # 格式1: [{'head_entity': '...', 'relation': '...', 'tail_entity': '...'}, ...]
            for item in data:
                if isinstance(item, dict) and all(key in item for key in ['head_entity', 'relation', 'tail_entity']):
                    triples.append({
                        'head_entity': str(item['head_entity']),
                        'relation': str(item['relation']),
                        'tail_entity': str(item['tail_entity'])
                    })
                elif isinstance(item, dict) and all(key in item for key in ['头实体', '关系', '尾实体']):
                    triples.append({
                        'head_entity': str(item['头实体']),
                        'relation': str(item['关系']),
                        'tail_entity': str(item['尾实体'])
                    })
        elif isinstance(data, dict):
            # 格式2: {'triples': [...], ...}
            if 'triples' in data and isinstance(data['triples'], list):
                for item in data['triples']:
                    if isinstance(item, dict) and all(key in item for key in ['head_entity', 'relation', 'tail_entity']):
                        triples.append({
                            'head_entity': str(item['head_entity']),
                            'relation': str(item['relation']),
                            'tail_entity': str(item['tail_entity'])
                        })
                    elif isinstance(item, dict) and all(key in item for key in ['头实体', '关系', '尾实体']):
                        triples.append({
                            'head_entity': str(item['头实体']),
                            'relation': str(item['关系']),
                            'tail_entity': str(item['尾实体'])
                        })
        
        return triples
    except Exception as e:
        print(f"解析JSON文件失败: {e}")
        return []

def save_triples(triples, source='file'):
    """保存三元组到数据库"""
    saved_triples = []
    duplicate_triples = []  # 存储重复的三元组
    
    # 首先处理所有的病害，确保它们都有ID
    disease_map = {}
    for triple in triples:
        disease_name = triple['head_entity']
        if disease_name not in disease_map:
            disease = Disease.query.filter_by(name=disease_name).first()
            if not disease:
                disease = Disease(name=disease_name)
                db.session.add(disease)
            disease_map[disease_name] = disease
    
    # 提交病害数据，确保它们都有ID
    try:
        db.session.commit()
    except Exception as e:
        db.session.rollback()
        print(f"保存病害数据失败: {e}")
        return None, [], []
    
    # 然后创建三元组（重复的不入库）
    dedup_count = 0  # 去重计数
    seen_keys = set()  # 用于检测本次输入中的重复

    for triple in triples:
        disease_name = triple['head_entity']
        disease = disease_map[disease_name]

        # 创建唯一键用于去重检查
        triple_key = f"{triple['head_entity']}|{triple['relation']}|{triple['tail_entity']}"

        # 检查本次输入中是否重复
        is_in_batch = triple_key in seen_keys
        if is_in_batch:
            dedup_count += 1

        # 检查数据库中是否已存在相同的三元组
        existing = Triple.query.filter_by(
            head_entity=triple['head_entity'],
            relation=triple['relation'],
            tail_entity=triple['tail_entity']
        ).first()

        # 标记为已处理
        seen_keys.add(triple_key)

        # 数据库已存在 → 复用已有对象（有 id），不重复写库
        if existing:
            dedup_count += 1
            duplicate_triples.append(existing)
            continue

        # 本次输入内重复 → 纯冗余，跳过（不入库、不展示）
        if is_in_batch:
            continue

        # 创建三元组（仅真正的新数据）
        new_triple = Triple(
            disease_id=disease.id,
            head_entity=triple['head_entity'],
            relation=triple['relation'],
            tail_entity=triple['tail_entity'],
            source=source,
            confidence=0.0
        )
        db.session.add(new_triple)
        saved_triples.append(new_triple)

    if dedup_count > 0:
        print(f"发现 {dedup_count} 个重复三元组（未入库）")
    
    try:
        db.session.commit()
        
        # 对新保存的三元组进行评估并更新置信度
        if saved_triples:
            try:
                from app.utils.evaluation_service import EvaluationService
                eval_service = EvaluationService()
                
                for triple in saved_triples:
                    # 评估三元组
                    text = f"{triple.head_entity} {triple.relation} {triple.tail_entity}"
                    eval_result = eval_service.evaluate_with_confidence(text)
                    
                    # 更新置信度
                    triple.confidence = eval_result.get('confidence', 0.0)
                
                db.session.commit()
                print(f"成功评估 {len(saved_triples)} 个三元组")
            except Exception as e:
                print(f"评估三元组失败: {e}")
        
        # Neo4j 同步已由 models.py 的 SQLAlchemy 事件监听器自动完成（after_insert），
        # 此处不再手动同步，避免同一三元组在图数据库中重复建边。

        # 现在所有的三元组都有ID了
        return str(uuid.uuid4()), saved_triples, duplicate_triples
    except Exception as e:
        db.session.rollback()
        print(f"保存三元组失败: {e}")
        return None, [], []

def parse_image_with_text(file_path):
    """解析图片文件，返回三元组列表和提取的文本"""
    try:
        processor = ImageProcessor()
        text = processor.extract_text_from_image(file_path)
        
        if text:
            triples = processor.extract_triples_from_text(text)
            return triples, text
        else:
            print("无法从图片中提取文本")
            return [], ""
    except Exception as e:
        print(f"解析图片文件失败: {e}")
        return [], ""
