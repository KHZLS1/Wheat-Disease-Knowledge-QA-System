"""
三元组去重服务模块
用于清理数据库中的重复三元组数据
"""
from app.models import Triple, Disease, Evaluation
from app import db
from datetime import datetime


class DeduplicationService:
    """三元组去重服务"""
    
    def __init__(self):
        self.dedup_stats = {
            'total_triples': 0,
            'unique_triples': 0,
            'duplicates_removed': 0,
            'duplicates_found': 0,
            'processing_time': None
        }
    
    def find_duplicates(self):
        """
        查找所有重复的三元组
        
        Returns:
            dict: 包含重复信息的结果字典
        """
        start_time = datetime.now()
        
        # 获取所有三元组
        all_triples = Triple.query.all()
        total_count = len(all_triples)
        
        print(f"开始查找重复三元组，共有 {total_count} 个三元组")
        
        # 使用字典记录已见过的三元组（基于head_entity + relation + tail_entity）
        seen = {}
        duplicates = []
        duplicate_ids_to_remove = []
        
        for triple in all_triples:
            # 创建唯一键：头实体+关系+尾实体
            key = f"{triple.head_entity}|{triple.relation}|{triple.tail_entity}"
            
            if key in seen:
                # 发现重复
                duplicates.append({
                    'id': triple.id,
                    'head_entity': triple.head_entity,
                    'relation': triple.relation,
                    'tail_entity': triple.tail_entity,
                    'original_id': seen[key]['id'],
                    'source': triple.source,
                    'created_at': str(triple.created_at) if triple.created_at else None
                })
                duplicate_ids_to_remove.append(triple.id)
                
                # 保留创建时间较早的那个
                if (seen[key]['created_at'] and triple.created_at and 
                    triple.created_at < seen[key]['created_at']):
                    # 当前这个更早，替换保留的ID
                    duplicate_ids_to_remove.remove(seen[key]['id'])
                    duplicate_ids_to_remove.append(seen[key]['id'])
                    seen[key] = {
                        'id': triple.id,
                        'created_at': triple.created_at
                    }
            else:
                seen[key] = {
                    'id': triple.id,
                    'created_at': triple.created_at
                }
        
        processing_time = (datetime.now() - start_time).total_seconds()
        
        self.dedup_stats['total_triples'] = total_count
        self.dedup_stats['unique_triples'] = len(seen)
        self.dedup_stats['duplicates_found'] = len(duplicates)
        self.dedup_stats['processing_time'] = processing_time
        
        result = {
            'success': True,
            'stats': self.dedup_stats.copy(),
            'duplicates': duplicates[:50],  # 只返回前50个示例
            'duplicate_ids': duplicate_ids_to_remove,
            'message': f"找到 {len(duplicates)} 个重复三元组"
        }
        
        print(f"查找完成: {result['message']}")
        return result
    
    def remove_duplicates(self, dry_run=False):
        """
        移除重复的三元组
        
        Args:
            dry_run: 如果为True，只模拟删除不实际执行
        
        Returns:
            dict: 去重结果统计
        """
        start_time = datetime.now()
        
        # 先查找重复项
        dup_result = self.find_duplicates()
        duplicate_ids = dup_result.get('duplicate_ids', [])
        
        if not duplicate_ids:
            return {
                'success': True,
                'removed_count': 0,
                'message': "没有发现重复的三元组",
                'dry_run': dry_run
            }
        
        removed_count = 0
        
        if not dry_run:
            try:
                # 删除重复的三元组及其关联的评估数据
                for triple_id in duplicate_ids:
                    # 先删除关联的评估记录
                    Evaluation.query.filter_by(triple_id=triple_id).delete()
                    
                    # 再删除三元组本身
                    triple = Triple.query.get(triple_id)
                    if triple:
                        db.session.delete(triple)
                        removed_count += 1
                
                db.session.commit()
                
                # 同步Neo4j中的变化
                try:
                    from app.utils.sync_service import sync_service
                    sync_service.sync_sqlite_to_neo4j()
                except Exception as e:
                    print(f"同步到Neo4j失败: {e}")
                
                print(f"成功移除 {removed_count} 个重复三元组")
                
            except Exception as e:
                db.session.rollback()
                print(f"移除重复三元组失败: {e}")
                return {
                    'success': False,
                    'removed_count': 0,
                    'error': str(e),
                    'dry_run': dry_run
                }
        else:
            removed_count = len(duplicate_ids)
            print(f"[预览模式] 将移除 {removed_count} 个重复三元组")
        
        processing_time = (datetime.now() - start_time).total_seconds()
        
        return {
            'success': True,
            'removed_count': removed_count,
            'stats': {
                'before_total': self.dedup_stats['total_triples'],
                'after_total': self.dedup_stats['total_triples'] - removed_count,
                'duplicates_removed': removed_count,
                'processing_time': processing_time
            },
            'dry_run': dry_run,
            'message': f"成功移除 {removed_count} 个重复三元组" if not dry_run else f"将移除 {removed_count} 个重复三元组（预览）"
        }
    
    def get_duplicate_statistics(self):
        """
        获取重复数据的统计信息
        
        Returns:
            dict: 统计信息
        """
        # 查找重复但不删除
        result = self.find_duplicates()
        
        # 按关系类型分组统计
        relation_counts = {}
        for dup in result.get('duplicates', []):
            rel = dup['relation']
            relation_counts[rel] = relation_counts.get(rel, 0) + 1
        
        # 排序
        sorted_relations = sorted(
            relation_counts.items(), 
            key=lambda x: x[1], 
            reverse=True
        )[:10]
        
        return {
            'total_triples': result['stats']['total_triples'],
            'unique_triples': result['stats']['unique_triples'],
            'duplicates_found': result['stats']['duplicates_found'],
            'duplication_rate': round(
                (result['stats']['duplicates_found'] / max(result['stats']['total_triples'], 1)) * 100, 
                2
            ),
            'top_duplicate_relations': [
                {'relation': rel, 'count': count} 
                for rel, count in sorted_relations
            ],
            'sample_duplicates': result.get('duplicates', [])[:10]
        }


# 全局去重服务实例
dedup_service = DeduplicationService()


def get_deduplication_stats():
    """获取去重统计信息"""
    return dedup_service.get_duplicate_statistics()


def preview_deduplication():
    """预览去重结果（不实际删除）"""
    return dedup_service.remove_duplicates(dry_run=True)


def execute_deduplication():
    """执行去重操作"""
    return dedup_service.remove_duplicates(dry_run=False)
