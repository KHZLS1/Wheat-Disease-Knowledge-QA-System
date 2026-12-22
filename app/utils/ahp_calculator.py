import numpy as np
from typing import Dict, List, Tuple, Optional

class AHPCalculator:
    """AHP 层次分析法计算器，用于确定 SFLT 各维度权重。

    流程：判断矩阵 -> 列归一化求权重 -> 最大特征值 λmax -> CI -> CR -> 判断是否通过。
    权重用算术平均法：wi = (1/n) × Σ(a_ij / Σa_kj)；
    一致性：CI=(λmax-n)/(n-1)，CR=CI/RI，CR<0.1 通过。
    """

    RI_DICT = {
        1: 0,
        2: 0,
        3: 0.58,
        4: 0.90,
        5: 1.12,
        6: 1.24,
        7: 1.32,
        8: 1.41,
        9: 1.45,
        10: 1.49,
        11: 1.51,
        12: 1.54,
        13: 1.56,
        14: 1.57,
        15: 1.59
    }

    def __init__(self):
        self.judgment_matrix = None
        self.weights = None
        self.lambda_max = None
        self.CI = None
        self.CR = None
        self.is_consistent = None

    def set_judgment_matrix(self, matrix: List[List[float]]) -> None:
        """
        设置判断矩阵

        Args:
            matrix: n×n的判断矩阵，使用1-9标度
                   格式1（带维度名称行）：[['SP', 'FA', 'LC', 'T'], [1, 1/2, 1, 1], ...]
                   格式2（纯数值矩阵）：[[1, 1/2, 1, 1], [2, 1, 2, 2], ...]
        """
        if len(matrix) < 3:
            raise ValueError("判断矩阵至少需要3行")

        if isinstance(matrix[0][0], str):
            self.judgment_matrix = np.array(matrix[1:], dtype=float)
        else:
            self.judgment_matrix = np.array(matrix, dtype=float)

        self._calculate()

    def _calculate(self) -> None:
        """执行完整的AHP计算"""
        self.weights = self._calculate_weights()
        self.lambda_max = self._calculate_lambda_max()
        self.CI = self._calculate_CI()
        self.CR = self._calculate_CR()
        self.is_consistent = self.CR < 0.1

    def _calculate_weights(self) -> List[float]:
        """
        算术平均法求权重：wi = (1/n) * Σ(a_ij / Σa_kj)
        先按列归一化，再取每行平均值。
        """
        n = len(self.judgment_matrix)

        column_sums = self.judgment_matrix.sum(axis=0)

        normalized_matrix = self.judgment_matrix / column_sums

        weights = normalized_matrix.mean(axis=1)

        weights = weights / weights.sum()

        return weights.tolist()

    def _calculate_lambda_max(self) -> float:
        """
        计算最大特征值
        公式：λmax = (1/n) * Σ(AW_i / w_i), i=1,2,...,n
        """
        n = len(self.judgment_matrix)

        weighted_sum = np.dot(self.judgment_matrix, self.weights)

        ratios = weighted_sum / self.weights

        lambda_max = np.mean(ratios)

        return float(lambda_max)

    def _calculate_CI(self) -> float:
        """
        计算一致性指标
        公式：CI = (λmax - n) / (n - 1)
        """
        n = len(self.judgment_matrix)
        CI = (self.lambda_max - n) / (n - 1)
        return float(CI)

    def _calculate_CR(self) -> float:
        """
        计算一致性比率
        公式：CR = CI / RI
        """
        n = len(self.judgment_matrix)
        RI = self.RI_DICT.get(n, 1.0)
        CR = self.CI / RI
        return float(CR)

    def get_results(self) -> Dict:
        """
        获取完整的AHP计算结果

        Returns:
            包含所有计算结果的字典
        """
        return {
            'judgment_matrix': self.judgment_matrix.tolist() if self.judgment_matrix is not None else None,
            'weights': self.weights,
            'lambda_max': self.lambda_max,
            'CI': self.CI,
            'CR': self.CR,
            'RI': self.RI_DICT.get(len(self.judgment_matrix), 1.0) if self.judgment_matrix is not None else None,
            'is_consistent': self.is_consistent,
            'consistency_status': '通过' if self.is_consistent else '未通过'
        }

    def print_report(self) -> str:
        """生成AHP分析报告"""
        if self.judgment_matrix is None:
            return "错误：未设置判断矩阵"

        result = self.get_results()

        report_lines = []
        report_lines.append("=" * 60)
        report_lines.append("AHP层次分析法分析报告")
        report_lines.append("=" * 60)
        report_lines.append("")

        report_lines.append("1. 判断矩阵")
        report_lines.append("-" * 40)
        report_lines.append("维度        SP      FA      LC      T")
        report_lines.append("-" * 40)
        dimensions = ['SP', 'FA', 'LC', 'T']
        for i, dim in enumerate(dimensions):
            row = self.judgment_matrix[i]
            report_lines.append(f"{dim:10s}" + "".join([f"{val:8.2f}" for val in row]))
        report_lines.append("")

        report_lines.append("2. 权重分配")
        report_lines.append("-" * 40)
        dimensions = ['语义合理性(SP)', '事实准确性(FA)', '逻辑一致性(LC)', '时效性(T)']
        for dim_name, weight in zip(dimensions, result['weights']):
            report_lines.append(f"  {dim_name}: {weight:.4f} ({weight*100:.2f}%)")
        report_lines.append("")

        report_lines.append("3. 一致性检验")
        report_lines.append("-" * 40)
        report_lines.append(f"  最大特征值 (λmax): {result['lambda_max']:.4f}")
        report_lines.append(f"  一致性指标 (CI): {result['CI']:.4f}")
        report_lines.append(f"  随机一致性指标 (RI): {result['RI']:.4f}")
        report_lines.append(f"  一致性比率 (CR): {result['CR']:.4f}")
        report_lines.append("")

        report_lines.append("4. 检验结论")
        report_lines.append("-" * 40)
        if result['is_consistent']:
            report_lines.append(f"  ✓ 一致性比率 CR = {result['CR']:.4f} < 0.1")
            report_lines.append("  ✓ 判断矩阵通过一致性检验")
            report_lines.append("  ✓ 权重分配合理可靠")
        else:
            report_lines.append(f"  ✗ 一致性比率 CR = {result['CR']:.4f} >= 0.1")
            report_lines.append("  ✗ 判断矩阵未通过一致性检验")
            report_lines.append("  ✗ 需要调整判断矩阵的取值")
        report_lines.append("")
        report_lines.append("=" * 60)

        return "\n".join(report_lines)


