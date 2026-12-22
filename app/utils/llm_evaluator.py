import requests
import json
import os
import asyncio
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor
from dotenv import load_dotenv
from app.utils.evaluation_fusion import EvaluationFusion
from app.utils.smart_cache import llm_cache, cache_result
from app.utils.dimension_evaluator import dimension_evaluator
from app.utils.llm_config import load_llm_config, is_llm_ready, is_placeholder_key

# 加载环境变量
load_dotenv()

class LLMEvaluator:
    def __init__(self):
        # 动态读取前端 AI 配置中心（instance/llm_config.json / 环境变量兜底）
        cfg = load_llm_config()
        self.api_key = cfg.get('api_key', '')
        self.api_url = cfg.get('base_url', 'https://api.deepseek.com/v1/chat/completions')
        # 初始化评估融合器
        self.evaluation_fusion = EvaluationFusion()
        # 预定义的关键词和评分
        self.disease_keywords = ['病', '病害', '锈病', '白粉病', '赤霉病', '纹枯病', '蚜虫', '虫害']
        self.symptom_keywords = ['症状', '表现', '特征', '出现', '霉层', '斑点', '腐烂', '枯萎']
        self.condition_keywords = ['条件', '环境', '温度', '湿度', '高湿', '高温', '多雨']
        self.treatment_keywords = ['防治', '治疗', '方法', '药剂', '农药', '杀菌剂', '管理']
        # 初始化Neo4j管理器
        try:
            from app.utils.neo4j_manager import neo4j_manager
            self.neo4j_manager = neo4j_manager
            print("成功初始化Neo4j管理器")
        except Exception as e:
            print(f"初始化Neo4j管理器失败: {e}")
            self.neo4j_manager = None
    
    def _quick_local_evaluate(self, head_entity, relation, tail_entity):
        """快速本地评估，避免API等待"""
        try:
            # 基础分数
            base_score = 0.6
            
            # 检查头实体是否包含病害关键词
            head_has_disease = any(keyword in head_entity for keyword in self.disease_keywords)
            if head_has_disease:
                base_score += 0.1
            
            # 检查关系类型
            if '症状' in relation:
                base_score += 0.05
            elif '条件' in relation:
                base_score += 0.05
            elif '防治' in relation:
                base_score += 0.05
            
            # 检查尾实体长度
            tail_length = len(tail_entity)
            if 10 <= tail_length <= 100:
                base_score += 0.05
            
            # 确保分数在0-1范围内
            overall_score = min(0.95, max(0.4, base_score))
            
            return {
                '合理性': overall_score,
                '完整性': overall_score - 0.05,
                '差异性': overall_score - 0.05,
                '逻辑一致性': overall_score,
                '总体质量': overall_score,
                '解释': f'本地快速评估：该三元组{head_entity}-{relation}-{tail_entity}格式正确。'
            }
        except Exception as e:
            print(f"快速本地评估异常: {e}")
            return None
    
    def _get_runtime_config(self):
        """实时读取最新 AI 配置，确保前端修改后立即生效。"""
        cfg = load_llm_config()
        self.api_key = cfg.get('api_key', '')
        self.api_url = cfg.get('base_url', '')
        return cfg

    def _build_headers(self, cfg):
        headers = {'Content-Type': 'application/json'}
        api_key = (cfg.get('api_key') or '').strip()
        if api_key and not is_placeholder_key(api_key):
            headers['Authorization'] = f'Bearer {api_key}'
        return headers

    def _has_valid_api_key(self):
        """检查当前 AI 配置是否已启用且满足在线 LLM 调用条件（兼容免 Key 本地 Ollama）。"""
        return is_llm_ready(self._get_runtime_config())

    def _attach_sflt_scores(self, head_entity, relation, tail_entity, evaluation, reference_text=None, append_detail=True):
        """补齐 SFLT 四维评分字段（若已有 LLM 评分则保留原值）。"""
        enhanced = evaluation.copy()
        try:
            text = reference_text if reference_text else f"{head_entity} {relation} {tail_entity}"
            triples = [{'head_entity': head_entity, 'relation': relation, 'tail_entity': tail_entity}]
            metadata = {'text': text, 'publish_date': datetime.now().strftime('%Y-%m-%d')}

            sp_score, sp_reason = dimension_evaluator.evaluate_sp(text)
            fa_score, fa_reason = dimension_evaluator.evaluate_fa(triples)
            lc_score, lc_reason = dimension_evaluator.evaluate_lc(triples, None)
            t_score, t_reason = dimension_evaluator.evaluate_t(metadata)
            overall_score, level = dimension_evaluator.evaluate_overall(sp_score, fa_score, lc_score, t_score)

            enhanced.setdefault('语义合理性', sp_score)
            enhanced.setdefault('事实准确性', fa_score)
            enhanced.setdefault('逻辑一致性', lc_score)
            enhanced.setdefault('时效性', t_score)
            enhanced.setdefault('综合评分', overall_score)
            enhanced.setdefault('质量等级', level)

            if append_detail:
                base_exp = enhanced.get('解释', '')
                enhanced['解释'] = (
                    f"{base_exp}\n\n详细评估：\n"
                    f"语义合理性: {enhanced['语义合理性']:.2f} - {sp_reason}\n"
                    f"事实准确性: {enhanced['事实准确性']:.2f} - {fa_reason}\n"
                    f"逻辑一致性: {enhanced['逻辑一致性']:.2f} - {lc_reason}\n"
                    f"时效性: {enhanced['时效性']:.2f} - {t_reason}\n"
                    f"综合评分: {enhanced['综合评分']:.2f} - 等级: {enhanced['质量等级']}"
                )
        except Exception as e:
            print(f"维度评估失败: {e}")
        return enhanced

    def _evaluate_local_with_sflt(self, head_entity, relation, tail_entity, fallback_reason=None):
        """使用本地启发式评估并附加 SFLT 四维评分。"""
        local_evaluation = self._quick_local_evaluate(head_entity, relation, tail_entity)
        if not local_evaluation:
            local_evaluation = {
                '合理性': 0.5,
                '完整性': 0.5,
                '差异性': 0.5,
                '逻辑一致性': 0.5,
                '总体质量': 0.5,
                '解释': '本地快速评估失败，已返回默认分值。'
            }
        if fallback_reason:
            local_evaluation['解释'] = f"{local_evaluation['解释']}\n[LLM不可用，已自动回退本地评估：{fallback_reason}]"
        return self._attach_sflt_scores(head_entity, relation, tail_entity, local_evaluation, append_detail=True)

    @cache_result(llm_cache)
    def evaluate_triple(self, head_entity, relation, tail_entity, reference_text=None):
        """评估单个三元组：前端 AI 配置就绪时调用对应大模型，否则或异常时回退本地 SFLT 评估。"""
        cfg = self._get_runtime_config()
        if not is_llm_ready(cfg):
            print(f"在线大模型未启用或未就绪，使用本地 SFLT 评估: {head_entity} - {relation} - {tail_entity}")
            return self._evaluate_local_with_sflt(head_entity, relation, tail_entity)
        
        # 获取知识图谱上下文信息
        kg_context = self._get_kg_context(head_entity, relation, tail_entity)
        ref_block = f"\n参考原文本：\n{reference_text[:1200]}\n" if reference_text else ""
        
        # 构建KG-Contextualized思维链提示词
        prompt = f"""请评估以下小麦病害知识三元组的质量，并给出详细解释。

三元组：[{head_entity}，{relation}，{tail_entity}]

知识图谱上下文信息：
{kg_context}{ref_block}

请按照以下步骤进行评估，先思考再给出最终结果：

步骤1：分析三元组的结构和内容
- 头实体是什么？是否是小麦病害相关的实体？
- 关系是什么？是否符合小麦病害领域的关系类型？
- 尾实体是什么？是否与头实体和关系匹配？
- 参考知识图谱上下文，该三元组是否与现有知识一致？
- 该知识是否包含时间信息？时效性如何？

步骤2：从SFLT四维指标体系进行分析
1. 语义合理性（SP）：该三元组的语义是否合理、准确？
   - 头实体是否是真实的小麦病害或相关概念？
   - 关系是否与头实体和尾实体匹配？
   - 尾实体是否是合理的信息？
   - 语义表达是否清晰、准确？

2. 事实准确性（FA）：该三元组的事实内容是否准确？
   - 尾实体描述的信息是否符合事实？
   - 与知识图谱中的相关信息是否一致？
   - 是否符合农业病理学常识？
   - 信息来源是否可靠？

3. 逻辑一致性（LC）：三元组内部逻辑是否一致，无矛盾？
   - 头实体、关系、尾实体之间是否存在逻辑矛盾？
   - 信息是否自洽？
   - 与领域知识是否一致？
   - 因果关系是否合理？

4. 时效性（T）：该知识的时效性如何？
   - 知识是否包含时间信息？
   - 信息是否是最新的研究成果？
   - 方法是否仍然适用？
   - 时效性对知识价值的影响程度？

步骤3：生成详细解释
- 基于以上分析，生成详细的评估解释
- 说明每个维度的评估理由
- 结合知识图谱上下文提供专业的分析依据
- 计算综合评分和置信区间

请严格按照以下JSON格式输出，不要包含其他内容：
{{
    "语义合理性": 0.85,
    "事实准确性": 0.90,
    "逻辑一致性": 0.88,
    "时效性": 0.85,
    "综合评分": 0.87,
    "置信区间": [0.82, 0.92],
    "解释": "该三元组描述了小麦白粉病的典型症状，符合农业病理学常识。参考知识图谱上下文，该信息与现有知识一致，整体质量较高。时效性良好，方法仍然适用。"
}}"""
        
        # 调用在线大模型（OpenAI 兼容接口）
        headers = self._build_headers(cfg)
        
        data = {
            'model': cfg['model'],
            'messages': [
                {'role': 'system', 'content': '你是一个专业的农业知识质量评估专家，擅长评估小麦病害领域的知识三元组。请严格按照要求的JSON格式输出评估结果。'}, 
                {'role': 'user', 'content': prompt}
            ],
            'temperature': cfg['temperature'],
            'max_tokens': cfg['max_tokens']
        }
        
        try:
            print(f"开始调用大模型({cfg['provider']}/{cfg['model']})评估三元组: {head_entity} - {relation} - {tail_entity}")
            response = requests.post(cfg['base_url'], headers=headers, json=data, timeout=cfg['timeout'])
            response.raise_for_status()
            
            # 解析响应
            result = response.json()
            content = result['choices'][0]['message']['content']
            print(f"LLM返回内容：{content}")
            
            # 提取JSON部分
            start = content.find('{')
            end = content.rfind('}') + 1
            if start != -1 and end != -1:
                json_str = content[start:end]
                # 清理可能的Markdown代码块标记
                json_str = json_str.replace('```json', '').replace('```', '').strip()
                evaluation = json.loads(json_str)
                print(f"解析到的评估结果：{evaluation}")
                
                # 确保所有必需的字段都存在
                required_fields = ['语义合理性', '事实准确性', '逻辑一致性', '时效性', '综合评分', '置信区间', '解释']
                for field in required_fields:
                    if field not in evaluation:
                        if field == '置信区间':
                            evaluation[field] = [0.0, 1.0]
                        else:
                            evaluation[field] = 0.5 if field != '解释' else f'缺少{field}字段'
                
                # 兼容性处理：映射到旧字段名
                evaluation['合理性'] = evaluation['语义合理性']
                evaluation['完整性'] = evaluation['事实准确性']
                evaluation['逻辑一致性'] = evaluation['逻辑一致性']
                evaluation['总体质量'] = evaluation['综合评分']
                evaluation['差异性'] = evaluation['事实准确性']
                
                # 多轮校准机制
                calibrated_evaluation = self._multi_round_calibration(
                    head_entity, relation, tail_entity, evaluation
                )
                
                # 使用融合算法
                triple_data = {
                    'head_entity': head_entity,
                    'relation': relation,
                    'tail_entity': tail_entity
                }
                ml_prediction = self.evaluation_fusion.predict_quality(triple_data, calibrated_evaluation)
                fused_evaluation = self.evaluation_fusion.fuse_evaluations(calibrated_evaluation, ml_prediction)
                print(f"融合评估结果: {fused_evaluation}")
                return fused_evaluation
            else:
                # 如果返回的不是JSON格式，回退到本地 SFLT 评估
                print("无法从LLM返回中提取JSON，回退本地评估")
                return self._evaluate_local_with_sflt(head_entity, relation, tail_entity, "LLM返回格式不符合JSON要求")
        except requests.exceptions.RequestException as e:
            print(f"DeepSeek API请求失败，回退本地评估: {e}")
            return self._evaluate_local_with_sflt(head_entity, relation, tail_entity, f"API请求失败: {str(e)}")
        except json.JSONDecodeError as e:
            print(f"JSON解析失败，回退本地评估: {e}")
            return self._evaluate_local_with_sflt(head_entity, relation, tail_entity, f"JSON解析失败: {str(e)}")
        except Exception as e:
            print(f"LLM评估失败，回退本地评估: {e}")
            import traceback
            traceback.print_exc()
            return self._evaluate_local_with_sflt(head_entity, relation, tail_entity, str(e))
    
    def batch_evaluate(self, triples):
        """批量评估三元组：在线大模型就绪且批量<=20时并发调用 LLM（失败自动回退），否则使用本地 SFLT+融合评估。"""
        if not triples:
            return []

        cfg = self._get_runtime_config()
        if is_llm_ready(cfg) and len(triples) <= 20:
            print(f"使用在线大模型({cfg['provider']}/{cfg['model']})并发评估 {len(triples)} 个三元组")
            workers = min(4, len(triples))
            with ThreadPoolExecutor(max_workers=workers) as executor:
                futures = [
                    executor.submit(
                        self.evaluate_triple,
                        t['head_entity'],
                        t['relation'],
                        t['tail_entity'],
                    )
                    for t in triples
                ]
                return [f.result() for f in futures]

        print(f"使用快速本地批量评估{len(triples)}个三元组")
        evaluations = []
        
        for triple in triples:
            local_evaluation = self._quick_local_evaluate(
                triple['head_entity'],
                triple['relation'],
                triple['tail_entity']
            )
            
            if local_evaluation:
                local_evaluation = self._attach_sflt_scores(
                    triple['head_entity'],
                    triple['relation'],
                    triple['tail_entity'],
                    local_evaluation,
                    append_detail=True
                )
                # 使用融合算法
                ml_prediction = self.evaluation_fusion.predict_quality(triple, local_evaluation)
                fused_evaluation = self.evaluation_fusion.fuse_evaluations(local_evaluation, ml_prediction)
                evaluations.append(fused_evaluation)
            else:
                # 兜底方案
                evaluations.append({
                    '合理性': 0.5,
                    '完整性': 0.5,
                    '差异性': 0.5,
                    '逻辑一致性': 0.5,
                    '总体质量': 0.5,
                    '解释': '快速评估失败'
                })
        
        print(f"快速批量评估完成，共{len(evaluations)}个结果")
        return evaluations
    
    def batch_evaluate_with_context(self, triples, reference_text):
        """基于原文本上下文的批量评估：在线大模型就绪且批量<=10时调用 LLM 结合上下文评估，否则使用本地上下文 SFLT 评估。"""
        if not triples:
            return []

        cfg = self._get_runtime_config()
        if is_llm_ready(cfg) and len(triples) <= 10:
            print(f"使用在线大模型({cfg['provider']}/{cfg['model']})结合原文本评估 {len(triples)} 个三元组")
            workers = min(4, len(triples))
            with ThreadPoolExecutor(max_workers=workers) as executor:
                futures = [
                    executor.submit(
                        self.evaluate_triple,
                        t['head_entity'],
                        t['relation'],
                        t['tail_entity'],
                        reference_text,
                    )
                    for t in triples
                ]
                return [f.result() for f in futures]
        
        print(f"使用原文本上下文批量评估{len(triples)}个三元组")
        print(f"原文本长度：{len(reference_text)}字符")
        
        evaluations = []
        
        # 对原文本进行预处理和关键信息提取
        context_info = self._extract_context_info(reference_text)
        print(f"提取到的上下文信息：{context_info}")
        
        for triple in triples:
            # 使用增强的本地评估（考虑上下文）
            local_evaluation = self._contextual_evaluate(
                triple['head_entity'],
                triple['relation'],
                triple['tail_entity'],
                context_info
            )
            
            if local_evaluation:
                # 先附加 SFLT 四维评分（确保入库字段完整）
                local_evaluation = self._attach_sflt_scores(
                    triple['head_entity'],
                    triple['relation'],
                    triple['tail_entity'],
                    local_evaluation,
                    reference_text=reference_text,
                    append_detail=False
                )
                # 使用融合算法
                ml_prediction = self.evaluation_fusion.predict_quality(triple, local_evaluation)
                fused_evaluation = self.evaluation_fusion.fuse_evaluations(local_evaluation, ml_prediction)
                
                # 添加上下文分析说明
                context_explanation = self._generate_context_explanation(
                    triple, 
                    local_evaluation, 
                    context_info,
                    reference_text
                )
                fused_evaluation['解释'] = context_explanation
                
                evaluations.append(fused_evaluation)
            else:
                # 兜底方案
                evaluations.append({
                    '合理性': 0.5,
                    '完整性': 0.5,
                    '差异性': 0.5,
                    '逻辑一致性': 0.5,
                    '总体质量': 0.5,
                    '解释': '上下文评估失败'
                })
        
        print(f"上下文批量评估完成，共{len(evaluations)}个结果")
        return evaluations
    
    def _get_kg_context(self, head_entity, relation, tail_entity):
        """从知识图谱中获取上下文信息"""
        try:
            if not self.neo4j_manager or not self.neo4j_manager.connected:
                return "知识图谱未连接，无法提供上下文信息"
            
            # 获取头实体的相关关系
            entity_relations = self.neo4j_manager.get_entity_relations(head_entity)
            
            if not entity_relations:
                return f"知识图谱中未找到关于'{head_entity}'的信息"
            
            # 构建上下文信息
            context_parts = []
            context_parts.append(f"知识图谱中关于'{head_entity}'的相关信息：")
            
            # 按关系类型分组
            relations_by_type = {}
            for rel in entity_relations:
                rel_type = rel.get('relation')
                if rel_type not in relations_by_type:
                    relations_by_type[rel_type] = []
                relations_by_type[rel_type].append(rel.get('related_entity'))
            
            # 格式化输出
            for rel_type, entities in relations_by_type.items():
                if entities:
                    unique_entities = list(set(entities))[:5]  # 最多显示5个
                    context_parts.append(f"- {rel_type}：{', '.join(unique_entities)}")
            
            # 限制上下文长度
            context = '\n'.join(context_parts)
            if len(context) > 500:
                context = context[:500] + "...（内容过长，已截断）"
            
            return context
            
        except Exception as e:
            print(f"获取知识图谱上下文失败: {e}")
            return "获取知识图谱上下文失败"
    
    def _multi_round_calibration(self, head_entity, relation, tail_entity, initial_evaluation):
        """多轮校准机制，基于初步评估结果进行校准"""
        try:
            print("开始多轮校准...")
            
            # 分析初步评估结果，识别需要校准的维度
            calibration_needed = []
            if initial_evaluation.get('语义合理性', 0) < 0.7:
                calibration_needed.append('语义合理性')
            if initial_evaluation.get('事实准确性', 0) < 0.7:
                calibration_needed.append('事实准确性')
            if initial_evaluation.get('逻辑一致性', 0) < 0.7:
                calibration_needed.append('逻辑一致性')
            if initial_evaluation.get('时效性', 0) < 0.7:
                calibration_needed.append('时效性')
            
            # 如果所有维度都高于0.7，不需要校准
            if not calibration_needed:
                print("初步评估结果良好，无需校准")
                return initial_evaluation
            
            print(f"需要校准的维度: {calibration_needed}")
            
            # 生成校准提示词
            calibration_prompt = f"""请对以下三元组的评估结果进行校准。

三元组：[{head_entity}，{relation}，{tail_entity}]

初步评估结果：
{json.dumps(initial_evaluation, ensure_ascii=False, indent=2)}

需要校准的维度：{', '.join(calibration_needed)}

请按照以下步骤进行校准：
1. 重新分析三元组的结构和内容
2. 针对需要校准的维度进行深入分析
3. 给出更准确的评分和详细理由
4. 保持其他维度的评分不变
5. 重新计算综合评分和置信区间

请严格按照以下JSON格式输出，不要包含其他内容：
{{
    "语义合理性": 0.85,
    "事实准确性": 0.90,
    "逻辑一致性": 0.88,
    "时效性": 0.85,
    "综合评分": 0.87,
    "置信区间": [0.82, 0.92],
    "解释": "经过重新分析，该三元组的质量评估如下..."
}}
"""
            
            # 调用在线大模型进行校准
            cfg = self._get_runtime_config()
            if not is_llm_ready(cfg):
                return initial_evaluation

            headers = self._build_headers(cfg)
            data = {
                'model': cfg['model'],
                'messages': [
                    {'role': 'system', 'content': '你是一个专业的农业知识质量评估专家，擅长评估小麦病害领域的知识三元组。请严格按照要求的JSON格式输出评估结果。'},
                    {'role': 'user', 'content': calibration_prompt}
                ],
                'temperature': cfg['temperature'],
                'max_tokens': cfg['max_tokens']
            }
            
            print(f"调用大模型({cfg['provider']}/{cfg['model']})进行校准...")
            response = requests.post(cfg['base_url'], headers=headers, json=data, timeout=cfg['timeout'])
            response.raise_for_status()
            
            # 解析响应
            result = response.json()
            content = result['choices'][0]['message']['content']
            print(f"校准响应: {content}")
            
            # 提取校准后的评估结果
            start = content.find('{')
            end = content.rfind('}') + 1
            if start != -1 and end != -1:
                json_str = content[start:end]
                json_str = json_str.replace('```json', '').replace('```', '').strip()
                calibrated = json.loads(json_str)
                
                # 确保所有必需的字段都存在
                for key in initial_evaluation:
                    if key not in calibrated:
                        calibrated[key] = initial_evaluation[key]
                
                # 兼容性处理：映射到旧字段名
                if '语义合理性' in calibrated:
                    calibrated['合理性'] = calibrated['语义合理性']
                if '事实准确性' in calibrated:
                    calibrated['完整性'] = calibrated['事实准确性']
                    calibrated['差异性'] = calibrated['事实准确性']
                if '逻辑一致性' in calibrated:
                    calibrated['逻辑一致性'] = calibrated['逻辑一致性']
                if '综合评分' in calibrated:
                    calibrated['总体质量'] = calibrated['综合评分']
                
                print(f"校准后的评估结果: {calibrated}")
                return calibrated
            else:
                print("无法从校准响应中提取JSON，使用初始评估结果")
                return initial_evaluation
        except Exception as e:
            print(f"多轮校准异常: {e}")
            return initial_evaluation
    
    def _extract_context_info(self, reference_text):
        """从参考文本中提取病害、症状、发病条件、防治措施及关键温湿度统计信息。"""
        import re
        text = reference_text or ''
        diseases_mentioned = sorted(set(re.findall(r'小麦[\u4e00-\u9fa5]{1,6}病', text)))
        symptoms_found = [kw for kw in self.symptom_keywords if kw in text]
        conditions_described = [kw for kw in self.condition_keywords if kw in text]
        treatments_listed = [kw for kw in self.treatment_keywords if kw in text]

        expert_markers = ('农业农村部', '农科院', '防治技术', '病原', '杀菌剂', '悬浮剂', '可湿性粉剂', '乳油', 'g/亩', '克/亩')
        has_expert_content = any(marker in text for marker in expert_markers)

        key_statistics = {}
        temp_match = re.search(r'(\d+(?:\s*[-~～]\s*\d+)?)\s*(?:℃|摄氏度)', text)
        if temp_match:
            key_statistics['temperature'] = temp_match.group(1).replace(' ', '')
        hum_match = re.search(r'(?:相对湿度|湿度)[^0-9]{0,6}(\d+(?:\s*[-~～]\s*\d+)?)\s*%', text)
        if hum_match:
            key_statistics['humidity'] = hum_match.group(1).replace(' ', '')

        return {
            'diseases_mentioned': diseases_mentioned,
            'symptoms_found': symptoms_found,
            'conditions_described': conditions_described,
            'treatments_listed': treatments_listed,
            'has_expert_content': has_expert_content,
            'text_length': len(text),
            'key_statistics': key_statistics,
        }

    def _contextual_evaluate(self, head_entity, relation, tail_entity, context_info):
        """基于上下文的增强评估"""
        try:
            base_score = 0.6
            
            # 基础评分（与普通评估相同）
            head_has_disease = any(keyword in head_entity for keyword in self.disease_keywords)
            if head_has_disease:
                base_score += 0.1
            
            if relation in ['症状', '条件', '防治']:
                base_score += 0.05
            
            tail_length = len(tail_entity)
            if 10 <= tail_length <= 100:
                base_score += 0.05
            
            # 上下文增强评分
            context_bonus = 0.0
            
            # 1. 如果三元组的病害在原文本中被提及，增加可信度
            if head_entity in context_info.get('diseases_mentioned', []):
                context_bonus += 0.08
                print(f"  病害'{head_entity}'在原文本中被提及，+0.08")
            
            # 2. 如果关系类型与原文本内容匹配，增加准确性
            if relation == '症状' and context_info.get('symptoms_found'):
                context_bonus += 0.06
                print(f"  症状关系与原文本内容匹配，+0.06")
            elif relation == '条件' and context_info.get('conditions_described'):
                context_bonus += 0.06
                print(f"  发病条件与原文本内容匹配，+0.06")
            elif relation in ['防治', '措施'] and context_info.get('treatments_listed'):
                context_bonus += 0.06
                print(f"  防治措施与原文本内容匹配，+0.06")
            
            # 3. 如果原文本包含专业内容，提高整体可信度
            if context_info.get('has_expert_content'):
                context_bonus += 0.04
                print(f"  原文本包含专业内容，+0.04")
            
            # 4. 根据原文本长度调整（适中的长度更可靠）
            text_len = context_info.get('text_length', 0)
            if 100 <= text_len <= 2000:  # 适中的文本长度
                context_bonus += 0.02
                print(f"  原文本长度适中({text_len}字符)，+0.02")
            
            # 计算最终分数
            overall_score = min(0.98, max(0.45, base_score + context_bonus))
            
            return {
                '合理性': overall_score,
                '完整性': overall_score - 0.03,
                '差异性': overall_score - 0.03,
                '逻辑一致性': overall_score,
                '总体质量': overall_score,
                'context_bonus': context_bonus,
                'has_context_support': True
            }
        except Exception as e:
            print(f"上下文评估异常: {e}")
            return None
    
    def _generate_context_explanation(self, triple, evaluation, context_info, reference_text):
        """生成基于上下文的评估解释"""
        head_entity = triple['head_entity']
        relation = triple['relation']
        tail_entity = triple['tail_entity']
        
        explanation_parts = []
        
        # 基础评估部分
        explanation_parts.append(f"[基础评估] 该三元组{head_entity}-{relation}-{tail_entity}格式正确。")
        
        # 上下文支持情况
        if evaluation.get('has_context_support'):
            explanation_parts.append("\n[上下文分析]")
            
            # 病害提及检查
            if head_entity in context_info.get('diseases_mentioned', []):
                explanation_parts.append(f"✓ 病害'{head_entity}'在参考文本中被明确提及，增加了评估的可信度。")
            
            # 关系类型匹配
            if relation == '症状' and context_info.get('symptoms_found'):
                symptoms = ', '.join(context_info['symptoms_found'][:3])
                explanation_parts.append(f"✓ 参考文本包含症状相关信息({symptoms}...), 与该三元组的关系类型一致。")
            elif relation == '条件' and context_info.get('conditions_described'):
                conditions = ', '.join(context_info['conditions_described'][:3])
                explanation_parts.append(f"✓ 参考文本包含发病条件信息({conditions}...), 支持该三元组的合理性。")
            elif relation in ['防治', '措施'] and context_info.get('treatments_listed'):
                treatments = ', '.join(context_info['treatments_listed'][:3])
                explanation_parts.append(f"✓ 参考文本包含防治措施信息({treatments}...), 验证了该三元组的实用性。")
            
            # 专业性判断
            if context_info.get('has_expert_content'):
                explanation_parts.append("✓ 参考文本具有专业性和权威性，提升了评估的可靠性。")
            
            # 统计数据支持
            stats = context_info.get('key_statistics', {})
            if stats:
                explanation_parts.append(f"✓ 参考文本提供具体数据支持(温度: {stats.get('temperature', 'N/A')}℃, 湿度: {stats.get('humidity', 'N/A')}%)。")
            
            # 上下文加分
            bonus = evaluation.get('context_bonus', 0)
            if bonus > 0:
                explanation_parts.append(f"\n[综合评价] 基于参考文本的上下文分析，该三元组获得额外{bonus:.2f}分的加分，总体评分为{evaluation['总体质量']:.2f}。")
        
        return '\n'.join(explanation_parts)
    
    def _fallback_batch_evaluate(self, triples):
        """回退方案：逐个评估三元组"""
        print("使用回退方案：逐个评估")
        evaluations = []
        for triple in triples:
            evaluation = self.evaluate_triple(
                triple['head_entity'],
                triple['relation'],
                triple['tail_entity']
            )
            evaluations.append(evaluation)
        return evaluations
    
    def generate_disease_suggestion(self, disease_names, extracted_text):
        """根据识别出的病害生成防治建议：在线大模型就绪时优先由大模型生成，失败时回退本地病害库。"""
        if not disease_names:
            disease_names = ['小麦病害']
        
        # 去重，避免重复的病害名称
        disease_names = list(dict.fromkeys(disease_names))

        # 若前端已启用并配置在线大模型，优先生成针对性建议
        cfg = self._get_runtime_config()
        if is_llm_ready(cfg):
            try:
                names_str = '、'.join(disease_names[:5])
                context_snippet = f"\n参考文本：{extracted_text[:800]}" if extracted_text else ""
                prompt = (
                    f"请针对以下小麦病害生成简明、规范、可落地的防治建议：{names_str}。{context_snippet}\n"
                    "每种病害请严格按如下四段格式输出（纯文本，不要使用 Markdown 符号）：\n"
                    "【病害名称】\n"
                    "识别要点：...\n"
                    "发病条件：...\n"
                    "防治措施：1. 农业防治：... 2. 化学防治：... 3. 生物防治：...\n"
                    "注意事项：..."
                )
                resp = requests.post(
                    cfg['base_url'],
                    headers=self._build_headers(cfg),
                    json={
                        'model': cfg['model'],
                        'messages': [
                            {'role': 'system', 'content': '你是农业植保专家，请提供科学准确的小麦病害防治建议，严禁推荐国家禁限用高毒农药。'},
                            {'role': 'user', 'content': prompt},
                        ],
                        'temperature': min(0.5, cfg['temperature']),
                        'max_tokens': min(1200, cfg['max_tokens']),
                    },
                    timeout=min(20, cfg['timeout']),
                )
                resp.raise_for_status()
                ai_text = resp.json().get('choices', [{}])[0].get('message', {}).get('content', '').strip()
                if ai_text:
                    return ai_text
            except Exception as e:
                print(f"大模型生成防治建议失败，回退本地病害知识库: {e}")
        
        # 针对常见小麦病害的个性化防治建议
        disease_suggestions = {
            '小麦赤霉病': {
                '识别要点': '小麦赤霉病主要发生在穗期，初期在小穗颖壳上出现水渍状淡褐色斑点，后扩展为褐色或暗褐色病斑，潮湿时病部产生粉红色霉层。',
                '发病条件': '小麦扬花期遇连续阴雨天气，湿度大，温度在15-30℃之间，容易发生赤霉病。',
                '防治措施': '1. 农业防治：选用抗病品种，合理密植，加强田间管理。\n2. 化学防治：在小麦扬花期，喷施多菌灵、戊唑醇等杀菌剂，间隔7-10天喷一次，连续喷2-3次。\n3. 生物防治：利用有益微生物如木霉菌、芽孢杆菌等抑制病原菌。',
                '注意事项': '1. 及时收获，避免雨后收获导致麦粒发芽。\n2. 病麦不能用于饲料，以免引起动物中毒。\n3. 合理轮作，避免连作。'
            },
            '小麦白粉病': {
                '识别要点': '小麦白粉病主要危害叶片、叶鞘和茎秆，初期出现白色粉状霉层，后期霉层变为灰白色或灰褐色，严重时叶片发黄枯死。',
                '发病条件': '适宜温度为15-20℃，相对湿度80%以上，光照不足，通风不良的田块容易发生。',
                '防治措施': '1. 农业防治：选用抗病品种，合理密植，加强田间通风透光。\n2. 化学防治：在发病初期喷施三唑酮、戊唑醇等杀菌剂，间隔7-10天喷一次。\n3. 生物防治：利用白粉寄生菌等有益微生物。',
                '注意事项': '1. 及时清除病残体，减少菌源。\n2. 合理施肥，避免偏施氮肥。\n3. 加强田间管理，增强植株抗病能力。'
            },
            '小麦条锈病': {
                '识别要点': '小麦条锈病主要危害叶片，初期出现褪绿斑点，后形成黄色粉疱，排列成虚线状，后期变为黑色疱斑。',
                '发病条件': '适宜温度为10-15℃，相对湿度80%以上，春季温度回升后容易发生。',
                '防治措施': '1. 农业防治：选用抗病品种，合理密植，加强田间管理。\n2. 化学防治：在发病初期喷施三唑酮、戊唑醇等杀菌剂，间隔7-10天喷一次。\n3. 生物防治：利用有益微生物抑制病原菌。',
                '注意事项': '1. 及时清除病残体，减少菌源。\n2. 合理轮作，避免连作。\n3. 加强田间管理，增强植株抗病能力。'
            },
            '小麦纹枯病': {
                '识别要点': '小麦纹枯病主要危害茎基部，初期出现褐色斑点，后扩展为云纹状病斑，严重时茎基部腐烂，植株倒伏。',
                '发病条件': '适宜温度为15-20℃，相对湿度80%以上，播种过早、密度过大的田块容易发生。',
                '防治措施': '1. 农业防治：选用抗病品种，合理密植，加强田间管理。\n2. 化学防治：在播种前用粉锈宁等药剂拌种，发病初期喷施井冈霉素、戊唑醇等杀菌剂。\n3. 生物防治：利用木霉菌等有益微生物。',
                '注意事项': '1. 及时清除病残体，减少菌源。\n2. 合理轮作，避免连作。\n3. 加强田间管理，增强植株抗病能力。'
            },
            '小麦全蚀病': {
                '识别要点': '小麦全蚀病主要危害根部和茎基部，初期根部出现褐色病斑，后扩展为黑褐色，严重时整株枯死。',
                '发病条件': '适宜温度为15-20℃，土壤湿度大，连作田块容易发生。',
                '防治措施': '1. 农业防治：选用抗病品种，合理轮作，加强田间管理。\n2. 化学防治：在播种前用三唑酮等药剂拌种，发病初期喷施三唑酮等杀菌剂。\n3. 生物防治：利用有益微生物抑制病原菌。',
                '注意事项': '1. 及时清除病残体，减少菌源。\n2. 合理轮作，避免连作。\n3. 加强田间管理，增强植株抗病能力。'
            },
            '小麦叶锈病': {
                '识别要点': '小麦叶锈病主要危害叶片，初期出现褪绿斑点，后形成橙黄色粉疱，散生分布，后期变为黑色疱斑。',
                '发病条件': '适宜温度为15-25℃，相对湿度80%以上，春季温度回升后容易发生。',
                '防治措施': '1. 农业防治：选用抗病品种，合理密植，加强田间管理。\n2. 化学防治：在发病初期喷施三唑酮、戊唑醇等杀菌剂，间隔7-10天喷一次。\n3. 生物防治：利用有益微生物抑制病原菌。',
                '注意事项': '1. 及时清除病残体，减少菌源。\n2. 合理轮作，避免连作。\n3. 加强田间管理，增强植株抗病能力。'
            },
            '小麦秆锈病': {
                '识别要点': '小麦秆锈病主要危害茎秆和叶鞘，初期出现褪绿斑点，后形成红褐色粉疱，散生分布，后期变为黑色疱斑。',
                '发病条件': '适宜温度为20-25℃，相对湿度80%以上，夏季温度高、湿度大的地区容易发生。',
                '防治措施': '1. 农业防治：选用抗病品种，合理密植，加强田间管理。\n2. 化学防治：在发病初期喷施三唑酮、戊唑醇等杀菌剂，间隔7-10天喷一次。\n3. 生物防治：利用有益微生物抑制病原菌。',
                '注意事项': '1. 及时清除病残体，减少菌源。\n2. 合理轮作，避免连作。\n3. 加强田间管理，增强植株抗病能力。'
            },
            '小麦黑穗病': {
                '识别要点': '小麦黑穗病主要危害穗部，病穗变为黑粉，外包薄膜，破裂后散出黑粉。',
                '发病条件': '种子带菌，土壤带菌，播种过深，土壤湿度大容易发生。',
                '防治措施': '1. 农业防治：选用抗病品种，合理轮作，加强田间管理。\n2. 化学防治：在播种前用三唑酮等药剂拌种。\n3. 物理防治：温汤浸种，杀死种子表面的病原菌。',
                '注意事项': '1. 及时清除病残体，减少菌源。\n2. 合理轮作，避免连作。\n3. 加强田间管理，增强植株抗病能力。'
            },
            '小麦病毒病': {
                '识别要点': '小麦病毒病主要危害叶片，初期出现黄绿相间的条纹，后叶片发黄、卷曲，严重时植株矮化。',
                '发病条件': '由蚜虫传播，蚜虫发生严重的年份容易发生。',
                '防治措施': '1. 农业防治：选用抗病品种，合理密植，加强田间管理。\n2. 化学防治：防治蚜虫，减少病毒传播。\n3. 生物防治：利用天敌控制蚜虫。',
                '注意事项': '1. 及时清除病残体，减少菌源。\n2. 合理轮作，避免连作。\n3. 加强田间管理，增强植株抗病能力。'
            },
            '小麦黄矮病': {
                '识别要点': '小麦黄矮病主要危害叶片，初期叶片发黄，后扩展为全株发黄，植株矮化。',
                '发病条件': '由蚜虫传播，蚜虫发生严重的年份容易发生。',
                '防治措施': '1. 农业防治：选用抗病品种，合理密植，加强田间管理。\n2. 化学防治：防治蚜虫，减少病毒传播。\n3. 生物防治：利用天敌控制蚜虫。',
                '注意事项': '1. 及时清除病残体，减少菌源。\n2. 合理轮作，避免连作。\n3. 加强田间管理，增强植株抗病能力。'
            },
            '小麦丛矮病': {
                '识别要点': '小麦丛矮病主要危害叶片，初期叶片出现黄绿相间的条纹，后植株矮化，分蘖增多。',
                '发病条件': '由灰飞虱传播，灰飞虱发生严重的年份容易发生。',
                '防治措施': '1. 农业防治：选用抗病品种，合理密植，加强田间管理。\n2. 化学防治：防治灰飞虱，减少病毒传播。\n3. 生物防治：利用天敌控制灰飞虱。',
                '注意事项': '1. 及时清除病残体，减少菌源。\n2. 合理轮作，避免连作。\n3. 加强田间管理，增强植株抗病能力。'
            },
            '小麦根腐病': {
                '识别要点': '小麦根腐病主要危害根部，初期根部出现褐色病斑，后扩展为黑褐色，严重时根部腐烂。',
                '发病条件': '土壤湿度大，连作田块容易发生。',
                '防治措施': '1. 农业防治：选用抗病品种，合理轮作，加强田间管理。\n2. 化学防治：在播种前用三唑酮等药剂拌种，发病初期喷施三唑酮等杀菌剂。\n3. 生物防治：利用有益微生物抑制病原菌。',
                '注意事项': '1. 及时清除病残体，减少菌源。\n2. 合理轮作，避免连作。\n3. 加强田间管理，增强植株抗病能力。'
            },
            '小麦颖枯病': {
                '识别要点': '小麦颖枯病主要危害颖壳，初期出现褐色斑点，后扩展为褐色病斑，严重时颖壳干枯。',
                '发病条件': '适宜温度为15-20℃，相对湿度80%以上，抽穗期遇阴雨天气容易发生。',
                '防治措施': '1. 农业防治：选用抗病品种，合理密植，加强田间管理。\n2. 化学防治：在抽穗期喷施三唑酮、戊唑醇等杀菌剂。\n3. 生物防治：利用有益微生物抑制病原菌。',
                '注意事项': '1. 及时清除病残体，减少菌源。\n2. 合理轮作，避免连作。\n3. 加强田间管理，增强植株抗病能力。'
            },
            '小麦叶枯病': {
                '识别要点': '小麦叶枯病主要危害叶片，初期出现褐色斑点，后扩展为褐色病斑，严重时叶片干枯。',
                '发病条件': '适宜温度为15-20℃，相对湿度80%以上，抽穗期遇阴雨天气容易发生。',
                '防治措施': '1. 农业防治：选用抗病品种，合理密植，加强田间管理。\n2. 化学防治：在抽穗期喷施三唑酮、戊唑醇等杀菌剂。\n3. 生物防治：利用有益微生物抑制病原菌。',
                '注意事项': '1. 及时清除病残体，减少菌源。\n2. 合理轮作，避免连作。\n3. 加强田间管理，增强植株抗病能力。'
            }
        }
        
        # 生成针对具体病害的建议
        all_suggestions = []
        for disease in disease_names:
            if disease in disease_suggestions:
                suggestion = f"【{disease}】\n"
                suggestion += f"识别要点：{disease_suggestions[disease]['识别要点']}\n"
                suggestion += f"发病条件：{disease_suggestions[disease]['发病条件']}\n"
                suggestion += f"防治措施：{disease_suggestions[disease]['防治措施']}\n"
                suggestion += f"注意事项：{disease_suggestions[disease]['注意事项']}"
                all_suggestions.append(suggestion)
            else:
                # 如果是未知病害，使用通用建议
                suggestion = f"【{disease}】\n"
                suggestion += "识别要点：根据当前信息，请注意观察田间症状，确认病害类型。\n"
                suggestion += "发病条件：适宜温度为15-20℃，相对湿度80%以上，容易发生。\n"
                suggestion += "防治措施：1. 农业防治：选用抗病品种，合理密植，加强田间管理。\n2. 化学防治：在发病初期喷施杀菌剂。\n3. 生物防治：利用有益微生物抑制病原菌。\n"
                suggestion += "注意事项：1. 及时清除病残体，减少菌源。\n2. 合理轮作，避免连作。\n3. 加强田间管理，增强植株抗病能力。"
                all_suggestions.append(suggestion)
        
        return '\n\n'.join(all_suggestions)
    
    async def async_evaluate(self, head_entity, relation, tail_entity):
        """异步评估三元组"""
        loop = asyncio.get_event_loop()
        with ThreadPoolExecutor() as executor:
            result = await loop.run_in_executor(
                executor,
                self.evaluate_triple,
                head_entity,
                relation,
                tail_entity
            )
        return result
    
    async def async_batch_evaluate(self, triples):
        """异步批量评估三元组"""
        tasks = []
        for triple in triples:
            task = self.async_evaluate(
                triple['head_entity'],
                triple['relation'],
                triple['tail_entity']
            )
            tasks.append(task)
        
        results = await asyncio.gather(*tasks)
        return results
    
    async def async_batch_evaluate_with_context(self, triples, reference_text):
        """异步批量评估三元组（带上下文）"""
        loop = asyncio.get_event_loop()
        with ThreadPoolExecutor() as executor:
            result = await loop.run_in_executor(
                executor,
                self.batch_evaluate_with_context,
                triples,
                reference_text
            )
        return result
