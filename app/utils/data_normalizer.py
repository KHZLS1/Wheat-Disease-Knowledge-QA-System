import re
import jieba
from collections import defaultdict

class DataNormalizer:
    def __init__(self):
        # 初始化标准化词典
        self.disease_normalization = {
            '白粉病': '小麦白粉病',
            '赤霉病': '小麦赤霉病',
            '条锈病': '小麦条锈病',
            '纹枯病': '小麦纹枯病',
            '全蚀病': '小麦全蚀病',
            '叶锈病': '小麦叶锈病',
            '秆锈病': '小麦秆锈病',
            '黑穗病': '小麦黑穗病',
            '病毒病': '小麦病毒病',
            '黄矮病': '小麦黄矮病',
            '丛矮病': '小麦丛矮病',
            '根腐病': '小麦根腐病',
            '颖枯病': '小麦颖枯病',
            '叶枯病': '小麦叶枯病'
        }
        
        self.relation_normalization = {
            '症状表现': '症状',
            '主要症状': '症状',
            '典型症状': '症状',
            '病状': '症状',
            '病变': '症状',
            '发病规律': '发病条件',
            '流行条件': '发病条件',
            '防治方法': '防治措施',
            '防治技术': '防治措施',
            '发病时间': '发病时期',
            '发生时期': '发病时期',
            '侵染时期': '发病时期',
            '发生地区': '分布范围',
            '主要分布': '分布范围'
        }
        
        # 同义词词典
        self.synonyms = {
            '症状': ['表现', '特征', '病状', '病变'],
            '防治': ['预防', '治疗', '控制', '管理'],
            '发病': ['发生', '出现', '产生'],
            '温度': ['气温', '温度条件'],
            '湿度': ['潮湿', '湿度条件', '相对湿度'],
            '喷施': ['喷洒', '喷雾', '施用'],
            '选用': ['选择', '使用', '采用']
        }
        
        # 停用词
        self.stop_words = set(['的', '了', '在', '是', '我', '有', '和', '就', '不', '人', '都', '一', '一个', '上', '也', '很', '到', '说', '要', '去', '你', '会', '着', '没有', '看', '好', '自己', '这'])
    
    def normalize_triple(self, triple):
        """标准化三元组"""
        if not triple:
            return None
        
        normalized_triple = {
            'head_entity': self.normalize_disease(triple.get('head_entity', '')),
            'relation': self.normalize_relation(triple.get('relation', '')),
            'tail_entity': self.normalize_tail_entity(triple.get('tail_entity', ''))
        }
        
        # 过滤无效三元组
        if not all(normalized_triple.values()):
            return None
        
        return normalized_triple
    
    def normalize_disease(self, disease):
        """标准化病害名称"""
        if not disease:
            return ''
        
        # 去除空格
        disease = disease.strip()
        
        # 标准化病害名称
        for key, value in self.disease_normalization.items():
            if key in disease:
                return value
        
        # 处理复合病害名称
        if '小麦' in disease and '病' in disease:
            return disease
        
        return disease
    
    def normalize_relation(self, relation):
        """标准化关系"""
        if not relation:
            return ''
        
        # 去除空格
        relation = relation.strip()
        
        # 标准化关系
        for key, value in self.relation_normalization.items():
            if key in relation:
                return value
        
        return relation
    
    def normalize_tail_entity(self, tail_entity):
        """标准化尾实体"""
        if not tail_entity:
            return ''
        
        # 去除空格
        tail_entity = tail_entity.strip()
        
        # 去除标点符号
        tail_entity = re.sub(r'[，,。；;！!？?：:]', '', tail_entity)
        
        # 分词并过滤停用词
        words = jieba.cut(tail_entity)
        filtered_words = [word for word in words if word not in self.stop_words]
        tail_entity = ''.join(filtered_words)
        
        # 限制长度
        if len(tail_entity) > 100:
            tail_entity = tail_entity[:100]
        
        return tail_entity
    
    def clean_text(self, text):
        """清洗文本"""
        if not text:
            return ''
        
        # 去除多余的空格
        text = re.sub(r'\s+', ' ', text)
        
        # 去除特殊字符
        text = re.sub(r'[\r\n\t]', ' ', text)
        
        # 去除多余的标点符号
        text = re.sub(r'[，,。；;！!？?：:]{2,}', lambda m: m.group(0)[0], text)
        
        # 去除首尾空格
        text = text.strip()
        
        return text
    
    def correct_spelling(self, text):
        """拼写纠错"""
        if not text:
            return ''
        
        # 简单的拼写纠错规则
        corrections = {
            '白粉病': ['白fen病', '白份病'],
            '赤霉病': ['赤mei病', '赤酶病'],
            '条锈病': ['条xiu病', '条诱病'],
            '纹枯病': ['纹ku病', '文枯病'],
            '全蚀病': ['全shi病', '全食病'],
            '叶锈病': ['叶xiu病', '叶诱病'],
            '秆锈病': ['秆xiu病', '杆锈病'],
            '黑穗病': ['黑sui病', '黑惠病'],
            '病毒病': ['bing毒病', '病度病'],
            '黄矮病': ['黄ai病', '黄矮bing'],
            '丛矮病': ['丛ai病', '丛矮bing'],
            '根腐病': ['根fu病', '根俯病'],
            '颖枯病': ['颖ku病', '颖枯bing'],
            '叶枯病': ['叶ku病', '叶枯bing']
        }
        
        for correct, incorrects in corrections.items():
            for incorrect in incorrects:
                if incorrect in text:
                    text = text.replace(incorrect, correct)
        
        return text
    
    def normalize_batch(self, triples):
        """批量标准化三元组"""
        normalized_triples = []
        
        for triple in triples:
            normalized_triple = self.normalize_triple(triple)
            if normalized_triple:
                normalized_triples.append(normalized_triple)
        
        # 去重
        normalized_triples = self._deduplicate_triples(normalized_triples)
        
        return normalized_triples
    
    def _deduplicate_triples(self, triples):
        """去重三元组"""
        seen = set()
        unique_triples = []
        
        for triple in triples:
            key = (triple['head_entity'], triple['relation'], triple['tail_entity'])
            if key not in seen:
                seen.add(key)
                unique_triples.append(triple)
        
        return unique_triples
    
    def enhance_normalization(self, triple):
        """增强版标准化"""
        # 基础标准化
        normalized_triple = self.normalize_triple(triple)
        
        if not normalized_triple:
            return None
        
        # 基于语义的增强
        enhanced_triple = self._semantic_enhancement(normalized_triple)
        
        return enhanced_triple
    
    def _semantic_enhancement(self, triple):
        """基于语义的增强"""
        # 处理同义词
        for key, synonyms in self.synonyms.items():
            for synonym in synonyms:
                if synonym in triple['tail_entity']:
                    triple['tail_entity'] = triple['tail_entity'].replace(synonym, key)
        
        # 标准化数值表达
        triple['tail_entity'] = self._normalize_numeric_expressions(triple['tail_entity'])
        
        return triple
    
    def _normalize_numeric_expressions(self, text):
        """标准化数值表达"""
        # 处理温度范围
        temperature_pattern = r'([0-9]+)[-~]([0-9]+)度'
        text = re.sub(temperature_pattern, r'\1-\2摄氏度', text)
        
        # 处理湿度范围
        humidity_pattern = r'([0-9]+)[-~]([0-9]+)%'
        text = re.sub(humidity_pattern, r'\1-\2%湿度', text)
        
        return text
