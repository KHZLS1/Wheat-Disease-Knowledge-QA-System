def calculate_precision(tp, fp):
    """计算精确率
    tp: 真阳性（模型判定为错误且实际错误的数量）
    fp: 假阳性（模型判定为错误但实际正确的数量）
    """
    if tp + fp == 0:
        return 0.0
    return tp / (tp + fp)

def calculate_recall(tp, fn):
    """计算召回率
    tp: 真阳性（模型判定为错误且实际错误的数量）
    fn: 假阴性（模型判定为正确但实际错误的数量）
    """
    if tp + fn == 0:
        return 0.0
    return tp / (tp + fn)

def calculate_f1_score(precision, recall):
    """计算F1分数"""
    if precision + recall == 0:
        return 0.0
    return 2 * (precision * recall) / (precision + recall)

def evaluate_metrics(predictions, ground_truth):
    """评估模型性能
    predictions: 模型预测结果列表，每个元素为0（正确）或1（错误）
    ground_truth: 真实标签列表，每个元素为0（正确）或1（错误）
    """
    tp = 0
    fp = 0
    fn = 0
    
    for pred, true in zip(predictions, ground_truth):
        if pred == 1 and true == 1:
            tp += 1
        elif pred == 1 and true == 0:
            fp += 1
        elif pred == 0 and true == 1:
            fn += 1
    
    precision = calculate_precision(tp, fp)
    recall = calculate_recall(tp, fn)
    f1 = calculate_f1_score(precision, recall)
    
    return {
        'precision': precision,
        'recall': recall,
        'f1': f1,
        'tp': tp,
        'fp': fp,
        'fn': fn
    }
