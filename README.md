<div align="center">

# 🌾 小麦病害知识质量评估系统

### Wheat Disease Knowledge Quality Assessment Platform

**融合 SFLT 四维指标体系 · AHP 层次分析权重 · 多厂商 LLM 协同 · 交互式知识图谱**

<p>
  <img src="https://img.shields.io/badge/Python-3.9%2B-1E5631?style=flat-square&logo=python&logoColor=white" alt="Python 3.9+">
  <img src="https://img.shields.io/badge/Flask-3.x-2C7A4B?style=flat-square&logo=flask&logoColor=white" alt="Flask">
  <img src="https://img.shields.io/badge/SQLAlchemy-2.x-1D6F7A?style=flat-square&logo=sqlalchemy&logoColor=white" alt="SQLAlchemy">
  <img src="https://img.shields.io/badge/Scikit--Learn-Fusion_ML-C88A1E?style=flat-square&logo=scikitlearn&logoColor=white" alt="Scikit-Learn">
  <img src="https://img.shields.io/badge/ECharts-5.4-475569?style=flat-square&logo=apacheecharts&logoColor=white" alt="ECharts 5">
  <img src="https://img.shields.io/badge/Tests-18%20Passed-1B7A46?style=flat-square&logo=pytest&logoColor=white" alt="Tests Passed">
  <img src="https://img.shields.io/badge/License-Academic%20%2F%20MIT-64748B?style=flat-square" alt="License">
</p>

<p>
  <a href="#-界面预览">界面预览</a> •
  <a href="#-核心特性">核心特性</a> •
  <a href="#-系统架构">系统架构</a> •
  <a href="#-sflt-评估体系与-ahp-模型">SFLT & AHP 模型</a> •
  <a href="#-前端-ai-大模型配置中心">AI 配置中心</a> •
  <a href="#-快速开始">快速开始</a> •
  <a href="#-核心-api-一览">API 接口</a> •
  <a href="#-自动化测试">测试</a>
</p>

<br/>

<img src="docs/screenshots/workbench.jpg" alt="小麦病害知识质量评估工作台" width="96%" />

<sub>▲ 工作台主界面 · 实时入库与评估趋势（活跃期 / 近 7 日）、SFLT 四维质量雷达、等级分布与顶部全局「AI 配置」入口</sub>

</div>

---

## 📖 项目简介

**小麦病害知识质量评估系统**是一款面向农业知识图谱治理与智能问答场景的 Web 评估平台。系统围绕小麦病害领域的三元组与非结构化植保文献，构建了 **「领域权威知识库 + SFLT 四维量化指标 + AHP 数学自洽权重 + 随机森林融合 + 多厂商大语言模型协同」** 的全链路质量评估方案，并配套提供实时数据工作台、双视图交互式知识图谱、评估历史追踪与可视化模型配置能力。

> **为什么需要这套系统？**
> 农业知识来源分散（文献、农技网页、田间图片与人工整理），普遍存在术语不规范、药剂用量偏差、推荐国家禁限用农药或三元组逻辑冲突等隐患。本系统将原本依赖专家人工审核的流程自动化、可量化、可溯源，在无在线大模型 Key 时亦可依托本地权威知识库与 SFLT 引擎独立运行。

---

## ✨ 核心特性

