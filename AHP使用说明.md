# AHP一致性检验功能使用说明

## 📋 目录
- [功能概述](#一功能概述)
- [文件位置](#二文件位置)
- [核心概念](#三核心概念)
- [快速使用](#四快速使用)
- [API说明](#五api说明)
- [核心算法](#六核心算法)
- [与论文一致性](#七与论文一致性)
- [常见问题](#八常见问题)

---

## 一、功能概述

已成功实现AHP层次分析法的一致性检验功能，包括：
- ✅ 判断矩阵构建
- ✅ 权重向量计算（算术平均法）
- ✅ 最大特征值计算
- ✅ 一致性指标CI计算
- ✅ 一致性比率CR计算
- ✅ 一致性判断（CR < 0.1 为通过）
- ✅ 多位专家判断矩阵综合评估

### SFLT四维评估体系

本系统采用SFLT四维知识质量评估体系：
- **SP (Semantic Plausibility)**: 语义合理性
- **FA (Factual Accuracy)**: 事实准确性
- **LC (Logical Consistency)**: 逻辑一致性
- **T (Timeliness)**: 时效性

---

## 二、文件位置

**核心文件**: [app/utils/ahp_calculator.py](app/utils/ahp_calculator.py)

**相关文件**:
- [app/utils/dimension_evaluator.py](app/utils/dimension_evaluator.py) - 各维度评估实现
- [app/utils/evaluation_fusion.py](app/utils/evaluation_fusion.py) - 评估结果融合

---

## 三、核心概念

### 判断矩阵
两两比较各因素的重要性，使用1-9标度法：

| 标度 | 含义 |
|------|------|
| 1 | 两个因素同样重要 |
| 3 | 一个因素比另一个稍微重要 |
| 5 | 一个因素比另一个明显重要 |
| 7 | 一个因素比另一个强烈重要 |
| 9 | 一个因素比另一个极端重要 |
| 2,4,6,8 | 上述相邻判断的中间值 |
| 倒数 | 若因素i与j比较得a_ij，则因素j与i比较得a_ji=1/a_ij |

### 一致性检验
- **CI (Consistency Index)**: 一致性指标
- **RI (Random Index)**: 随机一致性指标
- **CR (Consistency Ratio)**: 一致性比率 = CI / RI
- **判断标准**: CR < 0.1 时认为一致性可接受

---

## 四、快速使用

### 4.1 基础使用

```python
from app.utils.ahp_calculator import AHPCalculator, create_default_sflt_ahp

# 方式1：使用默认的SFLT判断矩阵
calculator = create_default_sflt_ahp()
result = calculator.get_results()

# 方式2：使用论文中的精确值
calculator = create_default_sflt_ahp(use_paper_values=True)

# 方式3：完全自定义判断矩阵
calculator = AHPCalculator()
matrix = [
    [1, 1/2, 1, 1],
    [2, 1, 2, 2],
    [1, 1/2, 1, 1],
    [1, 1/2, 1, 1]
]
calculator.set_judgment_matrix(matrix)
result = calculator.get_results()
```

### 4.2 获取结果

```python
result = calculator.get_results()

print(f"权重分配: {result['weights']}")
print(f"λmax = {result['lambda_max']:.4f}")
print(f"CI = {result['CI']:.4f}")
print(f"CR = {result['CR']:.4f}")
print(f"一致性检验: {'通过 ✓' if result['is_consistent'] else '未通过 ✗'}")
```

### 4.3 生成报告

```python
print(calculator.print_report())
```

**输出示例**:
```
============================================================
AHP层次分析法分析报告
============================================================

1. 判断矩阵
----------------------------------------
维度        SP      FA      LC      T
----------------------------------------
SP            1.00    0.50    1.00    1.00
FA            2.00    1.00    1.00    2.00
LC            1.00    1.00    1.00    1.00
T             1.00    0.50    1.00    1.00

2. 权重分配
----------------------------------------
  语义合理性(SP): 0.2042 (20.42%)
  事实准确性(FA): 0.3458 (34.58%)
  逻辑一致性(LC): 0.2458 (24.58%)
  时效性(T): 0.2042 (20.42%)

3. 一致性检验
----------------------------------------
  最大特征值 (λmax): 4.0605
  一致性指标 (CI): 0.0202
  随机一致性指标 (RI): 0.9000
  一致性比率 (CR): 0.0224

4. 检验结论
----------------------------------------
  ✓ 一致性比率 CR = 0.0224 < 0.1
  ✓ 判断矩阵通过一致性检验
  ✓ 权重分配合理可靠

============================================================
```

### 4.4 多位专家综合评估

```python
from app.utils.ahp_calculator import validate_expert_judgments

# 多位专家的判断矩阵
expert_matrices = [
    [[1, 1/2, 1, 1], [2, 1, 2, 2], [1, 1/2, 1, 1], [1, 1/2, 1, 1]],
    [[1, 1/3, 1, 1], [3, 1, 3, 3], [1, 1/3, 1, 1], [1, 1/3, 1, 1]],
]

# 综合评估
result = validate_expert_judgments(expert_matrices)
print(f"综合权重: {result['average_weights']}")
print(f"平均CR: {result['average_CR']:.4f}")
print(f"全部一致: {result['all_consistent']}")
```

---

## 五、API说明

### 5.1 AHPCalculator类

#### `set_judgment_matrix(matrix)`
设置判断矩阵。

**参数**:
- `matrix`: n×n矩阵，支持两种格式：
  - 带维度名称：`[['SP', 'FA', 'LC', 'T'], [1, 1/2, 1, 1], ...]`
  - 纯数值：`[[1, 1/2, 1, 1], [2, 1, 2, 2], ...]`

**示例**:
```python
calculator = AHPCalculator()
# 方式1：带维度名
calculator.set_judgment_matrix([
    ['SP', 'FA', 'LC', 'T'],
    [1, 1/2, 1, 1],
    [2, 1, 2, 2],
    [1, 1/2, 1, 1],
    [1, 1/2, 1, 1]
])

# 方式2：纯数值
calculator.set_judgment_matrix([
    [1, 1/2, 1, 1],
    [2, 1, 2, 2],
    [1, 1/2, 1, 1],
    [1, 1/2, 1, 1]
])
```

#### `get_results()`
获取完整的AHP计算结果。

**返回值**:
```python
{
    'judgment_matrix': [[1.0, 0.5, 1.0, 1.0], ...],  # 判断矩阵
    'weights': [0.2, 0.4, 0.2, 0.2],                    # 权重向量
    'lambda_max': 4.0,                                    # 最大特征值
    'CI': 0.0,                                           # 一致性指标
    'CR': 0.0,                                           # 一致性比率
    'RI': 0.9,                                           # 随机一致性指标
    'is_consistent': True,                               # 是否通过一致性检验
    'consistency_status': '通过'                        # 检验状态描述
}
```

#### `print_report()`
生成并返回AHP分析报告字符串。

---

### 5.2 辅助函数

#### `create_default_sflt_ahp(use_paper_values=False)`
创建SFLT四维评估体系的AHP计算器。

**参数**:
- `use_paper_values`: 是否使用论文中的精确值（默认False）

**返回值**: `AHPCalculator` 实例

#### `create_paper_exact_ahp()`
创建论文中完全一致的AHP计算器。

**返回值**: `(AHPCalculator, dict)` - 计算器实例和论文参考数据

#### `validate_expert_judgments(expert_matrices)`
验证多位专家的判断矩阵，计算综合权重。

**参数**:
- `expert_matrices`: 专家判断矩阵列表

**返回值**:
```python
{
    'individual_results': [...],  # 各专家结果
    'average_weights': [...],     # 平均权重
    'average_CR': 0.0,            # 平均CR
    'all_consistent': True        # 是否全部通过
}
```

#### `calculate_consistency_from_scores(scores_matrix)`
从评分矩阵计算一致性指标。

---

## 六、核心算法

### 6.1 权重计算（算术平均法）

公式：
```
wi = (1/n) * Σ(a_ij / Σa_kj), j=1,2,...,n
```

步骤：
1. 按列归一化：`a_ij' = a_ij / Σa_kj`
2. 计算行平均值：`wi = (1/n) * Σa_ij'`
3. 归一化：`wi' = wi / Σwi`

### 6.2 一致性检验

```
CI = (λmax - n) / (n - 1)
CR = CI / RI
```

其中：
- **λmax**: 最大特征值
- **n**: 矩阵阶数
- **CI**: 一致性指标
- **RI**: 随机一致性指标（查表获得）
- **CR**: 一致性比率

### 6.3 RI参照表

| 阶数n | RI |
|-------|-----|
| 1     | 0   |
| 2     | 0   |
| 3     | 0.58|
| 4     | 0.90|
| 5     | 1.12|
| 6     | 1.24|
| 7     | 1.32|
| 8     | 1.41|
| 9     | 1.45|
| 10    | 1.49|

---

## 七、与 SFLT 权重体系的一致性

### SFLT 目标权重与数学自洽校验

系统 `dimension_evaluator.py` 采用的 SFLT 四维权重为：

| 维度 | 工程权重 | Saaty 1-9 实算权重 | 精确比值实算权重 |
|------|----------|--------------------|------------------|
| SP (语义合理性) | 0.20 | 0.2042 | 0.2000 |
| FA (事实准确性) | 0.35 | 0.3458 | 0.3500 |
| LC (逻辑一致性) | 0.25 | 0.2458 | 0.2500 |
| T (时效性) | 0.20 | 0.2042 | 0.2000 |

### 本实现提供的两种矩阵模式

1. **Saaty 1-9 标准互反矩阵模式** (`use_paper_values=True`，默认)：
   - 矩阵元素全部取自标准 Saaty 标度（`1, 2, 1/2`）
   - 实算 `λmax = 4.0605`，`CI = 0.0202`，`RI = 0.90`，**`CR = 0.0224 < 0.1`**（通过一致性检验）
   - 权重保留两位小数恰好为 `SP=0.20, FA=0.35, LC=0.25, T=0.20`

2. **精确比值完全一致模式** (`use_paper_values=False`)：
   - 矩阵元素按 `w_i / w_j` 构造（`4/7, 4/5, 7/4, 7/5, 5/4, 5/7`）
   - 实算 `λmax = 4.0000`，`CI = 0.0000`，**`CR = 0.0000 < 0.1`**
   - 权重精确等于 `SP=0.20, FA=0.35, LC=0.25, T=0.20`

---

## 八、常见问题

### Q1: 如何调整判断矩阵？

A: 如果 CR ≥ 0.1，需要调整判断矩阵：
1. 检查互反性是否满足（a_ji = 1/a_ij）
2. 调整差异过大的比较值
3. 重新计算CR直到 < 0.1

### Q2: 如何添加新的评估维度？

A: 
1. 在判断矩阵中增加新维度
2. 更新 RI 参照表（如需要）
3. 修改相关的评估代码

### Q3: 判断矩阵必须是方阵吗？

A: 是的，判断矩阵必须是 n×n 的方阵，且：
- 对角线元素为 1（a_ii = 1）
- 满足互反性（a_ji = 1/a_ij）

### Q4: 如何在实际评估中使用权重？

A:
```python
# 获取权重
weights = result['weights']  # [sp_weight, fa_weight, lc_weight, t_weight]

# 计算综合评分
overall_score = (
    sp_score * weights[0] +
    fa_score * weights[1] +
    lc_score * weights[2] +
    t_score * weights[3]
)
```

---

## 📚 扩展阅读

- [层次分析法(AHP)简介](https://en.wikipedia.org/wiki/Analytic_hierarchy_process)
- [Saaty, T. L. (1980). The Analytic Hierarchy Process]

---

**如有问题，请参考代码注释或提交Issue！**
