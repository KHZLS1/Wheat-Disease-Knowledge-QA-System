from flask import Blueprint, jsonify, request, render_template
from sqlalchemy import or_
from sqlalchemy.orm import selectinload
from app.models import Triple, Disease, Evaluation
from app.utils.auth import login_required, api_login_required
from app import db
from collections import defaultdict
import re

knowledge_graph_bp = Blueprint('knowledge_graph_enhanced', __name__)

ENTITY_TYPES = {
    'disease': {'keywords': ['锈病', '白粉病', '赤霉病', '纹枯病', '叶枯病', '褐斑病', '黑胚病', '根腐病', '黑穗病', '黑粉病', '全蚀病', '茎基腐病', '秆枯病', '颖枯病', '白秆病', '眼斑病', '黑颖病', '黄矮病', '丛矮病', '红矮病', '花叶病', '线虫病', '霜霉病'], 'color': '#e74c3c'},
    'pesticide': {'keywords': ['农药', '杀菌剂', '除草剂', '吡虫啉', '多菌灵', '甲基托布津', '甲基硫菌灵', '代森锰锌', '三唑酮', '戊唑醇', '丙环唑', '烯唑醇', '氟环唑', '苯醚甲环唑', '丙硫菌唑', '氰烯菌酯', '醚菌酯', '氟唑菌酰羟胺', '咯菌腈', '噻呋酰胺', '乙嘧酚', '百菌清', '福美双', '拌种双', '井冈霉素', '芽孢杆菌', '蜡芽菌', '粉锈宁'], 'color': '#3498db'},
    'method': {'keywords': ['防治', '治疗', '喷施', '喷雾', '喷淋', '播种', '种植', '密植', '施肥', '灌溉', '排水', '轮作', '拌种', '打药', '抗病品种', '抗（耐）病品种', '清除病残体'], 'color': '#2ecc71'},
    'environment': {'keywords': ['温度', '地温', '湿度', '气候', '土壤', '降水量', '光照', '天气', '低温', '高湿', '阴雨', '干旱', '积水', '连作', '麦区', '抽穗期', '扬花期'], 'color': '#f39c12'},
    'part': {'keywords': ['叶片', '茎秆', '茎基部', '穗部', '根系', '根部', '叶鞘', '颖壳', '全株'], 'color': '#1abc9c'},
    'symptom': {'keywords': ['斑点', '病斑', '霉层', '霉点', '霉状物', '夏孢子堆', '白穗', '枯白穗', '变色', '畸形', '坏死', '枯死', '腐烂', '苗枯', '穗腐'], 'color': '#e67e22'},
    'crop': {'keywords': ['小麦', '玉米', '水稻', '大豆', '作物', '品种', '抗性'], 'color': '#9b59b6'},
    'other': {'keywords': [], 'color': '#95a5a6'}
}

RELATION_TO_TAIL_TYPE = {
    '防治药剂': 'pesticide',
    '拌种药剂': 'pesticide',
    '防治措施': 'method',
    '防治策略': 'method',
    '防治方法': 'method',
    '施药要点': 'method',
    '典型症状': 'symptom',
    '早期症状': 'symptom',
    '后期症状': 'symptom',
    '主要症状': 'symptom',
    '症状': 'symptom',
    '危害部位': 'part',
    '发生条件': 'environment',
    '发生时期': 'environment',
    '发生地区': 'environment',
    '分布': 'environment',
    '局部发生': 'environment',
    '传播途径': 'environment',
    '传播方式': 'environment',
    '病原菌': 'other',
    '病原': 'other',
    '病原线虫': 'other',
    '病害类型': 'other',
    '危害': 'other',
    '俗称': 'other',
    '识别口诀': 'other',
    '大流行历史': 'other',
    '防治难度': 'other',
    '检疫与存活特性': 'other',
}