| 模块 | 核心能力亮点 |
| :--- | :--- |
| 🤖 **可视化 AI 配置中心** | 导航栏一键打开 **「AI 配置」** 弹窗，内置 **10 类主流 OpenAI 兼容厂商预设与手动自定义接口**，支持 API Key 脱敏存储、路径自动规范化、连通性一键实测与异常自动回退本地 SFLT 评估 |
| 📐 **SFLT 四维量化引擎** | 从 **语义合理性（SP）、事实准确性（FA）、逻辑一致性（LC）、时效性（T）** 4 大维度 12 项细粒度子指标打分；内置 32 种常见小麦病害权威知识库、72 项农科标准术语与禁限用农药核验规则 |
| ⚖️ **AHP 权重与 ML 融合** | 内置数学自洽的 Saaty 1–9 标度判断矩阵（`CR = 0.0224 < 0.1`）与精确比值矩阵（`CR = 0.0000`），并结合随机森林回归模型实现 **LLM / 规则 + 机器学习** 双路融合打分 |
| 🕸️ **双视图交互知识图谱** | 支持 **力导向 / 环形** 布局切换、实体语义分类配色、关键词高亮定位、两节点关系路径查找、子图探索与相关实体推荐；同时兼容 SQLite 直连与可选 Neo4j 图数据库同步 |
| 📥 **多源知识采集与去重** | 支持手动录入（可附原文本上下文）、CSV / Excel / TXT / JSON 批量导入、图片 OCR 识别以及网页 / PDF / Word 文档自动三元组抽取，入库自动执行查重与置信度校准 |
| 📊 **实时数据工作台** | 首页统计趋势图支持 **「活跃期 / 近 7 日」** 动态切换，SFLT 四维雷达图与质量等级分布图全部直连数据库实时聚合；全站采用 **Agri-Science Editorial** 农科编辑风设计并适配 100% 缩放单屏浏览 |

---

## 📸 界面预览

<div align="center">
  <img src="docs/screenshots/knowledge-graph.jpg" alt="增强版小麦病害知识图谱" width="96%" />
  <br/>
  <sub><b>增强版知识图谱</b> · 支持力导向 / 环形双视图切换、实体类型图例、语义检索、路径分析与右侧实体详情及关联推荐</sub>
</div>

<br/>

<table>
  <tr>
    <td width="50%" align="center">
      <img src="docs/screenshots/history.jpg" alt="评估历史记录" width="100%" />
      <br/>
      <sub><b>评估历史记录</b> · 全量追溯 SFLT 综合评分、置信度与等级筛选</sub>
    </td>
    <td width="50%" align="center">
      <img src="docs/screenshots/admin.jpg" alt="知识库数据管理后台" width="100%" />
      <br/>
      <sub><b>知识库数据管理</b> · 管理员权限隔离维护病害词条与关联三元组</sub>
    </td>
  </tr>
</table>

---

## 🏛️ 系统架构

<div align="center">
  <img src="docs/architecture.svg" alt="小麦病害知识质量评估系统总体技术架构图" width="98%" />
</div>

---

## 📐 SFLT 评估体系与 AHP 模型

综合质量分采用加权线性模型计算，并自动划分为 **优秀（≥0.80）、良好（0.60–0.80）、一般（0.40–0.60）、较差（<0.40）** 四个等级：

$$\text{SFLT\_Score} = 0.20 \cdot SP + 0.35 \cdot FA + 0.25 \cdot LC + 0.20 \cdot T$$

| 维度 | 工程权重 | 子指标构成 | 核心校验机制 |
| :--- | :---: | :--- | :--- |
| **FA · 事实准确性** | **35%** | 实体准确性 / 关系准确性 / 数值准确性 | 对齐 32 种权威病害库与标准关系集；动态解析药剂推荐用量（容差 ±10%）与制剂浓度（容差 ±5%）、温湿度合理范围 |
| **LC · 逻辑一致性** | **25%** | 三元组间一致性 / 推理链完整性 / 跨源一致性 | 检测时间与剂量冲突、评估「症状 → 诊断/条件 → 防治」推理链与跨源文本相似度 |
| **SP · 语义合理性** | **20%** | 语义流畅度 / 术语规范性 / 语义矛盾检测 | 中文分词丰富度、72 项农科标准术语命中质量、矛盾模式与禁用农药规则核验 |
| **T · 时效性** | **20%** | 知识新鲜度 / 防治适期匹配 / 内容过时检测 | 基于发布时间指数衰减 $e^{-0.001 \cdot \Delta d}$、春秋季麦区适期匹配与禁限用高毒农药复核 |

<details>
<summary><b>展开查看 AHP 判断矩阵与一致性检验数据（已数学自洽）</b></summary>

系统在 [`app/utils/ahp_calculator.py`](app/utils/ahp_calculator.py) 中提供两种模式（详情见 [`AHP使用说明.md`](AHP使用说明.md)）：

