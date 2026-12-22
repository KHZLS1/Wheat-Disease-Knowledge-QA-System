import json
import os

class KnowledgeBase:
    """本地权威知识库管理类"""
    
    def __init__(self, data_dir='data'):
        """
        初始化知识库
        
        Args:
            data_dir: 数据文件目录
        """
        self.data_dir = data_dir
        current_file = os.path.abspath(__file__)
        project_root = os.path.dirname(os.path.dirname(os.path.dirname(current_file)))
        self.base_path = os.path.join(project_root, data_dir)
        self.knowledge = {}
        self.load_all_knowledge()
    
    def load_json_file(self, filename):
        """
        读取JSON文件
        
        Args:
            filename: 文件名
        
        Returns:
            dict: 文件内容
        """
        file_path = os.path.join(self.base_path, filename)
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception as e:
            print(f"读取文件 {filename} 失败: {e}")
            return {}
    
    def load_all_knowledge(self):
        """
        加载所有知识库文件
        """
        # 加载小麦病害防治权威知识库
        self.knowledge['authorized_knowledge'] = self.load_json_file('wheat_disease_authorized_knowledge.json')
        
        # 加载小麦病害专业术语规范表
        self.knowledge['terminology'] = self.load_json_file('wheat_disease_terminology.json')
        
        # 加载禁限用农药名录
        self.knowledge['banned_pesticides'] = self.load_json_file('banned_pesticides.json')
        
        # 加载矛盾模式库
        self.knowledge['contradiction_patterns'] = self.load_json_file('contradiction_patterns.json')
    
    def get_disease_info(self, disease_name):
        """
        获取病害信息
        
        Args:
            disease_name: 病害名称
        
        Returns:
            dict: 病害信息
        """
        diseases = self.knowledge.get('authorized_knowledge', {}).get('diseases', [])
        for disease in diseases:
            if disease['name'] == disease_name:
                return disease
        return None
    
    def get_terminology(self, common_name):
        """
        获取专业术语
        
        Args:
            common_name: 常见名称
        
        Returns:
            dict: 术语信息
        """
        terminologies = self.knowledge.get('terminology', {}).get('terminology', [])
        for term in terminologies:
            if term['common_name'] == common_name:
                return term
        return None
    
    def is_pesticide_banned(self, pesticide_name):
        """
        检查农药是否被禁用
        
        Args:
            pesticide_name: 农药名称
        
        Returns:
            dict: 农药信息，如果被禁用返回详细信息，否则返回None
        """
        pesticides = self.knowledge.get('banned_pesticides', {}).get('pesticides', [])
        for pesticide in pesticides:
            if pesticide['name'] == pesticide_name:
                return pesticide
        return None
    
    def get_contradiction_patterns(self):
        """
        获取矛盾模式库
        
        Returns:
            list: 矛盾模式列表
        """
        return self.knowledge.get('contradiction_patterns', {}).get('patterns', [])
    
    def check_contradictions(self, triple):
        """
        检查三元组是否存在矛盾
        
        Args:
            triple: 三元组字典，包含head_entity, relation, tail_entity
        
        Returns:
            list: 矛盾信息列表
        """
        contradictions = []
        patterns = self.get_contradiction_patterns()
        
        # 这里可以根据具体的三元组内容和矛盾模式进行检查
        # 示例实现，实际应用中需要更详细的逻辑
        for pattern in patterns:
            # 简单的示例检查逻辑
            if '农药' in triple.get('relation', ''):
                # 检查是否使用禁用农药
                if self.is_pesticide_banned(triple.get('tail_entity', '')):
                    contradictions.append({
                        'pattern_id': pattern['id'],
                        'pattern_name': pattern['name'],
                        'description': pattern['description'],
                        'severity': pattern['severity']
                    })
        
        return contradictions
    
    def get_recommended_pesticides(self, disease_name):
        """
        获取推荐农药
        
        Args:
            disease_name: 病害名称
        
        Returns:
            list: 推荐农药列表
        """
        disease_info = self.get_disease_info(disease_name)
        if disease_info:
            return disease_info.get('recommended_pesticides', [])
        return []

# 全局知识库实例
knowledge_base = KnowledgeBase()