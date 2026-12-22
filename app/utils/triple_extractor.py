import re
import jieba
import jieba.posseg as pseg
from typing import List, Dict, Tuple, Optional

class AdvancedTripleExtractor:
    """
    增强版三元组提取器
    集成：分词、词性标注、命名实体识别、BERT关系抽取、规则库

    针对小麦病害领域自建了规则库：
      - 病害关键词库（15 种）
      - 关系类型（症状/发病条件/防治措施/推荐药剂等 10 种）
      - 每种关系的正则抽取规则
      - 实体类型分类（disease/pesticide/symptom/method/environment/variety）
    """

    def __init__(self):
        # 初始化Jieba分词
        jieba.initialize()
        
        # 病害关键词库
        self.disease_keywords = {
            '小麦条锈病', '小麦白粉病', '小麦赤霉病', '小麦纹枯病',
            '小麦锈病', '小麦叶锈病', '小麦秆锈病', '小麦黑穗病',
            '小麦全蚀病', '小麦根腐病', '小麦病毒病', '小麦蚜虫',
            '小麦红蜘蛛', '小麦吸浆虫', '小麦黏虫', '小麦麦叶蜂'
        }

        # 关系类型定义
        self.relation_types = {
            '症状': '症状',
            '发病原因': '发病原因',
            '发病条件': '发病条件',
            '防治措施': '防治措施',
            '推荐药剂': '推荐药剂',
            '传播途径': '传播途径',
            '危害部位': '危害部位',
            '发生时期': '发生时期',
            '病原物': '病原物',
            '抗病品种': '抗病品种'
        }

        # 增强版规则库
        self.relation_rules = {
            '症状': [
                (r'(出现|表现为|症状是|症状有|症状为|典型症状)(.*?)(。|；|$)', 2),
                (r'(叶片|茎秆|麦穗|根部|植株)(.*?)(病斑|变色|发黄|枯萎|腐烂)', 2),
            ],
            '发病原因': [
                (r'(导致|引起|造成|诱发)(.*?)', 1),
                (r'(由于|因为)(.*?)(导致|引起)', 2),
            ],
            '发病条件': [
                (r'(适宜温度|适宜湿度|发病条件|发病环境)(.*?)(。|；|$)', 2),
                (r'(温度.*℃|湿度.*%)(.*?)(。|；|$)', 0),
            ],
            '防治措施': [
                (r'(防治措施|防治方法|防治技术)(.*?)(。|；|$)', 2),
                (r'(选用|使用|喷施)(.*?)(防治|控制|预防)', 1),
            ],
            '推荐药剂': [
                (r'(三唑酮|戊唑醇|多菌灵|甲基硫菌灵|吡虫啉)', 0),
                (r'(使用)(.*?)(药剂|农药)', 2),
            ],
            '传播途径': [
                (r'(通过|借助|经)(.*?)传播', 1),
                (r'(气流传播|雨水传播|昆虫传播|种子传播)', 0),
            ],
            '危害部位': [
                (r'(危害|侵害|为害)(叶片|茎秆|麦穗|根部|植株)', 1),
            ],
            '发生时期': [
                (r'(苗期|拔节期|抽穗期|灌浆期|成熟期)', 0),
                (r'(发生在|发生于)(.*?)(时期|阶段)', 2),
            ],
            '病原物': [
                (r'(由)(.*?)(引起|所致)', 1),
                (r'(白粉菌|真菌|细菌|病毒)', 0),
            ],
            '抗病品种': [
                (r'(济麦|鲁麦|农大|郑麦|周麦|西农)\d{2}', 0),
                (r'(抗病品种)(.*?)(品种)', 1),
            ]
        }

        # 实体类型关键词
        self.entity_type_keywords = {
            'disease': ['病', '虫', '害', '锈', '霉', '蚜', '蜘蛛'],
            'pesticide': ['酮', '醇', '灵', '剂', '药', '乳油', '粉剂'],
            'symptom': ['斑', '黄', '枯', '烂', '霉层', '白粉', '锈色'],
            'method': ['防治', '措施', '方法', '技术', '选用', '喷施'],
            'environment': ['温度', '湿度', '条件', '环境', '时期'],
            'variety': ['品种', '小麦', '系', '号']
        }

        # 停用词列表
        self.stop_words = {'的', '了', '是', '在', '和', '有', '我', '他', '她', '它',
                          '这', '那', '这些', '那些', '可以', '可能', '应该', '会',
                          '不', '很', '也', '都', '就', '而', '及', '与', '等', '等'}

        # 尝试加载BERT模型（可选）
        self._init_bert_models()

    def _init_bert_models(self):
        """初始化BERT模型（如果可用）"""
        try:
            from transformers import BertTokenizer, BertForTokenClassification, BertForSequenceClassification
            import torch

            self.bert_available = True
            self.device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')

            # NER模型
            self.ner_tokenizer = BertTokenizer.from_pretrained('bert-base-chinese')
            self.ner_model = BertForTokenClassification.from_pretrained('bert-base-chinese', num_labels=5)
            self.ner_model.to(self.device)

            # 关系抽取模型
            self.relation_tokenizer = BertTokenizer.from_pretrained('bert-base-chinese')
            self.relation_model = BertForSequenceClassification.from_pretrained(
                'bert-base-chinese',
                num_labels=len(self.relation_types)
            )
            self.relation_model.to(self.device)

            # NER标签映射
            self.ner_labels = {0: 'O', 1: 'B-DISEASE', 2: 'I-DISEASE', 3: 'B-ENTITY', 4: 'I-ENTITY'}

            print("✓ BERT模型加载成功")
        except Exception as e:
            print(f"⚠ BERT模型加载失败，将使用规则方法: {e}")
            self.bert_available = False

    def preprocess_text(self, text: str) -> str:
        """
        文本预处理：清洗、去噪、标准化
        """
        if not text:
            return ''

        # 去除HTML标签
        text = re.sub(r'<[^>]+>', '', text)

        # 去除多余空格和换行
        text = re.sub(r'\s+', ' ', text)

        # 去除特殊字符，保留中文、数字、英文和常用标点
        text = re.sub(r'[^\u4e00-\u9fa5a-zA-Z0-9，。！？；：、（）【】""'' ]', '', text)

        # 去除重复标点
        text = re.sub(r'([，。！？；：、])+', r'\1', text)

        return text.strip()

    def tokenize_with_pos(self, text: str) -> List[Tuple[str, str]]:
        """
        分词和词性标注
        Returns: list of (word, pos_tag)
        """
        words = pseg.cut(text)
        return [(word, flag) for word, flag in words]

    def extract_entities(self, text: str) -> List[Dict]:
        """
        命名实体识别（NER）
        Returns: list of {'text': entity_text, 'type': entity_type, 'start': start_pos, 'end': end_pos}
        """
        entities = []

        if self.bert_available:
            entities = self._extract_entities_bert(text)
        else:
            entities = self._extract_entities_rule_based(text)

        return entities

    def _extract_entities_bert(self, text: str) -> List[Dict]:
        """
        使用BERT进行NER
        """
        try:
            inputs = self.ner_tokenizer(text, return_tensors="pt", padding=True, truncation=True, max_length=512)
            inputs = {k: v.to(self.device) for k, v in inputs.items()}

            with torch.no_grad():
                outputs = self.ner_model(**inputs)

            predictions = outputs.logits.argmax(dim=-1)[0].cpu().numpy()
            tokens = self.ner_tokenizer.tokenize(text)

            entities = []
            current_entity = {'text': '', 'type': '', 'start': 0, 'end': 0}

            for i, (token, label_id) in enumerate(zip(tokens, predictions)):
                label = self.ner_labels[label_id]
                if label.startswith('B-'):
                    if current_entity['text']:
                        entities.append(current_entity.copy())
                    current_entity = {
                        'text': token.replace('##', ''),
                        'type': label[2:],
                        'start': i,
                        'end': i + 1
                    }
                elif label.startswith('I-') and current_entity['text']:
                    current_entity['text'] += token.replace('##', '')
                    current_entity['end'] = i + 1
                else:
                    if current_entity['text']:
                        entities.append(current_entity.copy())
                        current_entity = {'text': '', 'type': '', 'start': 0, 'end': 0}

            if current_entity['text']:
                entities.append(current_entity)

            return entities
        except Exception as e:
            print(f"BERT NER失败，使用规则方法: {e}")
            return self._extract_entities_rule_based(text)

    def _extract_entities_rule_based(self, text: str) -> List[Dict]:
        """
        基于规则的实体识别
        """
        entities = []

        # 识别病害实体
        for disease in self.disease_keywords:
            if disease in text:
                start = text.find(disease)
                entities.append({
                    'text': disease,
                    'type': 'disease',
                    'start': start,
                    'end': start + len(disease)
                })

        # 识别复合病害名称（严格模式，限制长度）
        disease_patterns = [
            r'(小麦[\u4e00-\u9fa5]{1,4}病)',
            r'(小麦[\u4e00-\u9fa5]{1,3}虫)',
            r'(小麦[\u4e00-\u9fa5]{1,3}害)'
        ]

        for pattern in disease_patterns:
            matches = re.findall(pattern, text)
            for match in matches:
                if len(match) <= 8 and match not in self.disease_keywords:
                    start = text.find(match)
                    entities.append({
                        'text': match,
                        'type': 'disease',
                        'start': start,
                        'end': start + len(match)
                    })

        # 识别药剂实体（精确匹配常见药剂）
        common_pesticides = ['三唑酮', '戊唑醇', '多菌灵', '甲基硫菌灵', '吡虫啉', '啶虫脒', '苯醚甲环唑']
        for pesticide in common_pesticides:
            if pesticide in text:
                start = text.find(pesticide)
                entities.append({
                    'text': pesticide,
                    'type': 'pesticide',
                    'start': start,
                    'end': start + len(pesticide)
                })

        # 识别品种实体
        variety_patterns = [
            r'(济麦\d{2})',
            r'(鲁麦\d{2})',
            r'(农大\d{2})',
            r'(郑麦\d{2})',
            r'(周麦\d{2})',
            r'(西农\d{2})'
        ]

        for pattern in variety_patterns:
            matches = re.findall(pattern, text)
            for match in matches:
                start = text.find(match)
                entities.append({
                    'text': match,
                    'type': 'variety',
                    'start': start,
                    'end': start + len(match)
                })

        # 去重（基于文本内容）
        unique_entities = []
        seen_texts = set()
        for entity in entities:
            if entity['text'] not in seen_texts:
                seen_texts.add(entity['text'])
                unique_entities.append(entity)

        return unique_entities

    def classify_entity_type(self, entity_text: str) -> str:
        """
        实体类型分类
        """
        entity_lower = entity_text.lower()

        for entity_type, keywords in self.entity_type_keywords.items():
            for keyword in keywords:
                if keyword in entity_lower:
                    return entity_type

        return 'other'

    def extract_relation(self, head_entity: str, tail_entity: str, context: str) -> str:
        """
        实体关系抽取
        """
        if self.bert_available:
            return self._extract_relation_bert(head_entity, tail_entity, context)
        else:
            return self._extract_relation_rule_based(head_entity, tail_entity, context)

    def _extract_relation_bert(self, head_entity: str, tail_entity: str, context: str) -> str:
        """
        使用BERT进行关系抽取
        """
        try:
            text = f"{head_entity} [SEP] {tail_entity} [SEP] {context[:100]}"
            inputs = self.relation_tokenizer(text, return_tensors="pt", padding=True, truncation=True, max_length=512)
            inputs = {k: v.to(self.device) for k, v in inputs.items()}

            with torch.no_grad():
                outputs = self.relation_model(**inputs)

            relation_id = outputs.logits.argmax(dim=-1).item()
            relation_list = list(self.relation_types.values())

            return relation_list[relation_id] if relation_id < len(relation_list) else '其他'
        except Exception as e:
            print(f"BERT关系抽取失败，使用规则方法: {e}")
            return self._extract_relation_rule_based(head_entity, tail_entity, context)

    def _extract_relation_rule_based(self, head_entity: str, tail_entity: str, context: str) -> str:
        """
        基于规则的关系抽取
        """
        context_lower = context.lower()
        head_lower = head_entity.lower()
        tail_lower = tail_entity.lower()

        # 基于关键词的关系判断
        relation_keywords = {
            '症状': ['症状', '表现', '特征', '病斑', '变色', '发黄', '枯萎'],
            '发病原因': ['原因', '导致', '引起', '造成', '诱发'],
            '发病条件': ['条件', '温度', '湿度', '环境', '适宜'],
            '防治措施': ['防治', '措施', '方法', '技术', '选用'],
            '推荐药剂': ['药剂', '农药', '三唑酮', '戊唑醇', '多菌灵'],
            '传播途径': ['传播', '通过', '借助', '经', '气流', '雨水'],
            '危害部位': ['危害', '侵害', '部位', '叶片', '茎秆', '麦穗'],
            '发生时期': ['时期', '阶段', '苗期', '拔节期', '抽穗期'],
            '病原物': ['病原', '病原菌', '病原体', '真菌', '细菌'],
            '抗病品种': ['品种', '抗病', '抗锈', '抗白粉']
        }

        for relation, keywords in relation_keywords.items():
            for keyword in keywords:
                if keyword in tail_lower or keyword in context_lower:
                    return relation

        # 基于实体类型的关系推断
        head_type = self.classify_entity_type(head_entity)
        tail_type = self.classify_entity_type(tail_entity)

        type_based_relations = {
            ('disease', 'pesticide'): '推荐药剂',
            ('disease', 'symptom'): '症状',
            ('disease', 'method'): '防治措施',
            ('disease', 'environment'): '发病条件',
            ('disease', 'variety'): '抗病品种'
        }

        return type_based_relations.get((head_type, tail_type), '其他')

    def extract_triples(self, text: str) -> List[Dict]:
        """
        从文本中提取三元组
        采用实体识别为主、规则库为辅的混合策略
        """
        if not text:
            return []

        # 文本预处理
        text = self.preprocess_text(text)

        # 分句
        sentences = self._split_sentences(text)

        triples = []

        for sentence in sentences:
            # 提取实体
            entities = self.extract_entities(sentence)

            if entities:
                # 找到病害实体作为头实体
                disease_entities = [e for e in entities if e['type'] == 'disease']

                if disease_entities:
                    head_entity = disease_entities[0]['text']

                    # 为其他实体生成三元组
                    for entity in entities:
                        if entity['type'] == 'disease':
                            continue

                        tail_entity = entity['text']
                        tail_type = entity['type']

                        # 根据尾实体类型推断关系
                        relation = self._infer_relation_by_type(tail_type)

                        if relation:
                            # 检查是否已存在相同三元组
                            exists = any(
                                t['head_entity'] == head_entity and
                                t['relation'] == relation and
                                t['tail_entity'] == tail_entity
                                for t in triples
                            )

                            if not exists:
                                triple = {
                                    'head_entity': head_entity,
                                    'relation': relation,
                                    'tail_entity': tail_entity,
                                    'confidence': self._calculate_confidence(head_entity, relation, tail_entity)
                                }
                                triples.append(triple)

            # 使用规则库提取补充三元组
            rule_triples = self._rule_based_triple_extraction(sentence)
            for rt in rule_triples:
                exists = any(
                    t['head_entity'] == rt['head_entity'] and
                    t['relation'] == rt['relation'] and
                    t['tail_entity'] == rt['tail_entity']
                    for t in triples
                )
                if not exists:
                    triples.append(rt)

        # 去重和清洗
        triples = self._deduplicate_triples(triples)
        triples = self._clean_triples(triples)

        return triples

    def _infer_relation_by_type(self, entity_type: str) -> Optional[str]:
        """
        根据实体类型推断关系
        """
        type_relation_map = {
            'pesticide': '推荐药剂',
            'variety': '抗病品种',
            'symptom': '症状',
            'method': '防治措施'
        }
        return type_relation_map.get(entity_type)

    def _split_sentences(self, text: str) -> List[str]:
        """分句"""
        sentences = re.split(r'[。；;！!？?]', text)
        return [s.strip() for s in sentences if s.strip()]

    def _rule_based_triple_extraction(self, sentence: str) -> List[Dict]:
        """
        基于规则的三元组提取
        """
        triples = []

        # 使用规则库进行抽取
        for relation_type, patterns in self.relation_rules.items():
            for pattern, group_idx in patterns:
                matches = re.findall(pattern, sentence)
                for match in matches:
                    # 处理匹配结果
                    if isinstance(match, tuple):
                        tail_entity = match[group_idx] if group_idx < len(match) else match[0]
                    else:
                        tail_entity = match

                    # 查找头实体（病害）
                    head_entity = self._find_head_entity(sentence)

                    if head_entity and tail_entity:
                        tail_entity = tail_entity.strip()
                        if len(tail_entity) > 1 and len(tail_entity) < 50:
                            triple = {
                                'head_entity': head_entity,
                                'relation': relation_type,
                                'tail_entity': tail_entity,
                                'confidence': 0.7
                            }
                            triples.append(triple)

        return triples

    def _find_head_entity(self, sentence: str) -> Optional[str]:
        """
        在句子中查找病害实体作为头实体
        """
        # 首先检查已知病害关键词
        for disease in self.disease_keywords:
            if disease in sentence:
                return disease

        # 查找复合病害名称
        patterns = [r'(小麦[\u4e00-\u9fa5]+病)', r'(小麦[\u4e00-\u9fa5]+虫)']
        for pattern in patterns:
            matches = re.findall(pattern, sentence)
            if matches:
                return matches[0]

        return None

    def _calculate_confidence(self, head_entity: str, relation: str, tail_entity: str) -> float:
        """
        计算三元组置信度

        从 0.5 起评，命中病害关键词 +0.2，命中标准关系 +0.1，
        尾实体可分类 +0.1，长度在 2~30 字 +0.1，上限 1.0。
        """
        confidence = 0.5

        # 头实体置信度
        if head_entity in self.disease_keywords:
            confidence += 0.2

        # 关系置信度
        if relation in self.relation_types:
            confidence += 0.1

        # 尾实体置信度
        tail_type = self.classify_entity_type(tail_entity)
        if tail_type != 'other':
            confidence += 0.1

        # 长度检查
        if 2 <= len(tail_entity) <= 30:
            confidence += 0.1

        return min(1.0, confidence)

    def _deduplicate_triples(self, triples: List[Dict]) -> List[Dict]:
        """
        三元组去重
        """
        seen = set()
        unique_triples = []

        for triple in triples:
            key = (triple['head_entity'], triple['relation'], triple['tail_entity'])
            if key not in seen:
                seen.add(key)
                unique_triples.append(triple)

        return unique_triples

    def _clean_triples(self, triples: List[Dict]) -> List[Dict]:
        """
        清洗三元组：去除无效数据
        """
        cleaned = []

        for triple in triples:
            # 检查实体长度
            if len(triple['head_entity']) < 2 or len(triple['tail_entity']) < 2:
                continue

            # 检查实体长度上限
            if len(triple['head_entity']) > 50 or len(triple['tail_entity']) > 100:
                continue

            # 去除停用词作为实体
            if triple['head_entity'] in self.stop_words or triple['tail_entity'] in self.stop_words:
                continue

            cleaned.append(triple)

        return cleaned

    def batch_extract(self, texts: List[str]) -> List[Dict]:
        """
        批量提取三元组
        """
        all_triples = []

        for text in texts:
            triples = self.extract_triples(text)
            all_triples.extend(triples)

        # 全局去重
        all_triples = self._deduplicate_triples(all_triples)

        return all_triples


# 全局实例
triple_extractor = AdvancedTripleExtractor()


if __name__ == '__main__':
    # 测试示例
    test_text = """
    小麦白粉病是小麦生产中的重要病害，主要危害小麦叶片和茎秆。
    症状表现为叶片上出现白色粉状霉层，严重时会导致叶片变黄枯萎。
    发病条件为适宜温度15-20℃，相对湿度80%以上。
    防治措施包括选用抗病品种如济麦22，使用三唑酮、戊唑醇等药剂进行喷雾防治。
    该病由白粉菌引起，通过气流传播，在小麦拔节期至抽穗期容易发生。
    """

    print("测试文本：")
    print(test_text)
    print("=" * 60)

    extractor = AdvancedTripleExtractor()
    triples = extractor.extract_triples(test_text)

    print("提取的三元组：")
    for i, triple in enumerate(triples, 1):
        print(f"{i}. （{triple['head_entity']}，{triple['relation']}，{triple['tail_entity']}） 置信度: {triple['confidence']:.2f}")

    print("\n实体识别结果：")
    entities = extractor.extract_entities(test_text)
    for entity in entities:
        print(f"  - {entity['text']} ({entity['type']})")