def create_paper_exact_ahp() -> Tuple[AHPCalculator, Dict]:
    """
    创建与 SFLT 权重体系 [SP=0.20, FA=0.35, LC=0.25, T=0.20] 严格数学自洽的
    Saaty 1-9 标度判断矩阵 AHP 计算器。

    判断矩阵（Saaty 1-9 标度，严格互反）：
      SP: [1,   1/2, 1, 1]
      FA: [2,   1,   1, 2]
      LC: [1,   1,   1, 1]
      T:  [1,   1/2, 1, 1]

    实算结果：
      weights ≈ [0.2042, 0.3458, 0.2458, 0.2042]（保留两位小数即 0.20 / 0.35 / 0.25 / 0.20）
      λmax ≈ 4.0605, CI ≈ 0.0202, RI = 0.90, CR ≈ 0.0224 < 0.1（通过一致性检验）

    Returns:
        (计算器实例, 数学一致的参考数据字典)
    """
    calculator = AHPCalculator()

    judgment_matrix = [
        ['SP', 'FA', 'LC', 'T'],
        [1, 1/2, 1, 1],
        [2, 1, 1, 2],
        [1, 1, 1, 1],
        [1, 1/2, 1, 1]
    ]

    calculator.set_judgment_matrix(judgment_matrix)
    actual = calculator.get_results()

    reference = {
        'weights': {
            'SP': round(actual['weights'][0], 2),
            'FA': round(actual['weights'][1], 2),
            'LC': round(actual['weights'][2], 2),
            'T': round(actual['weights'][3], 2),
        },
        'exact_weights': {
            'SP': round(actual['weights'][0], 4),
            'FA': round(actual['weights'][1], 4),
            'LC': round(actual['weights'][2], 4),
            'T': round(actual['weights'][3], 4),
        },
        'lambda_max': round(actual['lambda_max'], 4),
        'CI': round(actual['CI'], 4),
        'CR': round(actual['CR'], 4),
        'RI': actual['RI'],
        'is_consistent': actual['is_consistent'],
        'description': 'Saaty 1-9 标度判断矩阵（与 SFLT 权重 0.20/0.35/0.25/0.20 数学自洽，CR=0.0224 < 0.1）',
    }

    return calculator, reference


