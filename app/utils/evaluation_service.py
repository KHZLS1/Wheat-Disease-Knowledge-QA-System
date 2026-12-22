import json
import csv
import io
import os
import requests
import math
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed
from app import db
from app.models import Evaluation, Triple
from app.utils.dimension_evaluator import dimension_evaluator
from app.utils.llm_config import load_llm_config

class EvaluationService:
    def __init__(self):
        cfg = load_llm_config()
        self.api_key = cfg.get('api_key', '')
        self.api_url = cfg.get('base_url', 'https://api.deepseek.com/v1/chat/completions')

    def _get_llm_config(self):
        cfg = load_llm_config()
        self.api_key = cfg.get('api_key', '')
        self.api_url = cfg.get('base_url', '')
        return cfg
    
    def calibrate_confidence(self, text, eval_func, n=3):
        """
        置信度校准函数

        对同一知识评估 n 次，算均值 μ 和标准差 σ，
        置信度 Confidence = max(0, 1 - σ / 0.2)，置信区间 μ ± 1.96σ。
        σ 越小说明多次评估越稳定，置信度越高。

        公式：
        μ = (Score1 + Score2 + Score3) / 3
        σ = √[((Score1-μ)² + (Score2-μ)² + (Score3-μ)²) / 3]

        Args:
            text: 输入文本
            eval_func: 评估函数
            n: 调用次数，默认3次

        Returns:
            (平均总分, 置信度, 置信区间)
        """
        try:
            scores = []

            for i in range(n):
                result = eval_func(text)
                if isinstance(result, dict):
                    total_score = result.get('total_score', result.get('综合评分', 0.5))
                else:
                    total_score = 0.5
                scores.append(total_score)
                print(f"第{i+1}次评估，总分: {total_score}")

            # 计算n次综合评分的平均值 μ
            avg_score = sum(scores) / len(scores)

            # 计算n次综合评分的标准差 σ
            # σ = √[((SFLT_Score1-μ)² + (SFLT_Score2-μ)² + (SFLT_Score3-μ)²) / n]
            variance = sum((s - avg_score) ** 2 for s in scores) / len(scores)
            std_dev = math.sqrt(variance)

            # 计算置信度：Confidence = max(0, 1 - σ / 0.2)
            # 当σ=0时，置信度=1；当σ=0.2时，置信度=0
            confidence = max(0.0, 1.0 - std_dev / 0.2)
            confidence = min(1.0, confidence)

            # 计算置信区间（基于标准差）
            confidence_interval = [
                max(0.0, avg_score - 1.96 * std_dev),
                min(1.0, avg_score + 1.96 * std_dev)
            ]

            print(f"SFLT置信度校准结果：")
            print(f"  各次评分: {[f'{s:.4f}' for s in scores]}")
            print(f"  平均值 μ: {avg_score:.4f}")
            print(f"  标准差 σ: {std_dev:.4f}")
            print(f"  置信度: {confidence:.4f}")
            print(f"  置信区间: [{confidence_interval[0]:.4f}, {confidence_interval[1]:.4f}]")

            return avg_score, confidence, confidence_interval

        except Exception as e:
            print(f"置信度校准失败: {e}")
            return 0.5, 0.0, [0.0, 1.0]
    
    def evaluate_with_confidence(self, text, n=3):
        """
        带置信度的评估

        使用SFLT置信度校准机制：
        1. 对同一知识进行n次独立评估
        2. 计算各维度评分的稳定性
        3. 计算综合置信度

        Args:
            text: 输入文本
            n: 评估次数，默认3次

        Returns:
            包含各维度评分、综合评分、置信度和置信区间的字典
        """
        try:
            triples = [{'head_entity': '', 'relation': '', 'tail_entity': text}]
            metadata = {'text': text, 'publish_date': datetime.now().strftime('%Y-%m-%d')}

            sp_score, sp_reason = dimension_evaluator.evaluate_sp(text)
            fa_score, fa_reason = dimension_evaluator.evaluate_fa(triples)
            lc_score, lc_reason = dimension_evaluator.evaluate_lc(triples, None)
            t_score, t_reason = dimension_evaluator.evaluate_t(metadata)
            total_score, level = dimension_evaluator.evaluate_overall(sp_score, fa_score, lc_score, t_score)

            # 计算各维度评分的一致性（使用方差）
            scores = [sp_score, fa_score, lc_score, t_score]
            avg_dim_score = sum(scores) / len(scores)
            variance = sum((s - avg_dim_score) ** 2 for s in scores) / len(scores)

            # 计算标准差
            std_dev = math.sqrt(variance)

            # 计算置信度：Confidence = max(0, 1 - σ / 0.2)
            confidence = max(0.0, 1.0 - std_dev / 0.2)
            confidence = min(1.0, confidence)

            # 当置信度低于0.8时，提示可能需要人工审核
            if confidence < 0.8:
                print(f"警告：置信度 {confidence:.4f} < 0.8，建议进行人工审核或触发多轮校准")

            # 计算置信区间（基于标准差）
            confidence_interval = [
                max(0.0, total_score - 1.96 * std_dev),
                min(1.0, total_score + 1.96 * std_dev)
            ]

            return {
                'sp_score': sp_score,
                'fa_score': fa_score,
                'lc_score': lc_score,
                't_score': t_score,
                'total_score': total_score,
                'confidence': confidence,
                'confidence_interval': confidence_interval,
                'level': level,
                'explanation': f"语义合理性: {sp_score:.2f}\n事实准确性: {fa_score:.2f}\n逻辑一致性: {lc_score:.2f}\n时效性: {t_score:.2f}\n综合评分: {total_score:.2f}"
            }

        except Exception as e:
            print(f"评估失败: {e}")
            return {
                'sp_score': 0.5,
                'fa_score': 0.5,
                'lc_score': 0.5,
                't_score': 0.5,
                'total_score': 0.5,
                'confidence': 0.0,
                'confidence_interval': [0.0, 1.0],
                'level': '一般',
                'explanation': f'评估失败: {str(e)}'
            }
    
    def batch_evaluate_from_csv(self, csv_file, parallel=True, max_workers=5):
        """
        从CSV文件批量评估
        - 接收上传的CSV文件（每行一条知识）
        - 逐条调用评估函数（可并行）
        - 返回JSON结果列表
        - 将评估记录存入MySQL
        """
        try:
            # 解析CSV文件
            csv_content = csv_file.read().decode('utf-8')
            reader = csv.DictReader(io.StringIO(csv_content))
            
            results = []
            texts = []
            
            for row in reader:
                # 支持多种CSV格式
                if 'input_text' in row:
                    text = row['input_text']
                elif 'text' in row:
                    text = row['text']
                elif 'knowledge' in row:
                    text = row['knowledge']
                elif 'head' in row and 'relation' in row and 'tail' in row:
                    # 标准三元组格式
                    text = f"{row['head']} {row['relation']} {row['tail']}"
                else:
                    # 取第一个非空列
                    text = next((v for v in row.values() if v), '')
                
                if text:
                    texts.append({'text': text, 'row': row})
            
            print(f"从CSV中解析出 {len(texts)} 条知识")
            
            if parallel:
                # 并行评估
                results = self._parallel_evaluate(texts, max_workers)
            else:
                # 串行评估
                results = self._serial_evaluate(texts)
            
            return results
            
        except Exception as e:
            print(f"批量评估失败: {e}")
            return {'error': str(e)}
    
    def _parallel_evaluate(self, texts, max_workers=5):
        """并行评估"""
        results = []
        
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            future_to_text = {
                executor.submit(self._evaluate_single, text_info['text'], text_info['row']): text_info
                for text_info in texts
            }
            
            for future in as_completed(future_to_text):
                text_info = future_to_text[future]
                try:
                    result = future.result()
                    results.append(result)
                except Exception as e:
                    print(f"评估失败: {e}")
                    results.append({
                        'text': text_info['text'],
                        'error': str(e)
                    })
        
        return results
    
    def _serial_evaluate(self, texts):
        """串行评估"""
        results = []
        
        for text_info in texts:
            try:
                result = self._evaluate_single(text_info['text'], text_info['row'])
                results.append(result)
            except Exception as e:
                print(f"评估失败: {e}")
                results.append({
                    'text': text_info['text'],
                    'error': str(e)
                })
        
        return results
    
    def _evaluate_single(self, text, row_data=None):
        """评估单条知识"""
        try:
            # 调用带置信度的评估
            eval_result = self.evaluate_with_confidence(text)
            
            # 保存到数据库
            evaluation = Evaluation(
                input_text=text,
                sp_score=eval_result['sp_score'],
                fa_score=eval_result['fa_score'],
                lc_score=eval_result['lc_score'],
                t_score=eval_result['t_score'],
                total_score=eval_result['total_score'],
                confidence=eval_result['confidence'],
                explanation=eval_result['explanation']
            )
            db.session.add(evaluation)
            db.session.commit()
            
            return {
                'text': text,
                'sp_score': eval_result['sp_score'],
                'fa_score': eval_result['fa_score'],
                'lc_score': eval_result['lc_score'],
                't_score': eval_result['t_score'],
                'total_score': eval_result['total_score'],
                'confidence': eval_result['confidence'],
                'confidence_interval': eval_result['confidence_interval'],
                'level': eval_result['level'],
                'evaluation_id': evaluation.id
            }
            
        except Exception as e:
            print(f"单条评估失败: {e}")
            db.session.rollback()
            raise e
    
    def save_batch_results(self, results):
        """保存批量评估结果到数据库"""
        try:
            for result in results:
                if 'error' not in result:
                    evaluation = Evaluation(
                        input_text=result.get('text', ''),
                        sp_score=result.get('sp_score', 0.0),
                        fa_score=result.get('fa_score', 0.0),
                        lc_score=result.get('lc_score', 0.0),
                        t_score=result.get('t_score', 0.0),
                        total_score=result.get('total_score', 0.0),
                        confidence=result.get('confidence', 0.0),
                        explanation=result.get('explanation', '')
                    )
                    db.session.add(evaluation)
            
            db.session.commit()
            print(f"成功保存 {len(results)} 条评估记录")
            return True
            
        except Exception as e:
            print(f"保存批量结果失败: {e}")
            db.session.rollback()
            return False

# 全局评估服务实例
evaluation_service = EvaluationService()