| 维度 | SP | FA | LC | T | Saaty 1–9 实算权重 | 精确比值实算权重 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **SP** | 1 | 1/2 | 1 | 1 | `0.2042` (≈ 0.20) | `0.2000` |
| **FA** | 2 | 1 | 1 | 2 | `0.3458` (≈ 0.35) | `0.3500` |
| **LC** | 1 | 1 | 1 | 1 | `0.2458` (≈ 0.25) | `0.2500` |
| **T** | 1 | 1/2 | 1 | 1 | `0.2042` (≈ 0.20) | `0.2000` |

- **Saaty 1–9 标准互反矩阵**：$\lambda_{\max} = 4.0605$，$CI = 0.0202$，$RI = 0.90$，**$CR = 0.0224 < 0.1$（通过一致性检验）**
- **精确比值完全一致矩阵**：$\lambda_{\max} = 4.0000$，$CI = 0.0000$，**$CR = 0.0000 < 0.1$**

</details>

---

## 🤖 前端 AI 大模型配置中心

无需手工编辑环境变量，管理员登录后点击顶部导航栏 **「AI 配置」** 即可完成全部配置：

<div align="center">
  <img src="docs/screenshots/ai-config.jpg" alt="AI 大模型接口配置弹窗" width="76%" />
  <br/>
  <sub>▲ 可视化 AI 大模型接口配置中心 · 10 类主流厂商一键切换、模型快捷芯片、密钥脱敏与连通性测试</sub>
</div>

<br/>

| 厂商预设 | 协议与默认接口 | 默认推荐模型 | 密钥要求 |
| :--- | :--- | :--- | :---: |
| **DeepSeek 深度求索** | `https://api.deepseek.com/v1/chat/completions` | `deepseek-chat` | 必填 |
| **通义千问（阿里云百炼）** | `https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions` | `qwen-plus` | 必填 |
| **智谱清言（GLM）** | `https://open.bigmodel.cn/api/paas/v4/chat/completions` | `glm-4-flash` | 必填 |
| **Kimi（月之暗面）** | `https://api.moonshot.cn/v1/chat/completions` | `moonshot-v1-8k` | 必填 |
| **火山引擎豆包（方舟）** | `https://ark.cn-beijing.volces.com/api/v3/chat/completions` | `doubao-1-5-pro-32k-250115` | 必填 |
| **硅基流动（SiliconFlow）** | `https://api.siliconflow.cn/v1/chat/completions` | `deepseek-ai/DeepSeek-V3` | 必填 |
| **OpenAI** | `https://api.openai.com/v1/chat/completions` | `gpt-4o-mini` | 必填 |
| **Google Gemini** | `https://generativelanguage.googleapis.com/v1beta/openai/chat/completions` | `gemini-2.5-flash` | 必填 |
| **Ollama（本地部署）** | `http://127.0.0.1:11434/v1/chat/completions` | `qwen2.5:7b` | 免 Key |
| **自定义 / 手动配置** | 任意 OpenAI Chat Completions 兼容中转或私有服务 | 用户手动指定 | 可选 |

- **实时生效**：点击 **「测试连接」** 验证延迟与回复后，点击 **「保存并生效」** 即可立即作用于三元组评估、防治建议生成与爬虫抽取，并自动清空旧模型缓存。
- **平滑降级**：未启用在线大模型或接口超时/限流时，系统自动回退本地 SFLT + 随机森林评估，业务零中断。

---

## 🚀 快速开始

### 环境要求