def classify_entity(entity_name, relation_hint=None, is_head=False):
    """根据实体名称和关系上下文进行准确分类"""
    if not entity_name:
        return 'other'
    if is_head and entity_name.endswith('病'):
        return 'disease'
    if relation_hint and not is_head and relation_hint in RELATION_TO_TAIL_TYPE:
        return RELATION_TO_TAIL_TYPE[relation_hint]

    # 优先精确识别病害实体名（以“病”结尾，避免把“病斑/病穗/抗病品种/真菌病害”误判为具体病害）
    if entity_name.endswith('病'):
        return 'disease'

    entity_lower = entity_name.lower()
    for entity_type in ('pesticide', 'symptom', 'part', 'method', 'environment', 'crop'):
        for keyword in ENTITY_TYPES[entity_type]['keywords']:
            if keyword in entity_lower:
                return entity_type
    return 'other'

def build_entity_types_map(triples):
    """结合三元组关系语义批量推断每个实体的类型"""
    type_map = {}
    for triple in triples:
        if triple.head_entity:
            type_map[triple.head_entity] = classify_entity(triple.head_entity, is_head=True)
    for triple in triples:
        if triple.tail_entity and triple.tail_entity not in type_map:
            type_map[triple.tail_entity] = classify_entity(
                triple.tail_entity,
                relation_hint=triple.relation,
                is_head=False,
            )
    return type_map

def calculate_entity_confidence(entity_name, entity_type):
    """计算实体的置信度（基于相关三元组的质量评估）"""
    triples_as_head = Triple.query.filter_by(head_entity=entity_name).all()
    triples_as_tail = Triple.query.filter_by(tail_entity=entity_name).all()

    all_triples = triples_as_head + triples_as_tail
    if not all_triples:
        return 0.5

    total_confidence = 0.0
    count = 0

    for triple in all_triples:
        if triple.evaluations:
            eval_result = triple.evaluations[0]
            total_confidence += eval_result.overall_quality
            count += 1

    return total_confidence / count if count > 0 else 0.5

def _build_entity_stats_map(entity_names):
    """批量预加载并计算实体统计信息，避免 N+1 查询。"""
    names = {n for n in entity_names if n}
    if not names:
        return {}

    triples = (
        Triple.query.options(selectinload(Triple.evaluations))
        .filter(or_(Triple.head_entity.in_(names), Triple.tail_entity.in_(names)))
        .all()
    )

    stats_acc = {
        name: {
            'as_head_count': 0,
            'as_tail_count': 0,
            'relation_types': defaultdict(int),
            'conf_sum': 0.0,
            'conf_count': 0,
        }
        for name in names
    }

    for triple in triples:
        eval_score = triple.evaluations[0].overall_quality if triple.evaluations else None
        if triple.head_entity in stats_acc:
            acc = stats_acc[triple.head_entity]
            acc['as_head_count'] += 1
            acc['relation_types'][triple.relation] += 1
            if eval_score is not None:
                acc['conf_sum'] += eval_score
                acc['conf_count'] += 1
        if triple.tail_entity in stats_acc:
            acc = stats_acc[triple.tail_entity]
            acc['as_tail_count'] += 1
            acc['relation_types'][triple.relation] += 1
            if eval_score is not None:
                acc['conf_sum'] += eval_score
                acc['conf_count'] += 1

    return {
        name: {
            'as_head_count': acc['as_head_count'],
            'as_tail_count': acc['as_tail_count'],
            'total_degree': acc['as_head_count'] + acc['as_tail_count'],
            'relation_types': dict(acc['relation_types']),
            'confidence': (acc['conf_sum'] / acc['conf_count']) if acc['conf_count'] > 0 else 0.5,
        }
        for name, acc in stats_acc.items()
    }


def get_entity_stats(entity_name):
    """获取实体的统计信息"""
    stats_map = _build_entity_stats_map([entity_name])
    return stats_map.get(entity_name, {
        'as_head_count': 0,
        'as_tail_count': 0,
        'total_degree': 0,
        'relation_types': {},
        'confidence': 0.5,
    })

