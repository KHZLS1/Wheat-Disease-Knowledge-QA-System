from app import db
from app.models import Disease, Triple, Evaluation, Source
from app.utils.cache import cached, CacheManager

class DataAccess:
    @staticmethod
    def get_disease_by_name(name):
        """根据名称获取病害信息"""
        return Disease.query.filter_by(name=name).first()
    
    @staticmethod
    def get_triples_by_disease(disease_id):
        """获取指定病害的所有三元组"""
        return Triple.query.filter_by(disease_id=disease_id).all()
    
    @staticmethod
    def get_triples_by_head_entity(head_entity):
        """根据头实体获取三元组"""
        return Triple.query.filter_by(head_entity=head_entity).all()
    
    @staticmethod
    def search_triples(keyword):
        """根据关键词搜索三元组"""
        return Triple.query.filter(
            (Triple.head_entity.contains(keyword)) |
            (Triple.relation.contains(keyword)) |
            (Triple.tail_entity.contains(keyword))
        ).all()
    
    @staticmethod
    def add_triple(disease_name, head_entity, relation, tail_entity, source="user", confidence=0.0):
        """添加新的三元组"""
        disease = Disease.query.filter_by(name=disease_name).first()
        if not disease:
            disease = Disease(name=disease_name)
            db.session.add(disease)
            db.session.commit()
        
        triple = Triple(
            disease_id=disease.id,
            head_entity=head_entity,
            relation=relation,
            tail_entity=tail_entity,
            source=source,
            confidence=confidence
        )
        db.session.add(triple)
        db.session.commit()
        
        # 清除相关缓存
        CacheManager.invalidate_function('get_disease_by_name')
        CacheManager.invalidate_function('get_triples_by_disease')
        CacheManager.invalidate_function('get_triples_by_head_entity')
        CacheManager.invalidate_function('search_triples')
        
        return triple
    
    @staticmethod
    def add_evaluation(triple_id, rationality, completeness, logical_consistency, overall_quality, explanation):
        """添加评估结果"""
        evaluation = Evaluation(
            triple_id=triple_id,
            rationality=rationality,
            completeness=completeness,
            logical_consistency=logical_consistency,
            overall_quality=overall_quality,
            explanation=explanation
        )
        db.session.add(evaluation)
        db.session.commit()
        return evaluation
    
    @staticmethod
    def get_evaluation_by_triple(triple_id):
        """获取三元组的最新评估结果"""
        return Evaluation.query.filter_by(triple_id=triple_id).order_by(Evaluation.created_at.desc()).first()
    
    @staticmethod
    def get_all_diseases():
        """获取所有病害"""
        return Disease.query.all()
    
    @staticmethod
    def get_disease_by_id(disease_id):
        """根据ID获取病害"""
        return Disease.query.get(disease_id)
    
    @staticmethod
    def update_triple(triple_id, **kwargs):
        """更新三元组"""
        triple = Triple.query.get(triple_id)
        if triple:
            for key, value in kwargs.items():
                setattr(triple, key, value)
            db.session.commit()
            
            # 清除相关缓存
            CacheManager.invalidate_function('get_triples_by_disease')
            CacheManager.invalidate_function('get_triples_by_head_entity')
            CacheManager.invalidate_function('search_triples')
        return triple
    
    @staticmethod
    def delete_triple(triple_id):
        """删除三元组"""
        triple = Triple.query.get(triple_id)
        if triple:
            # 先删除相关的评估结果
            evaluations = Evaluation.query.filter_by(triple_id=triple_id).all()
            for evaluation in evaluations:
                db.session.delete(evaluation)
            # 然后删除三元组
            db.session.delete(triple)
            db.session.commit()
            
            # 清除相关缓存
            CacheManager.invalidate_function('get_triples_by_disease')
            CacheManager.invalidate_function('get_triples_by_head_entity')
            CacheManager.invalidate_function('search_triples')
        return triple
    
    @staticmethod
    def delete_disease(disease_id):
        """删除病害"""
        disease = Disease.query.get(disease_id)
        if disease:
            # 先删除与该病害相关的所有三元组及其评估结果
            triples = Triple.query.filter_by(disease_id=disease_id).all()
            for triple in triples:
                # 删除三元组的评估结果
                evaluations = Evaluation.query.filter_by(triple_id=triple.id).all()
                for evaluation in evaluations:
                    db.session.delete(evaluation)
                # 删除三元组
                db.session.delete(triple)
            # 然后删除病害
            db.session.delete(disease)
            db.session.commit()
            # 更新三元组总数
            DataAccess.update_total_triples()
            
            # 清除相关缓存
            CacheManager.invalidate_function('get_disease_by_name')
            CacheManager.invalidate_function('get_triples_by_disease')
            CacheManager.invalidate_function('get_triples_by_head_entity')
            CacheManager.invalidate_function('search_triples')
            CacheManager.invalidate_function('get_all_diseases')
        return disease
    
    @staticmethod
    def get_system_stats():
        """获取系统统计信息，并确保 total_triples 与实际三元组数保持同步。"""
        from app.models import SystemStats
        stats = SystemStats.query.first()
        actual_triples = Triple.query.count()
        if not stats:
            stats = SystemStats(
                total_triples=actual_triples,
                audit_count=0
            )
            db.session.add(stats)
            db.session.commit()
        elif stats.total_triples != actual_triples:
            stats.total_triples = actual_triples
            db.session.commit()
        return stats
    
    @staticmethod
    def update_audit_count():
        """增加稽核次数"""
        from app.models import SystemStats
        stats = SystemStats.query.first()
        if stats:
            stats.audit_count += 1
            db.session.commit()
            # 清除相关缓存
            CacheManager.invalidate_function('get_system_stats')
        return stats
    
    @staticmethod
    def update_total_triples():
        """更新三元组总数"""
        from app.models import SystemStats
        stats = SystemStats.query.first()
        if stats:
            total = Triple.query.count()
            stats.total_triples = total
            db.session.commit()
            # 清除相关缓存
            CacheManager.invalidate_function('get_system_stats')
        return stats