- **Python**：3.9 及以上（已验证 Python 3.13.9）
- **数据库**：默认内置 SQLite（零配置开箱即用）；可选 MySQL 8.0+ / Neo4j 5.x
- **OCR（可选）**：如需解析病害图片文字，可安装 [Tesseract-OCR](https://github.com/tesseract-ocr/tesseract) 并配置中文语言包 `chi_sim`

### 1. 克隆项目与准备虚拟环境

```bash
git clone <your-repository-url>
cd wheat_disease_qa
```

**Windows (PowerShell)**

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

**Linux / macOS**

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 2. 配置环境变量

复制模板并按需修改：

```bash
cp .env.example .env
```

```env
# Flask 会话签名密钥（生产环境请使用随机强密钥）
SECRET_KEY=please-change-this-to-a-random-secret-key

# 首次初始化 admin 账号时的初始密码（可选，默认 admin123）
# ADMIN_INITIAL_PASSWORD=your-strong-password

# 未部署 Neo4j 时设为 false，跳过探测直接以 SQLite 图谱模式秒级启动
ENABLE_NEO4J=false

# 可选数据库与 OCR 路径
# DATABASE_URL=mysql+pymysql://user:password@localhost:3306/wheat_disease
# TESSERACT_CMD=C:\Program Files\Tesseract-OCR\tesseract.exe
```

> 提示：大模型 API Key 推荐登录后直接在右上角 **「AI 配置」** 弹窗填写，配置自动持久化到 `instance/llm_config.json`（已被 `.gitignore` 忽略，不进入版本库）。

### 3. 启动服务

```bash
python app.py
```

浏览器访问 **`http://127.0.0.1:5002`**（管理后台：`http://127.0.0.1:5002/admin`）。

- 默认管理员账号：`admin` / `admin123`（首次登录后可点击导航栏右上角 **钥匙图标** 在线修改密码）。

---

## 🔌 核心 API 一览

<details>
<summary><b>展开查看全部 REST API 端点（均受登录鉴权 / 角色权限保护）</b></summary>

| 分类 | 方法 | 路径 | 权限 | 说明 |
| :--- | :---: | :--- | :---: | :--- |
| **AI 配置** | `GET` | `/api/llm-config` | 登录用户 | 获取脱敏后的当前模型配置与 10 项厂商预设 |
| **AI 配置** | `POST` | `/api/llm-config` | 管理员 + CSRF | 保存前端大模型配置并清空评估缓存 |
| **AI 配置** | `POST` | `/api/llm-config/test` | 管理员 + CSRF | 向目标模型发送连通性测试请求并返回耗时 |
| **质量评估** | `POST` | `/api/evaluate` | 登录用户 | 对单条三元组执行 LLM/SFLT + 融合质量评估 |
| **质量评估** | `POST` | `/api/evaluate_with_confidence` | 登录用户 | 多次采样评估并返回均值、置信度与置信区间 |
| **质量评估** | `POST` | `/api/batch_evaluate` | 登录用户 | 上传 CSV 批量并行评估并入库 |
| **统计分析** | `GET` | `/api/dashboard-analytics` | 登录用户 | 获取工作台真实趋势（`recent_active`/`last_7_days`）、SFLT 均值雷达与等级分布 |
| **知识图谱** | `GET` | `/api/knowledge-graph` | 登录用户 | 获取完整节点、关系边与统计数据 |
| **知识图谱** | `GET` | `/api/kg/search` · `/api/kg/path` · `/api/kg/subgraph` · `/api/kg/statistics` | 登录用户 | 增强图谱检索、最短路径查找、子图与统计 |
| **账号安全** | `POST` | `/api/change-password` | 登录用户 + CSRF | 校验原密码后在线更新密码哈希 |
| **系统监控** | `GET` | `/api/health` | 公开 | 服务健康检查端点 |

</details>

---

## 🛡️ 安全机制

- **认证与权限隔离**：密码采用 Werkzeug 单向加盐哈希存储；页面与 API 统一实施 `@login_required` / `@admin_required` / `@api_login_required` / `@api_admin_required` 角色隔离；会话 Cookie 开启 `HttpOnly` 与 `SameSite=Lax`。
- **全链路 CSRF 防护**：登录、注册、数据上传、后台增删改、在线改密及 AI 配置变更均验证会话级 `csrf_token`（支持隐藏表单字段与 `X-CSRF-Token` 请求头）。
- **爬虫 SSRF 拦截**：采集网页前对目标域名解析出的全部 IP 及每一跳 HTTP 重定向目标执行公网校验，拦截回环（`127.0.0.1` / `localhost`）、私网段（`10.x` / `192.168.x`）、云元数据地址（`169.254.169.254`）与非 `http/https` 协议。
- **上传与渲染防护**：文件上传强制后缀白名单、16 MB 体积上限与安全 UUID 命名；服务端富文本过滤器使用 `MarkupSafe` 转义，前端动态 DOM 拼接全面经过 `escapeHtml()` 转义。
- **密钥隔离**：`.env`、`instance/`（含 SQLite 数据库与 `llm_config.json`）均纳入 `.gitignore`，前端仅展示脱敏密钥（如 `sk-a****6789`）。

---

## 📁 项目结构

```text
wheat_disease_qa/
├── app/
│   ├── __init__.py                     # 应用工厂初始化、安全会话配置与后台异步服务启动
│   ├── models.py                       # ORM 数据模型（Disease / Triple / Evaluation / User / SystemStats）
│   ├── db_init.py                      # 数据库表与示例数据初始化脚本
│   ├── routes/
│   │   ├── auth.py                     # 登录、注册、防开放重定向、在线改密与 CSRF 校验
│   │   ├── main.py                     # 工作台、AI 配置 API、实时统计分析、批量评估与历史记录
│   │   ├── admin.py                    # 病害词条与三元组管理后台
│   │   └── knowledge_graph_enhanced.py # 增强版知识图谱、路径搜索与图谱统计 API
│   └── utils/
│       ├── llm_config.py               # 10 类主流大模型厂商预设、配置持久化与连通性测试
│       ├── llm_evaluator.py            # LLM + SFLT 协同评估器与防治建议生成
│       ├── dimension_evaluator.py      # SFLT 四维 12 项子指标核心计算引擎
│       ├── ahp_calculator.py           # AHP 判断矩阵构建与一致性检验（CR 计算）
│       ├── evaluation_fusion.py        # 随机森林融合预测模型
│       ├── crawler.py                  # 网页 / PDF / Word 采集与 SSRF 公网校验
│       ├── file_handler.py             # CSV / Excel / TXT / JSON 解析与三元组查重入库
│       ├── image_processor.py          # 图片 OCR 识别（动态探测 Tesseract）
│       ├── knowledge_base.py           # 本地权威知识库加载器
│       ├── neo4j_manager.py            # 可选 Neo4j 图数据库管理（短超时防阻塞）
│       └── ...                         # 数据访问、缓存、去重与监控工具
├── data/
│   ├── wheat_disease_authorized_knowledge.json  # 32 种小麦病害权威知识库
│   ├── wheat_disease_terminology.json           # 72 项农科标准术语表
│   ├── banned_pesticides.json                   # 国家禁限用农药名录
│   └── contradiction_patterns.json              # 语义矛盾检测模式库
├── docs/
│   ├── architecture.svg                         # 系统总体技术架构矢量图
│   └── screenshots/                             # README 展示截图资源
├── static/css/theme.css                # Agri-Science Editorial 统一视觉样式表
├── templates/                          # Jinja2 响应式模板（含全局导航与 AI 配置弹窗）
├── tests/test_app_suite.py             # 18 项端到端自动化测试套件（隔离临时库）
├── app.py                              # 应用启动入口
├── requirements.txt                    # Python 依赖清单
├── .env.example                        # 环境变量配置模板
└── AHP使用说明.md / DEPLOYMENT.md / MIGRATIONS.md / LOGIN_SYSTEM_README.md
```

---

## 🧪 自动化测试

测试套件 [`tests/test_app_suite.py`](tests/test_app_suite.py) 使用完全隔离的临时 SQLite 数据库与临时 AI 配置文件，运行测试不会修改正式数据，覆盖认证鉴权、CSRF、SSRF 拦截、AI 配置 CRUD 与脱敏、模拟在线 LLM 与回退机制、真实工作台统计、SFLT 子指标及 AHP 数学一致性：

```bash
pytest tests/test_app_suite.py -v
```

---

## 📚 扩展文档

- 📐 [AHP 层次分析法使用说明](AHP使用说明.md) — 判断矩阵、权重算术平均法与一致性检验详解
- 🚢 [部署指南](DEPLOYMENT.md) — 生产环境部署与 MySQL / Neo4j 配置参考
- 🗄️ [数据库迁移说明](MIGRATIONS.md) — Flask-Migrate 版本管理指引
- 🔐 [用户认证系统说明](LOGIN_SYSTEM_README.md) — 账号体系与权限设计文档

---

<div align="center">

<sub>Built with Flask · SQLAlchemy · Scikit-learn · ECharts · Multi-Provider LLMs</sub>

</div>