def create_default_sflt_ahp(use_paper_values: bool = True) -> AHPCalculator:
    """
    创建 SFLT 四维评估体系的 AHP 计算器。

    Args:
        use_paper_values:
            True（默认）: Saaty 1-9 标度互反矩阵，实算权重 [0.2042, 0.3458, 0.2458, 0.2042]
                         （近似 0.20/0.35/0.25/0.20），CR = 0.0224 < 0.1。
            False: 精确比值完全一致矩阵，实算权重严格为 [0.20, 0.35, 0.25, 0.20]，CR = 0.0000。
    """
    calculator = AHPCalculator()

    if use_paper_values:
        judgment_matrix = [
            ['SP', 'FA', 'LC', 'T'],
            [1, 1/2, 1, 1],
            [2, 1, 1, 2],
            [1, 1, 1, 1],
            [1, 1/2, 1, 1]
        ]
    else:
        judgment_matrix = [
            ['SP', 'FA', 'LC', 'T'],
            [1, 4/7, 4/5, 1],
            [7/4, 1, 7/5, 7/4],
            [5/4, 5/7, 1, 5/4],
            [1, 4/7, 4/5, 1]
        ]

    calculator.set_judgment_matrix(judgment_matrix)

    return calculator


def validate_expert_judgments(expert_matrices: List[List[List[float]]]) -> Dict:
    """
    验证多位专家的判断矩阵，并计算综合权重

    Args:
        expert_matrices: 多个专家的判断矩阵列表，每个矩阵为4×4的数值矩阵

    Returns:
        包含验证结果和综合权重的字典
    """
    all_weights = []
    all_cr_values = []
    consistency_results = []

    for i, matrix in enumerate(expert_matrices):
        calculator = AHPCalculator()
        try:
            calculator.set_judgment_matrix([['SP', 'FA', 'LC', 'T']] + matrix)
            result = calculator.get_results()

            all_weights.append(result['weights'])
            all_cr_values.append(result['CR'])
            consistency_results.append({
                'expert_id': i + 1,
                'CR': result['CR'],
                'is_consistent': result['is_consistent'],
                'weights': result['weights']
            })
        except Exception as e:
            consistency_results.append({
                'expert_id': i + 1,
                'error': str(e)
            })

    avg_weights = np.mean(all_weights, axis=0).tolist() if all_weights else []

    return {
        'individual_results': consistency_results,
        'average_weights': avg_weights,
        'average_CR': np.mean(all_cr_values) if all_cr_values else None,
        'all_consistent': all(r.get('is_consistent', False) for r in consistency_results if 'error' not in r)
    }


def calculate_consistency_from_scores(scores_matrix: np.ndarray) -> Dict:
    """
    从评分矩阵计算一致性指标

    Args:
        scores_matrix: n×n的评分矩阵

    Returns:
        一致性检验结果
    """
    n = len(scores_matrix)

    column_sums = scores_matrix.sum(axis=0)
    normalized = scores_matrix / column_sums
    weights = normalized.mean(axis=1)
    weights = weights / weights.sum()

    weighted_sum = np.dot(scores_matrix, weights)
    ratios = weighted_sum / weights
    lambda_max = np.mean(ratios)

    CI = (lambda_max - n) / (n - 1)
    RI = AHPCalculator.RI_DICT.get(n, 1.0)
    CR = CI / RI

    return {
        'lambda_max': lambda_max,
        'CI': CI,
        'RI': RI,
        'CR': CR,
        'is_consistent': CR < 0.1,
        'weights': weights.tolist()
    }


if __name__ == '__main__':
    print("SFLT四维评估体系 AHP一致性检验")
    print()

    calculator = create_default_sflt_ahp()

    print(calculator.print_report())
    print()

    result = calculator.get_results()
    print("JSON格式结果：")
    import json
    print(json.dumps(result, indent=2, ensure_ascii=False))
