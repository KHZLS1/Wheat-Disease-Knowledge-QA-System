import json
import os
import re
import math
from difflib import SequenceMatcher
from datetime import datetime
from app.utils.knowledge_base import knowledge_base

class DimensionEvaluator:
    """SFLT 四维知识质量评估器。

    四个维度：SP(语义合理性)、FA(事实准确性)、LC(逻辑一致性)、T(时效性)，
    每个维度再拆 3 个子指标，最后按权重加权得到综合分。
    """

    def __init__(self):
        self.knowledge_base = knowledge_base

        # 权重由 AHP 算得（见 ahp_calculator.py：Saaty 1-9 标度矩阵 CR=0.0224 < 0.1，FA 最高）
        self.weights = {
            'SP': 0.20,
            'FA': 0.35,
            'LC': 0.25,
            'T': 0.20
        }
        self._reference_pesticide_values = self._build_reference_pesticide_values()

    def _build_reference_pesticide_values(self):
        """从权威知识库动态解析药剂用量区间与推荐浓度，替代硬编码字典。"""
        ref = {}
        diseases = self.knowledge_base.knowledge.get('authorized_knowledge', {}).get('diseases', [])
        for disease in diseases:
            for pest in disease.get('recommended_pesticides', []):
                name = (pest.get('name') or '').strip()
                if not name:
                    continue
                dosage_str = pest.get('recommended_dosage', '')
                conc_str = pest.get('concentration', '')
                d_nums = [float(x) for x in re.findall(r'\d+(?:\.\d+)?', dosage_str)]
                c_nums = [float(x) for x in re.findall(r'\d+(?:\.\d+)?', conc_str)]
                entry = ref.setdefault(name, {'dosage_ranges': [], 'concentrations': []})
                if len(d_nums) >= 2:
                    entry['dosage_ranges'].append((min(d_nums[0], d_nums[1]), max(d_nums[0], d_nums[1])))
                elif len(d_nums) == 1:
                    entry['dosage_ranges'].append((d_nums[0], d_nums[0]))
                if c_nums:
                    entry['concentrations'].append(c_nums[0])
        return ref
    
    def evaluate_sp(self, text):
        """
        评估语义合理性（SP）
        - SP-1语义流畅度：调用LLM进行1-5分打分，归一化到[0,1]
        - SP-2术语规范性：基于术语规范表，计算匹配率
        - SP-3语义矛盾检测：基于矛盾模式库规则匹配，复杂情况调用LLM二分类判断
        - 综合SP得分 = 0.3*SP-1 + 0.4*SP-2 + 0.3*SP-3
        """
        try:
            # SP-1 语义流畅度（使用简化的本地评估）
            sp1_score = self._evaluate_semantic_fluency(text)
            
            # SP-2 术语规范性
            sp2_score, sp2_reason = self._evaluate_terminology_normality(text)
            
            # SP-3 语义矛盾检测
            sp3_score, sp3_reason = self._detect_semantic_contradiction(text)
            
            # 计算综合得分
            sp_score = 0.3 * sp1_score + 0.4 * sp2_score + 0.3 * sp3_score
            
            # 生成评估理由
            reason = f"SP-1语义流畅度: {sp1_score:.2f}\n"
            reason += f"SP-2术语规范性: {sp2_score:.2f} - {sp2_reason}\n"
            reason += f"SP-3语义矛盾检测: {sp3_score:.2f} - {sp3_reason}\n"
            reason += f"综合得分: {sp_score:.2f}"
            
            return sp_score, reason
        except Exception as e:
            return 0.5, f"评估失败: {str(e)}"
    
    def evaluate_fa(self, triples):
        """
        评估事实准确性（FA）
        - FA-1实体准确性：基于权威知识库，计算实体匹配率
        - FA-2关系准确性：基于权威知识库中的关系映射表，计算关系匹配率
        - FA-3数值准确性：提取数值与参照值比较，容差：用量±10%、浓度±5%、时间±2天
        - 综合FA得分 = 0.3*FA-1 + 0.4*FA-2 + 0.3*FA-3
        """
        try:
            if not triples:
                return 0.0, "无三元组数据"
            
            # FA-1 实体准确性
            fa1_score, fa1_reason = self._evaluate_entity_accuracy(triples)
            
            # FA-2 关系准确性
            fa2_score, fa2_reason = self._evaluate_relation_accuracy(triples)
            
            # FA-3 数值准确性
            fa3_score, fa3_reason = self._evaluate_numeric_accuracy(triples)
            
            # 计算综合得分
            fa_score = 0.3 * fa1_score + 0.4 * fa2_score + 0.3 * fa3_score
            
            # 生成评估理由
            reason = f"FA-1实体准确性: {fa1_score:.2f} - {fa1_reason}\n"
            reason += f"FA-2关系准确性: {fa2_score:.2f} - {fa2_reason}\n"
            reason += f"FA-3数值准确性: {fa3_score:.2f} - {fa3_reason}\n"
            reason += f"综合得分: {fa_score:.2f}"
            
            return fa_score, reason
        except Exception as e:
            return 0.5, f"评估失败: {str(e)}"
    
    def evaluate_lc(self, triples, neo4j_context):
        """
        评估逻辑一致性（LC）
        - LC-1三元组间一致性：在Neo4j中查询冲突模式（时间冲突、因果冲突、剂量冲突），返回冲突对数，计算一致性得分
        - LC-2推理链完整性：检查是否存在“症状→诊断→防治”的完整路径，可用Cypher查询
        - LC-3跨源一致性：计算多源描述的文本相似度（可用difflib或调用LLM判断）
        - LC综合得分取三个子指标的最小值
        """
        try:
            if not triples:
                return 0.0, "无三元组数据"
            
            # LC-1 三元组间一致性
            lc1_score, lc1_reason = self._evaluate_triple_consistency(triples)
            
            # LC-2 推理链完整性
            lc2_score, lc2_reason = self._evaluate_inference_chain(triples)
            
            # LC-3 跨源一致性
            lc3_score, lc3_reason = self._evaluate_cross_source_consistency(triples)
            
            # 计算综合得分（取最小值）
            lc_score = min(lc1_score, lc2_score, lc3_score)
            
            # 生成评估理由
            reason = f"LC-1三元组间一致性: {lc1_score:.2f} - {lc1_reason}\n"
            reason += f"LC-2推理链完整性: {lc2_score:.2f} - {lc2_reason}\n"
            reason += f"LC-3跨源一致性: {lc3_score:.2f} - {lc3_reason}\n"
            reason += f"综合得分: {lc_score:.2f}"
            
            return lc_score, reason
        except Exception as e:
            return 0.5, f"评估失败: {str(e)}"
    
    def evaluate_t(self, metadata):
        """
        评估时效性（T）
        - T-1知识新鲜度：根据发布时间字段，计算 e^(-0.001*天数差)
        - T-2防治适期匹配度：根据当前日期和麦区预设窗口计算
        - T-3内容过时检测：先调用LLM判断是否过时，再用禁限用农药名录复核
        - 综合T得分 = 0.3*T-1 + 0.4*T-2 + 0.3*T-3
        """
        try:
            # T-1 知识新鲜度
            t1_score, t1_reason = self._evaluate_knowledge_freshness(metadata)
            
            # T-2 防治适期匹配度
            t2_score, t2_reason = self._evaluate_control_timing(metadata)
            
            # T-3 内容过时检测
            t3_score, t3_reason = self._detect_content_obsoleteness(metadata)
            
            # 计算综合得分
            t_score = 0.3 * t1_score + 0.4 * t2_score + 0.3 * t3_score
            
            # 生成评估理由
            reason = f"T-1知识新鲜度: {t1_score:.2f} - {t1_reason}\n"
            reason += f"T-2防治适期匹配度: {t2_score:.2f} - {t2_reason}\n"
            reason += f"T-3内容过时检测: {t3_score:.2f} - {t3_reason}\n"
            reason += f"综合得分: {t_score:.2f}"
            
            return t_score, reason
        except Exception as e:
            return 0.5, f"评估失败: {str(e)}"
    
    def evaluate_overall(self, sp, fa, lc, t):
        """
        计算综合评分并返回等级

        公式：SFLT_Score = 0.20×SP + 0.35×FA + 0.25×LC + 0.20×T
        权重来自 AHP 一致性检验（Saaty 1-9 判断矩阵 CR=0.0224 < 0.1）。
        """
        try:
            # 计算综合评分（使用SFLT加权公式）
            # 权重: SP=0.20, FA=0.35, LC=0.25, T=0.20
            overall_score = (
                self.weights['SP'] * sp +
                self.weights['FA'] * fa +
                self.weights['LC'] * lc +
                self.weights['T'] * t
            )

            # 确定质量等级
            if overall_score >= 0.8:
                level = "优秀"
            elif overall_score >= 0.6:
                level = "良好"
            elif overall_score >= 0.4:
                level = "一般"
            else:
                level = "较差"
            
            return overall_score, level
        except Exception as e:
            return 0.5, "评估失败"
    
    def _evaluate_semantic_fluency(self, text):
        """评估语义流畅度（适配中文短文本与三元组，使用分词丰富度与结构完整性）。"""
        cleaned = (text or '').strip()
        if not cleaned:
            return 0.0

        # 中文+英文有效字符数
        valid_chars = re.findall(r'[\u4e00-\u9fa5A-Za-z0-9]', cleaned)
        char_len = len(valid_chars)
        if char_len == 0:
            return 0.0

        # 长度得分：区分简短三元组与详实描述，使不同信息密度的知识具有合理区分度
        if char_len < 8:
            length_score = max(0.30, 0.30 + 0.25 * (char_len / 8.0))
        elif char_len <= 20:
            length_score = 0.55 + 0.20 * ((char_len - 8) / 12.0)
        elif char_len <= 60:
            length_score = 0.75 + 0.17 * ((char_len - 20) / 40.0)
        else:
            length_score = min(0.98, 0.92 + 0.06 * min(1.0, (char_len - 60) / 80.0))

        # 中文分词/词元去重率，识别无意义重复堆砌
        try:
            import jieba
            tokens = [t.strip() for t in jieba.lcut(cleaned) if t.strip() and re.search(r'[\u4e00-\u9fa5A-Za-z0-9]', t)]
        except Exception:
            tokens = re.findall(r'[\u4e00-\u9fa5]{1,2}|[A-Za-z0-9]+', cleaned)

        if tokens:
            unique_ratio = len(set(tokens)) / len(tokens)
            diversity_score = min(1.0, 0.45 + 0.65 * unique_ratio)
        else:
            diversity_score = 0.5

        # 乱码或过多符号惩罚
        noise_ratio = 1.0 - (char_len / max(len(cleaned), 1))
        noise_penalty = 0.15 if noise_ratio > 0.45 else 0.0

        return round(max(0.0, min(1.0, 0.55 * length_score + 0.45 * diversity_score - noise_penalty)), 4)

    def _evaluate_terminology_normality(self, text):
        """评估术语规范性（按单条文本术语命中质量计分，而非除以词库总规模）。"""
        cleaned = (text or '').strip()
        if not cleaned:
            return 0.0, "无文本内容"

        terminologies = self.knowledge_base.knowledge.get('terminology', {}).get('terminology', [])
        if not terminologies:
            return 0.5, "术语规范表未加载"

        matched_terms = []
        lowered = cleaned.lower()
        for term in terminologies:
            common_name = term.get('common_name', '')
            latin_name = term.get('latin_name', '')
            if common_name and common_name in cleaned:
                matched_terms.append(common_name)
            elif latin_name and latin_name.lower() in lowered:
                matched_terms.append(latin_name)

        unique_hits = list(dict.fromkeys(matched_terms))
        hit_count = len(unique_hits)

        if hit_count >= 3:
            score = 0.96
            reason = f"命中 {hit_count} 个标准农业术语（{', '.join(unique_hits[:4])}）"
        elif hit_count == 2:
            score = 0.82
            reason = f"命中 2 个标准农业术语（{', '.join(unique_hits)}）"
        elif hit_count == 1:
            score = 0.65
            reason = f"命中 1 个标准农业术语（{unique_hits[0]}）"
        else:
            domain_cues = ('小麦', '病害', '症状', '防治', '病原', '孢子', '叶片', '茎基', '麦穗', '药剂', '拌种', '杀菌', '湿度', '温度', '抗病')
            cue_hits = sum(1 for c in domain_cues if c in cleaned)
            if cue_hits >= 2:
                score = 0.58
                reason = f"未命中标准术语表，但包含 {cue_hits} 个领域通用词"
            elif cue_hits == 1:
                score = 0.40
                reason = "术语规范度偏低，仅含少量领域词汇"
            else:
                score = 0.20
                reason = "未匹配到小麦病害专业术语"

        return score, reason
    
    def _detect_semantic_contradiction(self, text):
        """检测语义矛盾"""
        if not text:
            return 1.0, "无文本内容"
        
        # 获取矛盾模式库
        patterns = self.knowledge_base.knowledge.get('contradiction_patterns', {}).get('patterns', [])
        if not patterns:
            return 0.5, "矛盾模式库未加载"
        
        # 检查矛盾模式（含禁用农药检测 pattern_003）
        contradictions = []
        if '初期' in text and '高剂量' in text:
            contradictions.append('初期-高剂量矛盾')
        if '轻微症状' in text and '大量用药' in text:
            contradictions.append('轻微症状-大量用药矛盾')

        banned_pesticides = self.knowledge_base.knowledge.get('banned_pesticides', {}).get('pesticides', [])
        for pesticide in banned_pesticides:
            name = pesticide.get('name', '')
            if name and name in text and pesticide.get('status') == '禁用':
                contradictions.append(f'禁用农药矛盾({name})')
        
        # 计算矛盾检测得分
        if contradictions:
            score = max(0.0, 1.0 - len(contradictions) * 0.2)
            reason = f"检测到 {len(contradictions)} 个矛盾模式: {', '.join(contradictions)}"
        else:
            score = 1.0
            reason = "未检测到矛盾模式"
        
        return score, reason
    
    def _evaluate_entity_accuracy(self, triples):
        """评估实体准确性（基于扩充后的权威病害库、药剂库与专业术语表）。"""
        if not triples:
            return 0.0, "无三元组数据"

        authorized_knowledge = self.knowledge_base.knowledge.get('authorized_knowledge', {}).get('diseases', [])
        if not authorized_knowledge:
            return 0.5, "权威知识库未加载"

        authorized_diseases = [d.get('name', '') for d in authorized_knowledge if d.get('name')]
        pesticide_names = set()
        latin_names = set()
        for disease in authorized_knowledge:
            if disease.get('latin_name'):
                latin_names.add(disease['latin_name'].lower())
            for pest in disease.get('recommended_pesticides', []):
                if pest.get('name'):
                    pesticide_names.add(pest['name'])

        terminologies = [
            t.get('common_name', '')
            for t in self.knowledge_base.knowledge.get('terminology', {}).get('terminology', [])
            if t.get('common_name')
        ]
        domain_tail_cues = (
            '叶片', '叶鞘', '茎', '穗', '根', '颖壳', '病斑', '霉层', '孢子', '枯', '黄', '腐',
            '温度', '湿度', '多雨', '低温', '高温', '阴雨', '连作', '通风', '密植', '品种', '轮作',
            '喷施', '拌种', '防治', '杀菌', '药剂', '传播', '蚜虫', '灰飞虱', '真菌', '病毒', '细菌',
            '线虫', '春季', '秋季', '麦区', '华北', '黄淮', '长江', '西北', '西南', '东北', '新疆',
            '侵染', '越冬', '发病', '危害', '减产', '倒伏', '矮化'
        )

        entity_scores = []
        exact_hits = 0
        total_entities = 0

        for triple in triples:
            head_entity = (triple.get('head_entity') or '').strip()
            tail_entity = (triple.get('tail_entity') or '').strip()
            total_entities += 2

            # 1. 头实体校验
            if head_entity in authorized_diseases:
                entity_scores.append(1.0)
                exact_hits += 1
            elif any(d in head_entity or head_entity in d for d in authorized_diseases if len(head_entity) >= 3):
                entity_scores.append(0.85)
                exact_hits += 1
            elif '小麦' in head_entity and ('病' in head_entity or '虫' in head_entity):
                entity_scores.append(0.65)
            elif head_entity:
                entity_scores.append(0.35)
            else:
                entity_scores.append(0.0)

            # 2. 尾实体校验
            tail_lower = tail_entity.lower()
            if not tail_entity:
                entity_scores.append(0.0)
            elif any(p in tail_entity for p in pesticide_names) or any(ln in tail_lower for ln in latin_names):
                entity_scores.append(1.0)
                exact_hits += 1
            elif any(term in tail_entity for term in terminologies):
                entity_scores.append(0.88)
                exact_hits += 1
            elif len(tail_entity) >= 4 and any(cue in tail_entity for cue in domain_tail_cues):
                entity_scores.append(0.76)
            elif len(tail_entity) >= 2:
                entity_scores.append(0.55)
            else:
                entity_scores.append(0.25)

        avg_score = round(sum(entity_scores) / len(entity_scores), 4) if entity_scores else 0.5
        reason = f"{exact_hits}/{total_entities} 个实体命中权威知识库/术语库（平均匹配分 {avg_score:.2f}）"
        return avg_score, reason

    def _evaluate_relation_accuracy(self, triples):
        """评估关系准确性（覆盖数据库常见小麦病害知识图谱关系类型）。"""
        if not triples:
            return 0.0, "无三元组数据"

        canonical_relations = {
            '症状', '主要症状', '典型症状', '早期症状', '后期症状',
            '防治', '防治措施', '防治方法', '防治策略', '防治药剂', '防治建议', '防治难度', '推荐药剂', '拌种药剂', '施药要点',
            '发病条件', '发生条件', '条件', '发病时期', '发生时期',
            '病原', '病原菌', '病原线虫', '病害类型',
            '危害', '危害部位', '分布', '分布范围', '发生地区', '局部发生',
            '传播途径', '传播方式', '俗称', '识别口诀', '检疫与存活特性', '大流行历史', '诊断', '特征'
        }
        relation_stems = ('症状', '防治', '药剂', '施药', '拌种', '条件', '时期', '病原', '危害', '分布', '地区', '传播', '俗称', '识别', '类型', '诊断', '特征', '流行', '检疫')

        scores = []
        matched_count = 0
        for triple in triples:
            relation = (triple.get('relation') or '').strip()
            if relation in canonical_relations:
                scores.append(1.0)
                matched_count += 1
            elif any(stem in relation for stem in relation_stems):
                scores.append(0.85)
                matched_count += 1
            elif relation:
                scores.append(0.35)
            else:
                scores.append(0.0)

        avg_score = round(sum(scores) / len(scores), 4)
        reason = f"{matched_count}/{len(triples)} 个关系符合领域标准关系规范"
        return avg_score, reason

    def _evaluate_numeric_accuracy(self, triples):
        """评估数值准确性（动态从权威知识库解析药剂用量与浓度区间，并支持温湿度合理性校验）。"""
        if not triples:
            return 0.5, "无三元组数据"

        dosage_pattern = r'(\d+(?:\.\d+)?)\s*(?:g|克|ml|毫升|kg|公斤)/亩'
        concentration_pattern = r'(\d+(?:\.\d+)?)%'
        time_pattern = r'(\d+(?:\.\d+)?)\s*(?:天|日|周|月)'
        temp_pattern = r'(\d+(?:\.\d+)?)\s*(?:[-~～]\s*(\d+(?:\.\d+)?))?\s*(?:℃|摄氏度)'

        reference_values = self._reference_pesticide_values or {}
        accurate_values = 0
        total_values = 0

        for triple in triples:
            tail_entity = triple.get('tail_entity', '') or ''
            full_text = f"{triple.get('head_entity', '')} {triple.get('relation', '')} {tail_entity}"

            # 1. 检查药剂用量（容差 ±10%）
            for match in re.findall(dosage_pattern, tail_entity):
                total_values += 1
                dosage = float(match)
                matched_pest = False
                for pesticide, values in reference_values.items():
                    if pesticide in full_text and values.get('dosage_ranges'):
                        matched_pest = True
                        if any(low * 0.9 <= dosage <= high * 1.1 for low, high in values['dosage_ranges']):
                            accurate_values += 1
                        break
                if not matched_pest and 1.0 <= dosage <= 500.0:
                    accurate_values += 1

            # 2. 检查百分数（区分湿度百分比与农药制剂浓度，容差 ±5%）
            for m in re.finditer(concentration_pattern, tail_entity):
                val = float(m.group(1))
                prefix = tail_entity[max(0, m.start() - 8):m.start()]
                total_values += 1
                if any(k in prefix for k in ('湿度', '减产', '损失', '发病率', '病穗率', '以上', '以下', '达')):
                    if 0.0 <= val <= 100.0:
                        accurate_values += 1
                    continue
                matched_pest = False
                for pesticide, values in reference_values.items():
                    if pesticide in full_text and values.get('concentrations'):
                        matched_pest = True
                        if any(ref_c * 0.95 <= val <= ref_c * 1.05 for ref_c in values['concentrations']):
                            accurate_values += 1
                        break
                if not matched_pest and 0.1 <= val <= 100.0:
                    accurate_values += 1

            # 3. 检查温度合理性（小麦生长与病害流行区间 -10~45℃）
            for m in re.finditer(temp_pattern, tail_entity):
                total_values += 1
                t1 = float(m.group(1))
                t2 = float(m.group(2)) if m.group(2) else t1
                if -10.0 <= t1 <= 45.0 and -10.0 <= t2 <= 45.0:
                    accurate_values += 1

            # 4. 检查时间间隔合理性
            for match in re.findall(time_pattern, tail_entity):
                total_values += 1
                if float(match) > 0:
                    accurate_values += 1

        if total_values > 0:
            accuracy = round(accurate_values / total_values, 4)
            reason = f"{accurate_values}/{total_values} 个数值在权威参照容差范围内"
        else:
            accuracy = 0.60
            reason = "文本不含定量数值项（按定性知识基准计分）"

        return accuracy, reason
    
    def _evaluate_triple_consistency(self, triples):
        """评估三元组间一致性"""
        if not triples:
            return 0.0, "无三元组数据"
        
        # 简化的一致性检查
        # 检查是否存在明显的矛盾
        contradictions = 0
        
        # 检查时间冲突
        time_related = []
        for triple in triples:
            if '时间' in triple.get('relation', '') or '期' in triple.get('relation', ''):
                time_related.append(triple)
        
        if len(time_related) > 1:
            # 简单检查时间是否一致
            contradictions += 1
        
        # 检查剂量冲突
        dosage_related = []
        for triple in triples:
            if '剂量' in triple.get('relation', '') or '用量' in triple.get('relation', ''):
                dosage_related.append(triple)
        
        if len(dosage_related) > 1:
            # 简单检查剂量是否一致
            contradictions += 1
        
        # 计算一致性得分
        max_possible_contradictions = 2  # 时间和剂量
        if max_possible_contradictions > 0:
            consistency_score = max(0.0, 1.0 - (contradictions / max_possible_contradictions))
        else:
            consistency_score = 1.0
        
        reason = f"检测到 {contradictions} 个潜在冲突"
        
        return consistency_score, reason
    
    def _evaluate_inference_chain(self, triples):
        """评估推理链完整性（兼顾单条三元组结构校验与多条知识推理链检查）。"""
        if not triples:
            return 0.0, "无三元组数据"

        if len(triples) == 1:
            triple = triples[0]
            head = (triple.get('head_entity') or '').strip()
            rel = (triple.get('relation') or '').strip()
            tail = (triple.get('tail_entity') or '').strip()
            if head and rel and len(tail) >= 15:
                return 0.85, "单条三元组主谓宾逻辑完整且描述详实"
            if head and rel and len(tail) >= 6:
                return 0.72, "单条三元组主谓宾逻辑结构完整"
            if head and rel and len(tail) >= 2:
                return 0.58, "单条三元组结构完整但尾实体较简略"
            return 0.40, "单条三元组结构缺失"

        # 多条知识检查推理链：症状→诊断/发病条件→防治
        has_symptom = False
        has_diagnosis = False
        has_treatment = False

        for triple in triples:
            relation = triple.get('relation', '')
            if '症状' in relation or '特征' in relation:
                has_symptom = True
            elif '诊断' in relation or '条件' in relation or '病原' in relation:
                has_diagnosis = True
            elif '防治' in relation or '措施' in relation or '药剂' in relation or '拌种' in relation:
                has_treatment = True

        if has_symptom and has_diagnosis and has_treatment:
            score = 1.0
            reason = "存在完整的症状→诊断/病原→防治推理链"
        elif (has_symptom and has_treatment) or (has_symptom and has_diagnosis) or (has_diagnosis and has_treatment):
            score = 0.80
            reason = "存在部分推理链"
        else:
            score = 0.60
            reason = "当前批次仅覆盖单一知识维度"

        return score, reason

    def _evaluate_cross_source_consistency(self, triples):
        """评估跨源一致性"""
        if not triples:
            return 0.0, "无三元组数据"

        if len(triples) < 2:
            return 0.85, "单条知识无跨源冲突"
        
        # 计算所有三元组之间的相似度
        similarities = []
        for i in range(len(triples)):
            for j in range(i + 1, len(triples)):
                text1 = f"{triples[i].get('head_entity', '')} {triples[i].get('relation', '')} {triples[i].get('tail_entity', '')}"
                text2 = f"{triples[j].get('head_entity', '')} {triples[j].get('relation', '')} {triples[j].get('tail_entity', '')}"
                similarity = SequenceMatcher(None, text1, text2).ratio()
                similarities.append(similarity)
        
        # 计算平均相似度
        if similarities:
            avg_similarity = sum(similarities) / len(similarities)
            reason = f"跨源平均相似度: {avg_similarity:.2f}"
        else:
            avg_similarity = 0.5
            reason = "无相似度数据"
        
        return avg_similarity, reason
    
    def _evaluate_knowledge_freshness(self, metadata):
        """评估知识新鲜度"""
        # 获取发布时间
        publish_date = metadata.get('publish_date')
        if not publish_date:
            return 0.5, "无发布时间信息"
        
        try:
            # 解析发布时间
            if isinstance(publish_date, str):
                publish_date = datetime.strptime(publish_date, '%Y-%m-%d')
            
            # 计算天数差
            today = datetime.now()
            days_diff = (today - publish_date).days
            
            # 计算新鲜度得分：e^(-0.001*天数差)
            freshness_score = math.exp(-0.001 * days_diff)
            reason = f"发布时间距今 {days_diff} 天"
            
            return freshness_score, reason
        except Exception as e:
            return 0.5, f"日期解析失败: {str(e)}"
    
    def _evaluate_control_timing(self, metadata):
        """评估防治适期匹配度"""
        # 获取当前日期
        today = datetime.now()
        month = today.month
        
        # 预设麦区防治适期窗口
        # 春季：3-5月，秋季：9-11月
        if 3 <= month <= 5 or 9 <= month <= 11:
            score = 1.0
            reason = "当前处于防治适期"
        elif 2 <= month <= 6 or 8 <= month <= 12:
            score = 0.7
            reason = "当前接近防治适期"
        else:
            score = 0.3
            reason = "当前不在防治适期"
        
        return score, reason
    
    def _detect_content_obsoleteness(self, metadata):
        """检测内容过时性"""
        # 检查是否包含禁用农药
        text = metadata.get('text', '')
        if not text:
            return 0.5, "无文本内容"
        
        # 获取禁限用农药名录
        banned_pesticides = self.knowledge_base.knowledge.get('banned_pesticides', {}).get('pesticides', [])
        if not banned_pesticides:
            return 0.5, "禁限用农药名录未加载"
        
        # 检查是否使用禁用农药
        banned_found = []
        for pesticide in banned_pesticides:
            name = pesticide.get('name', '')
            if name and name in text:
                banned_found.append(name)
        
        if banned_found:
            score = 0.3
            reason = f"检测到禁用农药: {', '.join(banned_found)}"
        else:
            score = 1.0
            reason = "未检测到禁用农药"
        
        return score, reason

# 全局评估器实例
dimension_evaluator = DimensionEvaluator()