def find_shortest_path(start_entity, end_entity, max_depth=3):
    """使用BFS查找两个实体之间的最短路径"""
    if start_entity == end_entity:
        return [start_entity]

    visited = {start_entity}
    queue = [(start_entity, [start_entity])]

    while queue:
        current, path = queue.pop(0)

        if len(path) > max_depth:
            continue

        neighbors = set()
        head_triples = Triple.query.filter_by(head_entity=current).all()
        tail_triples = Triple.query.filter_by(tail_entity=current).all()

        for triple in head_triples:
            neighbors.add((triple.tail_entity, triple.relation, 'head'))
        for triple in tail_triples:
            neighbors.add((triple.head_entity, triple.relation, 'tail'))

        for neighbor, relation, direction in neighbors:
            if neighbor not in visited:
                new_path = path + [neighbor]
                if neighbor == end_entity:
                    return new_path

                visited.add(neighbor)
                queue.append((neighbor, new_path))

    return None

def get_n_hop_subgraph(center_entity, n=2):
    """获取某实体n度内的子图（保持三元组原始有向关系并去重）"""
    nodes = {center_entity}
    visited = {center_entity}
    seen_edges = set()
    edges = []
    collected_triples = []

    current_level = {center_entity}
    for _ in range(n):
        next_level = set()
        for entity in current_level:
            head_triples = Triple.query.filter_by(head_entity=entity).all()
            tail_triples = Triple.query.filter_by(tail_entity=entity).all()

            for triple in head_triples + tail_triples:
                collected_triples.append(triple)
                nodes.add(triple.head_entity)
                nodes.add(triple.tail_entity)
                neighbor = triple.tail_entity if triple.head_entity == entity else triple.head_entity
                if neighbor not in visited:
                    visited.add(neighbor)
                    next_level.add(neighbor)

                edge_key = (triple.head_entity, triple.tail_entity, triple.relation)
                if edge_key not in seen_edges:
                    seen_edges.add(edge_key)
                    edges.append({
                        'source': triple.head_entity,
                        'target': triple.tail_entity,
                        'relation': triple.relation,
                        'confidence': triple.confidence or 0.5,
                        'source_name': triple.source or 'manual'
                    })

        current_level = next_level
        if not current_level:
            break

    return {'nodes': list(nodes), 'edges': edges, 'triples': collected_triples}

def fuzzy_search_entities(keyword, limit=20):
    """模糊搜索实体"""
    keyword_lower = keyword.lower()
    print(f"开始模糊搜索: {keyword}")

    all_entities = set()
    try:
        triples = Triple.query.limit(1000).all()
        print(f"查询到 {len(triples)} 条三元组")

        for triple in triples:
            all_entities.add(triple.head_entity)
            all_entities.add(triple.tail_entity)
        print(f"提取到 {len(all_entities)} 个唯一实体")
    except Exception as e:
        print(f"获取实体失败: {str(e)}")
        return []

    results = []
    for entity in all_entities:
        try:
            entity_lower = entity.lower()

            if keyword_lower in entity_lower:
                score = len(keyword_lower) / len(entity_lower)
            elif keyword_lower[0] == entity_lower[0]:
                score = 0.5
            else:
                continue

            results.append({
                'name': entity,
                'score': score,
                'type': classify_entity(entity)
            })
        except Exception as e:
            print(f"处理实体 {entity} 失败: {str(e)}")
            continue

    results.sort(key=lambda x: x['score'], reverse=True)
    print(f"搜索完成，找到 {len(results)} 个匹配结果")
    return results[:limit]

