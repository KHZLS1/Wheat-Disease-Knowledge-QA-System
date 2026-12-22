"""
Neo4j图数据库管理模块
用于管理小麦病害知识图谱的存储和查询
"""
from neo4j import GraphDatabase
from flask import current_app
import os

class Neo4jManager:
    """Neo4j图数据库管理器"""
    
    def __init__(self):
        """初始化Neo4j连接"""
        # 从环境变量获取配置，或使用默认值
        self.uri = os.getenv('NEO4J_URI', 'bolt://localhost:7687')
        self.user = os.getenv('NEO4J_USER', 'neo4j')
        self.password = os.getenv('NEO4J_PASSWORD', 'password')
        self.driver = None
        self.connected = False
        
    def connect(self):
        """建立数据库连接（支持 ENABLE_NEO4J=false 快速跳过与 1.5s 短超时防阻塞）。"""
        if os.getenv('ENABLE_NEO4J', 'true').strip().lower() in ('false', '0', 'no'):
            self.driver = None
            self.connected = False
            print("ENABLE_NEO4J=false，已跳过 Neo4j 连接，使用 SQLite 图谱模式")
            return False

        try:
            self.driver = GraphDatabase.driver(
                self.uri,
                auth=(self.user, self.password),
                connection_timeout=1.5,
                max_connection_lifetime=300
            )
            # 验证连接是否真正可用
            self.driver.verify_connectivity()
            self.connected = True
            print(f"成功连接到Neo4j数据库: {self.uri}")
            return True
        except Exception as e:
            print(f"连接Neo4j数据库失败（已自动回退 SQLite 图谱模式）: {e}")
            if self.driver:
                try:
                    self.driver.close()
                except Exception:
                    pass
            self.driver = None
            self.connected = False
            return False
    
    def check_connection(self):
        """检查当前连接是否可用（供健康检查调用）"""
        if not self.driver:
            return False
        try:
            self.driver.verify_connectivity()
            self.connected = True
            return True
        except Exception as e:
            print(f"Neo4j连接检查失败: {e}")
            self.connected = False
            return False

    def close(self):
        """关闭数据库连接"""
        if self.driver:
            self.driver.close()
            self.connected = False
            print("Neo4j数据库连接已关闭")
    
    def init_schema(self):
        """初始化图数据库模式（约束和索引）"""
        if not self.connected or not self.driver:
            print("Neo4j未连接，跳过初始化模式")
            return
            
        try:
            with self.driver.session() as session:
                # 创建约束：确保实体名称唯一
                try:
                    session.run("""
                        CREATE CONSTRAINT entity_name IF NOT EXISTS
                        FOR (e:Entity) REQUIRE e.name IS UNIQUE
                    """)
                    print("成功创建实体名称约束")
                except Exception as e:
                    print(f"创建约束时出错（可能已存在）: {e}")
                
                # 创建索引：加速关系查询
                try:
                    session.run("""
                        CREATE INDEX relation_type IF NOT EXISTS
                        FOR ()-[r:RELATES_TO]-() ON r.type
                    """)
                    print("成功创建关系类型索引")
                except Exception as e:
                    print(f"创建索引时出错（可能已存在）: {e}")
        except Exception as e:
            print(f"初始化模式失败: {e}")
    
    def create_triple(self, head_entity, relation, tail_entity, 
                      triple_id=None, confidence=0.0, source=None, 
                      entity_types=None, expert_verified=False):
        """
        创建三元组到图数据库
        
        Args:
            head_entity: 头实体名称
            relation: 关系类型
            tail_entity: 尾实体名称
            triple_id: 三元组ID（可选）
            confidence: 置信度
            source: 数据来源
            entity_types: 实体类型字典，如 {'head': 'disease', 'tail': 'symptom'}
            expert_verified: 是否经过专家验证
        """
        if not self.connected:
            print("Neo4j未连接，跳过创建三元组")
            return None
            
        try:
            with self.driver.session() as session:
                # 确定实体类型
                head_type = entity_types.get('head', 'head') if entity_types else 'head'
                tail_type = entity_types.get('tail', 'tail') if entity_types else 'tail'
                
                result = session.run("""
                    MERGE (h:Entity {name: $head_entity})
                    SET h.type = $head_type
                    MERGE (t:Entity {name: $tail_entity})
                    SET t.type = $tail_type
                    MERGE (h)-[r:RELATES_TO {triple_id: $triple_id}]->(t)
                    SET r.type = $relation,
                        r.confidence = $confidence,
                        r.source = $source,
                        r.expert_verified = $expert_verified,
                        r.created_at = datetime()
                    RETURN h, r, t
                """, {
                    'head_entity': head_entity,
                    'tail_entity': tail_entity,
                    'relation': relation,
                    'triple_id': triple_id,
                    'confidence': confidence,
                    'source': source,
                    'head_type': head_type,
                    'tail_type': tail_type,
                    'expert_verified': expert_verified
                })
                return result.single()
        except Exception as e:
            print(f"创建三元组失败: {e}")
            return None
    
    def get_all_triples(self, limit=100):
        """获取所有三元组"""
        if not self.connected:
            return []
            
        try:
            with self.driver.session() as session:
                result = session.run("""
                    MATCH (h:Entity)-[r:RELATES_TO]->(t:Entity)
                    RETURN h.name as head, r.type as relation, t.name as tail,
                           r.confidence as confidence, r.source as source
                    LIMIT $limit
                """, {'limit': limit})
                return [record.data() for record in result]
        except Exception as e:
            print(f"获取三元组失败: {e}")
            return []
    
    def get_entity_relations(self, entity_name):
        """获取指定实体的所有关系"""
        if not self.connected:
            return []
            
        try:
            with self.driver.session() as session:
                result = session.run("""
                    MATCH (e:Entity {name: $entity_name})-[r:RELATES_TO]-(related:Entity)
                    RETURN e.name as entity, r.type as relation, 
                           related.name as related_entity,
                           type(r) as rel_type,
                           CASE WHEN startNode(r) = e THEN 'outgoing' ELSE 'incoming' END as direction
                """, {'entity_name': entity_name})
                return [record.data() for record in result]
        except Exception as e:
            print(f"获取实体关系失败: {e}")
            return []
    
    def get_graph_data(self, limit=100):
        """
        获取图谱数据用于可视化
        返回节点和边的列表
        """
        if not self.connected:
            return {'nodes': [], 'edges': []}
            
        try:
            with self.driver.session() as session:
                # 获取节点
                nodes_result = session.run("""
                    MATCH (e:Entity)
                    RETURN DISTINCT e.name as id, e.name as name, 
                           e.type as type
                    LIMIT $limit
                """, {'limit': limit})
                nodes = [{
                    'id': record['id'],
                    'name': record['name'],
                    'type': record['type'] or 'unknown'
                } for record in nodes_result]
                
                # 获取关系
                edges_result = session.run("""
                    MATCH (h:Entity)-[r:RELATES_TO]->(t:Entity)
                    RETURN h.name as source, t.name as target, 
                           r.type as relation, r.confidence as confidence
                    LIMIT $limit
                """, {'limit': limit})
                edges = [{
                    'source': record['source'],
                    'target': record['target'],
                    'relation': record['relation'],
                    'confidence': record['confidence']
                } for record in edges_result]
                
                return {'nodes': nodes, 'edges': edges}
        except Exception as e:
            print(f"获取图谱数据失败: {e}")
            return {'nodes': [], 'edges': []}
    
    def search_entities(self, keyword, entity_type=None):
        """搜索实体"""
        if not self.connected:
            return []
            
        try:
            with self.driver.session() as session:
                if entity_type:
                    result = session.run("""
                        MATCH (e:Entity)
                        WHERE e.name CONTAINS $keyword AND e.type = $entity_type
                        RETURN e.name as name, e.type as type
                        LIMIT 20
                    """, {'keyword': keyword, 'entity_type': entity_type})
                else:
                    result = session.run("""
                        MATCH (e:Entity)
                        WHERE e.name CONTAINS $keyword
                        RETURN e.name as name, e.type as type
                        LIMIT 20
                    """, {'keyword': keyword})
                return [record.data() for record in result]
        except Exception as e:
            print(f"搜索实体失败: {e}")
            return []
    
    def get_entity_by_type(self, entity_type, limit=50):
        """按类型获取实体"""
        if not self.connected:
            return []
            
        try:
            with self.driver.session() as session:
                result = session.run("""
                    MATCH (e:Entity)
                    WHERE e.type = $entity_type
                    RETURN e.name as name, e.type as type
                    LIMIT $limit
                """, {'entity_type': entity_type, 'limit': limit})
                return [record.data() for record in result]
        except Exception as e:
            print(f"按类型获取实体失败: {e}")
            return []
    
    def get_verified_triples(self, limit=100):
        """获取经过专家验证的三元组"""
        if not self.connected:
            return []
            
        try:
            with self.driver.session() as session:
                result = session.run("""
                    MATCH (h:Entity)-[r:RELATES_TO]->(t:Entity)
                    WHERE r.expert_verified = true
                    RETURN h.name as head, r.type as relation, t.name as tail,
                           r.confidence as confidence, r.source as source
                    LIMIT $limit
                """, {'limit': limit})
                return [record.data() for record in result]
        except Exception as e:
            print(f"获取验证三元组失败: {e}")
            return []
    
    def verify_triple(self, triple_id):
        """标记三元组为专家验证"""
        if not self.connected:
            return False
            
        try:
            with self.driver.session() as session:
                session.run("""
                    MATCH ()-[r:RELATES_TO {triple_id: $triple_id}]->()
                    SET r.expert_verified = true
                """, {'triple_id': triple_id})
                print(f"标记三元组为专家验证: {triple_id}")
                return True
        except Exception as e:
            print(f"标记验证失败: {e}")
            return False
    
    def get_statistics(self):
        """获取图谱统计信息"""
        if not self.connected:
            return {'node_count': 0, 'edge_count': 0, 'relation_types': []}
            
        try:
            with self.driver.session() as session:
                # 统计节点数量
                nodes_result = session.run("""
                    MATCH (e:Entity) 
                    RETURN count(DISTINCT e) as node_count
                """)
                node_count = nodes_result.single()['node_count']
                
                # 统计关系数量
                edges_result = session.run("""
                    MATCH ()-[r:RELATES_TO]->() 
                    RETURN count(r) as edge_count
                """)
                edge_count = edges_result.single()['edge_count']
                
                # 统计关系类型
                relation_types_result = session.run("""
                    MATCH ()-[r:RELATES_TO]->() 
                    RETURN r.type as type, count(r) as count
                    ORDER BY count DESC
                    LIMIT 10
                """)
                relation_types = [record.data() for record in relation_types_result]
                
                return {
                    'node_count': node_count,
                    'edge_count': edge_count,
                    'relation_types': relation_types
                }
        except Exception as e:
            print(f"获取统计信息失败: {e}")
            return {'node_count': 0, 'edge_count': 0, 'relation_types': []}
    
    def delete_all(self):
        """删除所有数据（慎用）"""
        if not self.connected:
            print("Neo4j未连接，跳过删除操作")
            return
            
        try:
            with self.driver.session() as session:
                session.run("MATCH (n) DETACH DELETE n")
                print("已清空图数据库中的所有数据")
        except Exception as e:
            print(f"删除数据失败: {e}")
    
    def delete_triple(self, triple_id):
        """从Neo4j中删除指定的三元组"""
        if not self.connected:
            print("Neo4j未连接，跳过删除操作")
            return False
            
        try:
            with self.driver.session() as session:
                session.run("""
                    MATCH ()-[r:RELATES_TO {triple_id: $triple_id}]->()
                    DELETE r
                """, {'triple_id': triple_id})
                print(f"从Neo4j删除三元组: {triple_id}")
                return True
        except Exception as e:
            print(f"从Neo4j删除三元组失败: {e}")
            return False


# 全局Neo4j管理器实例
neo4j_manager = Neo4jManager()


def init_neo4j():
    """初始化Neo4j连接"""
    try:
        if neo4j_manager.connect():
            neo4j_manager.init_schema()
            return True
        return False
    except Exception as e:
        print(f"初始化Neo4j失败: {e}")
        return False


def sync_triple_to_neo4j(triple_data):
    """
    同步三元组到Neo4j
    
    Args:
        triple_data: 包含head_entity, relation, tail_entity等字段的字典
    """
    try:
        result = neo4j_manager.create_triple(
            head_entity=triple_data.get('head_entity'),
            relation=triple_data.get('relation'),
            tail_entity=triple_data.get('tail_entity'),
            triple_id=triple_data.get('id'),
            confidence=triple_data.get('confidence', 0.0),
            source=triple_data.get('source')
        )
        return result is not None
    except Exception as e:
        print(f"同步三元组到Neo4j失败: {e}")
        return False
