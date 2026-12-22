import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.model_selection import train_test_split
from sklearn.metrics import mean_squared_error
import joblib
import os
from app.models import Evaluation, Triple
from app import db

class EvaluationFusion:
    def __init__(self):
        self.model_path = 'app/utils/models/evaluation_model.joblib'
        self.model = self._load_model()
        
    def _load_model(self):
        """加载或创建评估模型"""
        if os.path.exists(self.model_path):
            try:
                return joblib.load(self.model_path)
            except Exception as e:
                print(f"加载模型失败: {e}")
                return self._train_model()
        else:
            return self._train_model()
    
    def _train_model(self):
        """训练评估模型"""
        try:
            # 获取历史评估数据
            evaluations = Evaluation.query.all()
            if len(evaluations) < 10:
                # 数据不足，使用默认模型
                print("历史数据不足，使用默认随机森林模型")
                return RandomForestRegressor(n_estimators=100, random_state=42)
            
            # 准备训练数据
            X = []
            y = []
            
            for eval in evaluations:
                triple = Triple.query.get(eval.triple_id)
                if triple:
                    # 提取特征
                    features = self._extract_features(triple, eval)
                    X.append(features)
                    y.append(eval.overall_quality)
            
            if not X:
                return RandomForestRegressor(n_estimators=100, random_state=42)
            
            # 训练模型
            X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)
            model = RandomForestRegressor(n_estimators=100, random_state=42)
            model.fit(X_train, y_train)
            
            # 评估模型
            y_pred = model.predict(X_test)
            mse = mean_squared_error(y_test, y_pred)
            print(f"模型训练完成，MSE: {mse}")
            
            # 保存模型
            os.makedirs(os.path.dirname(self.model_path), exist_ok=True)
            joblib.dump(model, self.model_path)
            
            return model
        except Exception as e:
            print(f"训练模型失败: {e}")
            return RandomForestRegressor(n_estimators=100, random_state=42)
    
    def _extract_features(self, triple, evaluation):
        """提取特征"""
        # 基础特征
        features = [
            len(triple.head_entity),
            len(triple.relation),
            len(triple.tail_entity),
            evaluation.rationality,
            evaluation.completeness,
            evaluation.logical_consistency
        ]
        
        # 语义特征
        features.extend(self._semantic_features(triple))
        
        return features
    
    def _semantic_features(self, triple):
        """提取语义特征"""
        # 简单的语义特征
        is_disease_related = 1 if '病' in triple.head_entity else 0
        is_symptom_related = 1 if any(word in triple.relation for word in ['症状', '表现', '特征']) else 0
        is_prevention_related = 1 if any(word in triple.relation for word in ['防治', '措施', '方法']) else 0
        
        return [is_disease_related, is_symptom_related, is_prevention_related]
    
    def predict_quality(self, triple, llm_evaluation):
        """预测三元组质量"""
        try:
            head_entity = triple.get('head_entity', '')
            relation = triple.get('relation', '')
            tail_entity = triple.get('tail_entity', '')

            features = [
                len(head_entity),
                len(relation),
                len(tail_entity),
                llm_evaluation.get('合理性', 0.5),
                llm_evaluation.get('完整性', 0.5),
                llm_evaluation.get('逻辑一致性', 0.5)
            ]
            
            # 添加语义特征
            is_disease_related = 1 if '病' in head_entity else 0
            is_symptom_related = 1 if any(word in relation for word in ['症状', '表现', '特征']) else 0
            is_prevention_related = 1 if any(word in relation for word in ['防治', '措施', '方法']) else 0
            features.extend([is_disease_related, is_symptom_related, is_prevention_related])
            
            # 预测（显式转换为原生 Python float，避免 JSON 序列化 numpy.float64 报错）
            prediction = float(self.model.predict([features])[0])
            return float(max(0.0, min(1.0, prediction)))  # 确保在0-1范围内
        except Exception as e:
            print(f"预测质量失败: {e}")
            return float(llm_evaluation.get('总体质量', 0.5))
    
    def fuse_evaluations(self, llm_evaluation, ml_prediction):
        """融合LLM评估和机器学习预测

        LLM 权重 0.7，ML 权重 0.3，加权得到综合分。
        字段统一使用中文短名（合理性/完整性/逻辑一致性/总体质量），
        对缺失字段用 .get 兜底，避免上游不同评估路径字段不一致导致 KeyError。
        """
        # 加权融合
        weights = {
            'llm': 0.7,  # LLM权重
            'ml': 0.3     # 机器学习权重
        }

        rationality = float(llm_evaluation.get('合理性', llm_evaluation.get('语义合理性', 0.5)))
        completeness = float(llm_evaluation.get('完整性', llm_evaluation.get('事实准确性', 0.5)))
        logic = float(llm_evaluation.get('逻辑一致性', 0.5))
        overall = float(llm_evaluation.get('总体质量', llm_evaluation.get('综合评分', 0.5)))
        ml_pred_val = float(ml_prediction)
        explanation = llm_evaluation.get('解释', '')

        fused_overall = float(max(0.0, min(1.0, weights['llm'] * overall + weights['ml'] * ml_pred_val)))
        fused_evaluation = {
            '合理性': rationality,
            '完整性': completeness,
            '逻辑一致性': logic,
            '总体质量': fused_overall,
            '解释': explanation + "\n[机器学习辅助评估]",
            '差异性': float(llm_evaluation.get('差异性', completeness))
        }

        # 透传额外字段（时效性/综合评分/置信区间/置信度等），避免上层引用缺失
        for key in ('语义合理性', '事实准确性', '时效性', '综合评分', '置信区间', '置信度', '质量等级'):
            if key in llm_evaluation:
                val = llm_evaluation[key]
                if isinstance(val, (np.floating, np.integer)):
                    val = float(val)
                elif isinstance(val, (list, tuple)):
                    val = [float(x) if isinstance(x, (np.floating, np.integer)) else x for x in val]
                fused_evaluation[key] = val

        return fused_evaluation
    
    def update_model(self):
        """更新模型"""
        self.model = self._train_model()
        return self.model
