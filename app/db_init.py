from app import app, db
from app.models import Disease, Triple, Evaluation, Source

def init_database():
    with app.app_context():
        # 创建所有表
        db.create_all()
        
        # 初始化一些基础数据
        initialize_basic_data()

def initialize_basic_data():
    # 检查是否已有数据
    if Disease.query.count() > 0:
        return
    
    # 初始化常见小麦病害
    diseases = [
        {"name": "小麦白粉病", "description": "由白粉菌引起的小麦常见病害"},
        {"name": "小麦赤霉病", "description": "由赤霉菌引起的小麦穗部病害"},
        {"name": "小麦锈病", "description": "包括条锈病、叶锈病和秆锈病"},
        {"name": "小麦纹枯病", "description": "由纹枯菌引起的小麦基部病害"},
        {"name": "小麦全蚀病", "description": "由全蚀病菌引起的小麦根部病害"}
    ]
    
    for disease_data in diseases:
        disease = Disease(**disease_data)
        db.session.add(disease)
    
    db.session.commit()
    
    # 初始化一些基础三元组
    triples = [
        {"disease_name": "小麦白粉病", "head_entity": "小麦白粉病", "relation": "症状", "tail_entity": "叶片出现白色粉状霉层", "source": "本地数据库", "confidence": 0.95},
        {"disease_name": "小麦白粉病", "head_entity": "小麦白粉病", "relation": "发病条件", "tail_entity": "温暖湿润环境，气温15-20摄氏度", "source": "本地数据库", "confidence": 0.90},
        {"disease_name": "小麦白粉病", "head_entity": "小麦白粉病", "relation": "防治措施", "tail_entity": "选用抗病品种，合理密植，发病初期喷施三唑酮", "source": "本地数据库", "confidence": 0.92},
        {"disease_name": "小麦赤霉病", "head_entity": "小麦赤霉病", "relation": "症状", "tail_entity": "穗部出现红色霉层，籽粒皱缩", "source": "本地数据库", "confidence": 0.93},
        {"disease_name": "小麦赤霉病", "head_entity": "小麦赤霉病", "relation": "发病条件", "tail_entity": "花期多雨高湿，气温20-25摄氏度", "source": "本地数据库", "confidence": 0.88},
        {"disease_name": "小麦赤霉病", "head_entity": "小麦赤霉病", "relation": "防治措施", "tail_entity": "花期喷施多菌灵，合理施肥", "source": "本地数据库", "confidence": 0.90}
    ]
    
    for triple_data in triples:
        disease = Disease.query.filter_by(name=triple_data["disease_name"]).first()
        if disease:
            triple = Triple(
                disease_id=disease.id,
                head_entity=triple_data["head_entity"],
                relation=triple_data["relation"],
                tail_entity=triple_data["tail_entity"],
                source=triple_data["source"],
                confidence=triple_data["confidence"]
            )
            db.session.add(triple)
    
    db.session.commit()

if __name__ == "__main__":
    init_database()