def recommend_related_entities(entity_name, limit=10):
    """推荐与给定实体相关的其他实体"""
    triples_as_head = Triple.query.filter_by(head_entity=entity_name).all()
    triples_as_tail = Triple.query.filter_by(tail_entity=entity_name).all()

    related_entities = {}

    for triple in triples_as_head:
        if triple.tail_entity != entity_name:
            if triple.tail_entity not in related_entities:
                related_entities[triple.tail_entity] = {'count': 0, 'relations': []}
            related_entities[triple.tail_entity]['count'] += 1
            related_entities[triple.tail_entity]['relations'].append(triple.relation)

    for triple in triples_as_tail:
        if triple.head_entity != entity_name:
            if triple.head_entity not in related_entities:
                related_entities[triple.head_entity] = {'count': 0, 'relations': []}
            related_entities[triple.head_entity]['count'] += 1
            related_entities[triple.head_entity]['relations'].append(triple.relation)

    stats_map = _build_entity_stats_map(related_entities.keys())
    results = []
    for entity, info in related_entities.items():
        results.append({
            'name': entity,
            'type': classify_entity(entity),
            'relation_count': info['count'],
            'relations': info['relations'],
            'stats': stats_map.get(entity, {'as_head_count': 0, 'as_tail_count': 0, 'total_degree': 0, 'relation_types': {}, 'confidence': 0.5})
        })

    results.sort(key=lambda x: (x['relation_count'], x['stats']['confidence']), reverse=True)
    return results[:limit]

@knowledge_graph_bp.route('/api/kg/enhanced')
@api_login_required
def get_enhanced_knowledge_graph():
    """获取增强版知识图谱数据"""
    try:
        page = max(1, request.args.get('page', 1, type=int))
        page_size = max(1, min(500, request.args.get('page_size', 200, type=int)))
        entity_type = request.args.get('type', None)
        center_entity = request.args.get('center', None)
        depth = max(1, min(3, request.args.get('depth', 2, type=int)))

        if center_entity:
            subgraph = get_n_hop_subgraph(center_entity, min(depth, 3))
            nodes_data = subgraph['nodes']
            edges_data = subgraph['edges']
            entity_type_map = build_entity_types_map(subgraph.get('triples', []))
        else:
            triples = Triple.query.paginate(page=page, per_page=page_size, error_out=False).items
            entity_type_map = build_entity_types_map(triples)
            nodes_data = set()
            edges_data = []

            for triple in triples:
                nodes_data.add(triple.head_entity)
                nodes_data.add(triple.tail_entity)
                edges_data.append({
                    'source': triple.head_entity,
                    'target': triple.tail_entity,
                    'relation': triple.relation,
                    'confidence': triple.confidence or 0.5,
                    'source_name': triple.source or 'manual'
                })

        filtered_nodes = []
        for node in nodes_data:
            node_type = entity_type_map.get(node) or classify_entity(node)
            if entity_type and node_type != entity_type:
                continue
            filtered_nodes.append((node, node_type))

        if entity_type:
            valid_node_names = {node for node, _ in filtered_nodes}
            edges_data = [
                edge for edge in edges_data
                if edge['source'] in valid_node_names and edge['target'] in valid_node_names
            ]

        stats_map = _build_entity_stats_map(node for node, _ in filtered_nodes)
        nodes_list = []
        for node, node_type in filtered_nodes:
            stats = stats_map[node]
            nodes_list.append({
                'id': node,
                'name': node,
                'type': node_type,
                'color': ENTITY_TYPES[node_type]['color'],
                'degree': stats['total_degree'],
                'confidence': stats['confidence'],
                'symbolSize': 30 + min(stats['total_degree'] * 3, 50)
            })

        relation_types = defaultdict(lambda: {'count': 0, 'type': ''})
        for edge in edges_data:
            relation_types[edge['relation']]['count'] += 1
            relation_types[edge['relation']]['type'] = edge['relation']

        stats = {
            'node_count': len(nodes_list),
            'edge_count': len(edges_data),
            'relation_types': [{'type': rel, 'count': info['count']} for rel, info in relation_types.items()],
            'type_distribution': {}
        }

        for node in nodes_list:
            node_type = node['type']
            if node_type not in stats['type_distribution']:
                stats['type_distribution'][node_type] = 0
            stats['type_distribution'][node_type] += 1

        return jsonify({
            'success': True,
            'nodes': nodes_list,
            'edges': edges_data,
            'stats': stats,
            'entity_types': {k: v['color'] for k, v in ENTITY_TYPES.items() if k != 'other'}
        })

    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({
            'success': False,
            'error': str(e),
            'nodes': [],
            'edges': []
        }), 500

