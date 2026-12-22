"""
数据同步服务模块
实现SQLite和Neo4j之间的双向数据同步
"""
from app.models import Triple, Disease
from app.utils.neo4j_manager import neo4j_manager
from app import db
from datetime import datetime
import threading
import time


class DatabaseSyncService:
    """数据库同步服务"""
    
    def __init__(self):
        self.sync_lock = threading.Lock()
        self.last_sync_time = None
        self.sync_status = {
            'sqlite_count': 0,
            'neo4j_count': 0,
            'last_sync': None,
            'syncing': False
        }
    
    def sync_sqlite_to_neo4j(self, batch_size=100):
        """
        将SQLite中的数据同步到Neo4j
        
        Args:
            batch_size: 每批处理的数据量
        
        Returns:
            dict: 同步结果统计
        """
        with self.sync_lock:
            self.sync_status['syncing'] = True
            result = {
                'success': False,
                'synced_count': 0,
                'error_count': 0,
                'message': ''
            }
            
            try:
                print("开始同步SQLite数据到Neo4j...")
                
                # 获取SQLite中所有三元组
                triples = Triple.query.all()
                total_count = len(triples)
                
                print(f"SQLite中共有 {total_count} 个三元组需要同步")
                
                # 清空Neo4j中的现有数据（可选，根据需求决定）
                # neo4j_manager.delete_all()
                
                synced_count = 0
                error_count = 0
                
                # 分批处理
                for i in range(0, total_count, batch_size):
                    batch = triples[i:i+batch_size]
                    
                    for triple in batch:
                        try:
                            # 同步到Neo4j
                            neo4j_manager.create_triple(
                                head_entity=triple.head_entity,
                                relation=triple.relation,
                                tail_entity=triple.tail_entity,
                                triple_id=triple.id,
                                confidence=triple.confidence or 0.0,
                                source=triple.source
                            )
                            synced_count += 1
                        except Exception as e:
                            print(f"同步三元组失败 (ID={triple.id}): {e}")
                            error_count += 1
                    
                    # 每批次完成后打印进度
                    print(f"已同步: {synced_count}/{total_count}")
                
                result['success'] = True
                result['synced_count'] = synced_count
                result['error_count'] = error_count
                result['message'] = f"成功同步 {synced_count} 个三元组，失败 {error_count} 个"
                
                # 更新同步状态
                self.last_sync_time = datetime.now()
                self.sync_status['last_sync'] = self.last_sync_time.isoformat()
                self.sync_status['sqlite_count'] = total_count
                
                # 更新Neo4j统计
                stats = neo4j_manager.get_statistics()
                self.sync_status['neo4j_count'] = stats.get('edge_count', 0)
                
                print(f"同步完成: {result['message']}")
                
            except Exception as e:
                result['message'] = f"同步失败: {str(e)}"
                print(f"同步过程出错: {e}")
            finally:
                self.sync_status['syncing'] = False
            
            return result
    
    def sync_single_triple(self, triple_id):
        """
        同步单个三元组到Neo4j
        
        Args:
            triple_id: 三元组ID
        
        Returns:
            bool: 是否成功
        """
        if not neo4j_manager.connected:
            return False
        try:
            from app import app
            with app.app_context():
                triple = db.session.get(Triple, triple_id)
                if not triple:
                    print(f"三元组不存在: {triple_id}")
                    return False
                
                # 同步到Neo4j
                neo4j_manager.create_triple(
                    head_entity=triple.head_entity,
                    relation=triple.relation,
                    tail_entity=triple.tail_entity,
                    triple_id=triple.id,
                    confidence=triple.confidence or 0.0,
                    source=triple.source
                )
                
                print(f"成功同步三元组到Neo4j: {triple.head_entity} - {triple.relation} - {triple.tail_entity}")
                return True
            
        except Exception as e:
            print(f"同步单个三元组失败: {e}")
            return False
    
    def delete_from_neo4j(self, triple_id):
        """
        从Neo4j中删除三元组
        
        Args:
            triple_id: 三元组ID
        
        Returns:
            bool: 是否成功
        """
        try:
            return neo4j_manager.delete_triple(triple_id)
        except Exception as e:
            print(f"从Neo4j删除三元组失败: {e}")
            return False
    
    def update_in_neo4j(self, triple_id):
        """
        在Neo4j中更新三元组
        
        Args:
            triple_id: 三元组ID
        
        Returns:
            bool: 是否成功
        """
        try:
            # 先删除旧的关系
            self.delete_from_neo4j(triple_id)
            # 然后重新创建
            return self.sync_single_triple(triple_id)
        except Exception as e:
            print(f"在Neo4j中更新三元组失败: {e}")
            return False
    
    def get_sync_status(self):
        """
        获取同步状态
        
        Returns:
            dict: 同步状态信息
        """
        try:
            # 获取SQLite中的数量
            sqlite_count = Triple.query.count()
            
            # 获取Neo4j中的数量
            stats = neo4j_manager.get_statistics()
            neo4j_count = stats.get('edge_count', 0)
            
            self.sync_status['sqlite_count'] = sqlite_count
            self.sync_status['neo4j_count'] = neo4j_count
            
            # 检查是否同步
            is_synced = sqlite_count == neo4j_count and sqlite_count > 0
            
            return {
                'sqlite_count': sqlite_count,
                'neo4j_count': neo4j_count,
                'is_synced': is_synced,
                'last_sync': self.sync_status['last_sync'],
                'syncing': self.sync_status['syncing']
            }
        except Exception as e:
            print(f"获取同步状态失败: {e}")
            return {
                'sqlite_count': 0,
                'neo4j_count': 0,
                'is_synced': False,
                'last_sync': None,
                'syncing': False,
                'error': str(e)
            }
    
    def check_and_sync(self):
        """
        检查并同步数据
        如果两个数据库不一致，则进行同步
        """
        status = self.get_sync_status()
        
        if not status['is_synced'] and not status['syncing']:
            print(f"检测到数据不一致，SQLite: {status['sqlite_count']}, Neo4j: {status['neo4j_count']}")
            print("开始自动同步...")
            return self.sync_sqlite_to_neo4j()
        
        return {'success': True, 'message': '数据已同步'}


# 全局同步服务实例
sync_service = DatabaseSyncService()


def init_sync_service():
    """初始化同步服务"""
    print("初始化数据库同步服务...")
    # 检查并同步数据
    result = sync_service.check_and_sync()
    print(f"同步服务初始化完成: {result}")
    return result


def sync_triple_create(triple_id):
    """
    同步新创建的三元组
    
    Args:
        triple_id: 新创建的三元组ID
    """
    return sync_service.sync_single_triple(triple_id)


def sync_triple_update(triple_id):
    """
    同步更新的三元组
    
    Args:
        triple_id: 更新的三元组ID
    """
    return sync_service.update_in_neo4j(triple_id)


def sync_triple_delete(triple_id):
    """
    同步删除的三元组
    
    Args:
        triple_id: 删除的三元组ID
    """
    return sync_service.delete_from_neo4j(triple_id)