@knowledge_graph_bp.route('/api/kg/entity/<entity_name>')
@api_login_required
def get_entity_details(entity_name):
    """获取实体详情"""
    try:
        triples_as_head = Triple.query.filter_by(head_entity=entity_name).all()
        triples_as_tail = Triple.query.filter_by(tail_entity=entity_name).all()
        entity_type_map = build_entity_types_map(triples_as_head + triples_as_tail)
        entity_type = entity_type_map.get(entity_name) or classify_entity(entity_name)
        stats = get_entity_stats(entity_name)

        relations = []
        for triple in triples_as_head:
            relations.append({
                'direction': 'outgoing',
                'relation': triple.relation,
                'target': triple.tail_entity,
                'target_type': entity_type_map.get(triple.tail_entity) or classify_entity(triple.tail_entity, relation_hint=triple.relation),
                'confidence': triple.confidence or 0.5,
                'source': triple.source or 'manual',
                'quality': triple.evaluations[0].overall_quality if triple.evaluations else 0.5
            })

        for triple in triples_as_tail:
            relations.append({
                'direction': 'incoming',
                'relation': triple.relation,
                'target': triple.head_entity,
                'target_type': entity_type_map.get(triple.head_entity) or classify_entity(triple.head_entity, is_head=True),
                'confidence': triple.confidence or 0.5,
                'source': triple.source or 'manual',
                'quality': triple.evaluations[0].overall_quality if triple.evaluations else 0.5
            })

        return jsonify({
            'success': True,
            'entity': {
                'name': entity_name,
                'type': entity_type,
                'color': ENTITY_TYPES[entity_type]['color'],
                'stats': stats,
                'relations': relations
            }
        })

    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@knowledge_graph_bp.route('/enhanced')
@login_required
def enhanced_knowledge_graph():
    """渲染增强版知识图谱页面"""
    return render_template('knowledge_graph_enhanced.html')

@knowledge_graph_bp.route('/api/kg/search')
@api_login_required
def search_entities():
    """搜索实体"""
    try:
        keyword = request.args.get('keyword', '')
        search_type = request.args.get('type', None)
        limit = max(1, min(100, request.args.get('limit', 20, type=int)))

        print(f"搜索请求: keyword={keyword}, type={search_type}, limit={limit}")

        if not keyword:
            return jsonify({
                'success': False,
                'error': '关键词不能为空'
            })

        results = fuzzy_search_entities(keyword, limit)
        print(f"搜索结果数量: {len(results)}")
        if results:
            print(f"前5个结果: {results[:5]}")

        if search_type:
            results = [r for r in results if r['type'] == search_type]
            print(f"过滤后结果数量: {len(results)}")

        return jsonify({
            'success': True,
            'entities': results
        })

    except Exception as e:
        import traceback
        traceback.print_exc()
        print(f"搜索错误: {str(e)}")
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@knowledge_graph_bp.route('/api/kg/path')
@api_login_required
def find_path():
    """查找两个实体之间的路径"""
    try:
        start = request.args.get('start', '')
        end = request.args.get('end', '')
        max_depth = max(1, min(4, request.args.get('max_depth', 3, type=int)))

        if not start or not end:
            return jsonify({
                'success': False,
                'error': '起点和终点不能为空'
            })

        path = find_shortest_path(start, end, max_depth)

        if path:
            path_details = []
            for i in range(len(path) - 1):
                triple = Triple.query.filter(
                    (Triple.head_entity == path[i]) & (Triple.tail_entity == path[i + 1])
                ).first()

                if not triple:
                    triple = Triple.query.filter(
                        (Triple.head_entity == path[i + 1]) & (Triple.tail_entity == path[i])
                    ).first()

                path_details.append({
                    'from': path[i],
                    'to': path[i + 1],
                    'relation': triple.relation if triple else '未知关系',
                    'confidence': triple.confidence if triple else 0.0
                })

            return jsonify({
                'success': True,
                'path': path,
                'path_details': path_details,
                'length': len(path) - 1
            })
        else:
            return jsonify({
                'success': False,
                'error': f'未找到{start}和{end}之间的路径（最大深度{max_depth}）'
            })

    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@knowledge_graph_bp.route('/api/kg/recommend/<entity_name>')
@api_login_required
def get_recommendations(entity_name):
    """获取相关实体推荐"""
    try:
        limit = max(1, min(50, request.args.get('limit', 10, type=int)))
        recommendations = recommend_related_entities(entity_name, limit)

        return jsonify({
            'success': True,
            'entity': entity_name,
            'recommendations': recommendations
        })

    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@knowledge_graph_bp.route('/api/kg/subgraph')
@api_login_required
def get_subgraph():
    """获取子图"""
    try:
        center = request.args.get('center', '')
        depth = max(1, min(3, request.args.get('depth', 2, type=int)))

        if not center:
            return jsonify({
                'success': False,
                'error': '中心实体不能为空'
            })

        subgraph = get_n_hop_subgraph(center, min(depth, 3))
        entity_type_map = build_entity_types_map(subgraph.get('triples', []))

        stats_map = _build_entity_stats_map(subgraph['nodes'])
        nodes_list = []
        for node in subgraph['nodes']:
            node_type = entity_type_map.get(node) or classify_entity(node)
            stats = stats_map[node]
            nodes_list.append({
                'id': node,
                'name': node,
                'type': node_type,
                'color': ENTITY_TYPES[node_type]['color'],
                'degree': stats['total_degree'],
                'confidence': stats['confidence']
            })

        return jsonify({
            'success': True,
            'nodes': nodes_list,
            'edges': subgraph['edges'],
            'center': center,
            'depth': depth
        })

    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@knowledge_graph_bp.route('/api/kg/statistics')
@api_login_required
def get_statistics():
    """获取图谱统计信息"""
    try:
        total_triples = Triple.query.count()

        all_entities = set()
        relation_types = defaultdict(int)
        entity_relations = defaultdict(list)

        triples = Triple.query.all()
        entity_type_map = build_entity_types_map(triples)
        for triple in triples:
            all_entities.add(triple.head_entity)
            all_entities.add(triple.tail_entity)
            relation_types[triple.relation] += 1
            entity_relations[triple.head_entity].append(triple.tail_entity)
            entity_relations[triple.tail_entity].append(triple.head_entity)

        type_distribution = defaultdict(int)
        entity_degrees = {}
        for entity in all_entities:
            entity_type = entity_type_map.get(entity) or classify_entity(entity)
            type_distribution[entity_type] += 1
            entity_degrees[entity] = len(set(entity_relations.get(entity, [])))

        # 计算平均度数
        avg_degree = sum(entity_degrees.values()) / len(entity_degrees) if entity_degrees else 0

        # 计算平均置信度
        avg_confidence = 0.0
        confidence_count = 0
        for triple in triples:
            if triple.confidence:
                avg_confidence += triple.confidence
                confidence_count += 1
        avg_confidence = avg_confidence / confidence_count if confidence_count > 0 else 0.0

        # 找出度数最高的实体
        top_entities = sorted(entity_degrees.items(), key=lambda x: x[1], reverse=True)[:10]

        # 计算关系网络密度
        if all_entities:
            possible_relations = len(all_entities) * (len(all_entities) - 1)
            network_density = total_triples / possible_relations if possible_relations > 0 else 0
        else:
            network_density = 0

        return jsonify({
            'success': True,
            'statistics': {
                'total_entities': len(all_entities),
                'total_triples': total_triples,
                'total_relations': len(relation_types),
                'avg_degree': round(avg_degree, 2),
                'avg_confidence': round(avg_confidence, 2),
                'network_density': round(network_density, 4),
                'relation_types': dict(relation_types),
                'type_distribution': dict(type_distribution),
                'top_entities': [{'name': entity, 'degree': degree} for entity, degree in top_entities]
            }
        })

    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500
