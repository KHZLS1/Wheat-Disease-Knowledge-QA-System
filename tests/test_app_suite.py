import atexit
import io
import os
import re
import shutil
import tempfile
from datetime import datetime
from unittest.mock import MagicMock, patch

import pytest

# 在导入 app 前配置完全隔离的临时测试数据库与开关，绝不触碰正式库
_TEST_TMP_DIR = tempfile.mkdtemp(prefix='wheat_disease_qa_test_')
_TEST_DB_PATH = os.path.join(_TEST_TMP_DIR, 'test_wheat.db')
os.environ['DATABASE_URL'] = f'sqlite:///{_TEST_DB_PATH}'
os.environ['ENABLE_NEO4J'] = 'false'
os.environ['SKIP_BG_INIT'] = '1'
os.environ['SECRET_KEY'] = 'pytest-secret-key-for-testing-only'


def _cleanup_tmp():
    shutil.rmtree(_TEST_TMP_DIR, ignore_errors=True)


atexit.register(_cleanup_tmp)

from app import app as flask_app, db  # noqa: E402
from app.models import Disease, Evaluation, SystemStats, Triple, User  # noqa: E402
from app.utils import llm_config  # noqa: E402
from app.utils.ahp_calculator import create_default_sflt_ahp, create_paper_exact_ahp  # noqa: E402
from app.utils.crawler import WheatDiseaseCrawler  # noqa: E402
from app.utils.dimension_evaluator import dimension_evaluator  # noqa: E402
from app.utils.llm_evaluator import LLMEvaluator  # noqa: E402
from app.utils.smart_cache import llm_cache  # noqa: E402


@pytest.fixture(autouse=True)
def isolated_llm_config(tmp_path, monkeypatch):
    """隔离前端 AI 配置文件路径，避免污染正式 instance/llm_config.json。"""
    cfg_file = tmp_path / 'llm_config.json'
    monkeypatch.setattr(llm_config, '_CONFIG_PATH', str(cfg_file))
    monkeypatch.delenv('DEEPSEEK_API_KEY', raising=False)
    llm_cache.clear()
    yield cfg_file


@pytest.fixture
def client():
    """提供每个用例独立的全新数据库和 Flask 测试客户端。"""
    flask_app.config['TESTING'] = True
    with flask_app.app_context():
        db.drop_all()
        db.create_all()

        admin_user = User(username='admin', role='admin')
        admin_user.set_password('admin123')
        normal_user = User(username='tester', role='user')
        normal_user.set_password('test123456')
        db.session.add_all([admin_user, normal_user])

        d1 = Disease(name='小麦条锈病', description='常见小麦真菌病害')
        d2 = Disease(name='小麦赤霉病', description='穗期常见病害')
        db.session.add_all([d1, d2])
        db.session.flush()

        t1 = Triple(
            disease_id=d1.id,
            head_entity='小麦条锈病',
            relation='防治药剂',
            tail_entity='发病初期喷施20%三唑酮乳油15g/亩',
            source='manual',
            confidence=0.92,
            created_at=datetime(2026, 4, 20, 10, 0, 0),
        )
        t2 = Triple(
            disease_id=d2.id,
            head_entity='小麦赤霉病',
            relation='俗称',
            tail_entity='烂麦头',
            source='manual',
            confidence=0.80,
            created_at=datetime(2026, 4, 21, 10, 0, 0),
        )
        db.session.add_all([t1, t2])
        db.session.flush()

        e1 = Evaluation(
            triple_id=t1.id,
            sp_score=0.92,
            fa_score=0.95,
            lc_score=0.85,
            t_score=0.88,
            total_score=0.908,
            confidence=0.91,
            rationality=0.92,
            completeness=0.95,
            logical_consistency=0.85,
            overall_quality=0.908,
            explanation='高质量定量防治知识',
            created_at=datetime(2026, 4, 20, 10, 5, 0),
        )
        e2 = Evaluation(
            triple_id=t2.id,
            sp_score=0.68,
            fa_score=0.72,
            lc_score=0.60,
            t_score=0.75,
            total_score=0.688,
            confidence=0.84,
            rationality=0.68,
            completeness=0.72,
            logical_consistency=0.60,
            overall_quality=0.688,
            explanation='简略俗称知识',
            created_at=datetime(2026, 4, 21, 10, 5, 0),
        )
        stats = SystemStats(total_triples=2, audit_count=5)
        db.session.add_all([e1, e2, stats])
        db.session.commit()

    with flask_app.test_client() as c:
        yield c


def _extract_csrf(html: str) -> str:
    m = re.search(r'name="csrf_token"\s+value="([^"]+)"', html)
    assert m, '页面表单缺少 csrf_token 隐藏字段'
    return m.group(1)


def _login(client, username: str, password: str):
    resp = client.get('/login')
    token = _extract_csrf(resp.get_data(as_text=True))
    return client.post(
        '/login',
        data={'username': username, 'password': password, 'csrf_token': token},
        follow_redirects=False,
    ), token


# ---------------------------------------------------------------------------
# 1. 认证、权限、CSRF 与在线改密
# ---------------------------------------------------------------------------
def test_anonymous_access_protection(client):
    assert client.get('/').status_code == 302
    assert client.get('/admin').status_code == 302
    assert client.get('/history').status_code == 302
    assert client.get('/enhanced').status_code == 302
    assert client.get('/api/llm-config').status_code == 401
    assert client.get('/api/dashboard-analytics').status_code == 401
    assert client.post('/api/evaluate', json={}).status_code == 401
    assert client.get('/api/health').status_code == 200


def test_login_csrf_and_role_isolation(client):
    # 缺少 CSRF 被拦截
    bad = client.post('/login', data={'username': 'admin', 'password': 'admin123'})
    assert bad.status_code == 400

    # 普通用户登录成功，但不能修改 AI 配置或访问后台
    resp, token = _login(client, 'tester', 'test123456')
    assert resp.status_code == 302
    assert client.get('/admin').status_code == 302
    r_cfg = client.post('/api/llm-config', json={'provider': 'deepseek', 'enabled': False}, headers={'X-CSRF-Token': token})
    assert r_cfg.status_code == 403


def test_register_validation_and_change_password(client):
    r_get = client.get('/register')
    token = _extract_csrf(r_get.get_data(as_text=True))

    # 无 CSRF 拦截
    assert client.post('/register', data={'username': 'newuser', 'password': 'password123', 'password_confirm': 'password123'}).status_code == 400

    # 用户名过短 / 密码过短
    r_short_u = client.post('/register', data={'username': 'ab', 'password': 'password123', 'password_confirm': 'password123', 'csrf_token': token})
    assert '3 ~ 50' in r_short_u.get_data(as_text=True)

    r_short_p = client.post('/register', data={'username': 'validuser', 'password': '123', 'password_confirm': '123', 'csrf_token': token})
    assert '不能少于 6 位' in r_short_p.get_data(as_text=True)

    # 正常注册
    r_ok = client.post('/register', data={'username': 'validuser', 'password': 'password123', 'password_confirm': 'password123', 'csrf_token': token})
    assert r_ok.status_code == 302

    # 登录并测试在线改密
    resp, login_token = _login(client, 'validuser', 'password123')
    assert resp.status_code == 302

    # 缺 CSRF 拒绝
    assert client.post('/api/change-password', json={'old_password': 'password123', 'new_password': 'newpass123', 'confirm_password': 'newpass123'}).status_code == 403

    # 原密码错误拒绝
    r_wrong = client.post(
        '/api/change-password',
        json={'old_password': 'wrong', 'new_password': 'newpass123', 'confirm_password': 'newpass123'},
        headers={'X-CSRF-Token': login_token},
    )
    assert r_wrong.status_code == 400

    # 正确改密成功，且新密码生效
    r_chg = client.post(
        '/api/change-password',
        json={'old_password': 'password123', 'new_password': 'newpass123', 'confirm_password': 'newpass123'},
        headers={'X-CSRF-Token': login_token},
    )
    assert r_chg.status_code == 200
    assert r_chg.get_json()['success'] is True

    client.get('/logout')
    r_relogin, _ = _login(client, 'validuser', 'newpass123')
    assert r_relogin.status_code == 302


# ---------------------------------------------------------------------------
# 2. 上传安全、CSRF 与爬虫 SSRF 防护
# ---------------------------------------------------------------------------
def test_upload_csrf_and_extension_filter(client):
    _, token = _login(client, 'admin', 'admin123')

    # 无 CSRF 提交手动评估不会写入数据库
    client.post('/upload', data={'head_entity': '小麦锈病', 'relation': '症状', 'tail_entity': '叶片出现黄色粉疱'})
    with flask_app.app_context():
        assert Triple.query.count() == 2

    # 非法后缀 .exe 被拒绝
    resp = client.post(
        '/upload',
        data={
            'csrf_token': token,
            'file_type': 'auto',
            'file': (io.BytesIO(b'MZfake'), 'payload.exe'),
        },
        content_type='multipart/form-data',
        follow_redirects=True,
    )
    assert '不支持的文件格式' in resp.get_data(as_text=True)


@pytest.mark.parametrize(
    'bad_url',
    [
        'http://127.0.0.1:5002/admin',
        'http://localhost:5002/',
        'http://169.254.169.254/latest/meta-data/',
        'http://10.0.0.1/secret',
        'http://192.168.1.1/',
        'file:///etc/passwd',
        'ftp://example.com/a.txt',
    ],
)
def test_crawler_ssrf_blocking(bad_url):
    ok, err = WheatDiseaseCrawler.validate_public_url(bad_url)
    assert ok is False
    assert err


def test_upload_crawl_ssrf_blocked_without_db_pollution(client):
    _, token = _login(client, 'admin', 'admin123')
    resp = client.post(
        '/upload',
        data={'csrf_token': token, 'crawl': '1', 'crawl_url': 'http://127.0.0.1:5002/admin'},
        follow_redirects=True,
    )
    assert '链接校验未通过' in resp.get_data(as_text=True)
    with flask_app.app_context():
        assert Triple.query.count() == 2


# ---------------------------------------------------------------------------
# 3. 前端 AI 模型配置中心与动态模型调用
# ---------------------------------------------------------------------------
def test_ai_config_crud_masking_and_validation(client):
    _, token = _login(client, 'admin', 'admin123')

    # 初始获取配置：包含 10 家主流厂商/自定义预设
    r_get = client.get('/api/llm-config')
    assert r_get.status_code == 200
    cfg = r_get.get_json()['config']
    provider_ids = {p['id'] for p in cfg['providers']}
    for expected in ('deepseek', 'qwen', 'zhipu', 'moonshot', 'doubao', 'siliconflow', 'openai', 'gemini', 'ollama', 'custom'):
        assert expected in provider_ids
    assert cfg['ready'] is False

    # 保存通义千问配置，自动规范化 /v1 路径并对 Key 脱敏
    r_save = client.post(
        '/api/llm-config',
        json={
            'provider': 'qwen',
            'enabled': True,
            'base_url': 'https://dashscope.aliyuncs.com/compatible-mode/v1',
            'model': 'qwen-plus',
            'api_key': 'sk-test-qwen-secret-9876',
            'temperature': 0.2,
            'max_tokens': 1200,
            'timeout': 25,
        },
        headers={'X-CSRF-Token': token},
    )
    assert r_save.status_code == 200
    saved = r_save.get_json()['config']
    assert saved['ready'] is True
    assert saved['base_url'].endswith('/v1/chat/completions')
    assert saved['masked_api_key'] == 'sk-t****9876'
    assert 'sk-test-qwen-secret-9876' not in r_save.get_data(as_text=True)

    # 切换到 DeepSeek 但不填新 Key：不能复用千问 Key，应拦截提示
    r_switch = client.post(
        '/api/llm-config',
        json={'provider': 'deepseek', 'enabled': True, 'model': 'deepseek-chat', 'api_key': ''},
        headers={'X-CSRF-Token': token},
    )
    assert r_switch.status_code == 400

    # 保存本地 Ollama 免 Key 配置应成功
    r_ollama = client.post(
        '/api/llm-config',
        json={'provider': 'ollama', 'enabled': True, 'base_url': 'http://127.0.0.1:11434/v1', 'model': 'qwen2.5:7b', 'api_key': ''},
        headers={'X-CSRF-Token': token},
    )
    assert r_ollama.status_code == 200
    assert r_ollama.get_json()['config']['ready'] is True

    # 云元数据地址必须被拦截
    r_meta = client.post(
        '/api/llm-config',
        json={'provider': 'custom', 'enabled': True, 'base_url': 'http://169.254.169.254/v1', 'model': 'x'},
        headers={'X-CSRF-Token': token},
    )
    assert r_meta.status_code == 400


def test_ai_config_test_endpoint_and_llm_evaluator_runtime(client):
    _, token = _login(client, 'admin', 'admin123')

    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {
        'model': 'qwen-plus',
        'choices': [{'message': {'content': '连接正常'}}],
    }

    with patch('app.utils.llm_config.requests.post', return_value=mock_resp) as m_post:
        r_test = client.post(
            '/api/llm-config/test',
            json={
                'provider': 'qwen',
                'base_url': 'https://dashscope.aliyuncs.com/compatible-mode/v1',
                'model': 'qwen-plus',
                'api_key': 'sk-valid-key-1234',
            },
            headers={'X-CSRF-Token': token},
        )
        assert r_test.status_code == 200
        body = r_test.get_json()
        assert body['success'] is True
        assert body['reply'] == '连接正常'
        assert m_post.called

    # 保存配置后，LLMEvaluator.evaluate_triple 使用前端配置的接口；异常时自动回退本地 SFLT
    client.post(
        '/api/llm-config',
        json={
            'provider': 'custom',
            'enabled': True,
            'base_url': 'https://llm.example.com/v1',
            'model': 'custom-agri-model',
            'api_key': 'sk-custom-key-9999',
        },
        headers={'X-CSRF-Token': token},
    )

    llm_mock = MagicMock()
    llm_mock.raise_for_status.return_value = None
    llm_mock.json.return_value = {
        'choices': [
            {
                'message': {
                    'content': '{"语义合理性":0.91,"事实准确性":0.94,"逻辑一致性":0.90,"时效性":0.88,"综合评分":0.91,"置信区间":[0.87,0.95],"解释":"符合植保规范"}'
                }
            }
        ]
    }
    evaluator = LLMEvaluator()
    with patch('app.utils.llm_evaluator.requests.post', return_value=llm_mock) as m_eval_post:
        res = evaluator.evaluate_triple('小麦白粉病', '症状', '叶片出现白色粉状霉层')
        assert m_eval_post.called
        called_url = m_eval_post.call_args[0][0]
        called_json = m_eval_post.call_args[1]['json']
        assert called_url == 'https://llm.example.com/v1/chat/completions'
        assert called_json['model'] == 'custom-agri-model'
        assert isinstance(res['总体质量'], float)
        assert res['语义合理性'] == pytest.approx(0.91, abs=0.01)

    # 模拟接口超时 -> 应优雅回退本地 SFLT 而不是抛异常
    llm_cache.clear()
    with patch('app.utils.llm_evaluator.requests.post', side_effect=RuntimeError('network down')):
        fallback_res = evaluator.evaluate_triple('小麦赤霉病', '症状', '穗部出现粉红色霉层')
        assert 0.0 <= fallback_res['总体质量'] <= 1.0
        assert '自动回退本地评估' in fallback_res['解释']


# ---------------------------------------------------------------------------
# 4. 核心评估 API、SFLT 引擎、AHP 自洽性与真实工作台统计
# ---------------------------------------------------------------------------
def test_api_evaluate_and_dashboard_analytics(client):
    _, _ = _login(client, 'admin', 'admin123')

    # 缺参数返回 400
    assert client.post('/api/evaluate', json={'head_entity': '小麦白粉病'}).status_code == 400

    # 真实评估返回完整 JSON 字段（验证无 numpy.float64 序列化异常）
    r_eval = client.post(
        '/api/evaluate',
        json={
            'head_entity': '小麦条锈病',
            'relation': '防治药剂',
            'tail_entity': '发病初期喷施20%三唑酮乳油15g/亩',
        },
    )
    assert r_eval.status_code == 200
    ev = r_eval.get_json()['evaluation']
    assert 0.0 <= ev['语义合理性'] <= 1.0
    assert 0.0 <= ev['事实准确性'] <= 1.0
    assert 0.0 <= ev['综合评分'] <= 1.0

    # 真实工作台统计分析：活跃期与近 7 日
    r_active = client.get('/api/dashboard-analytics?mode=recent_active')
    assert r_active.status_code == 200
    data = r_active.get_json()
    assert data['success'] is True
    assert data['total_evaluations'] == 2
    assert data['dates'] == ['4/20', '4/21']
    assert data['triple_counts'] == [1, 1]
    assert data['evaluation_counts'] == [1, 1]
    assert data['radar']['sp'] == pytest.approx(0.8, abs=0.01)
    dist_map = {item['name']: item['value'] for item in data['distribution']}
    assert dist_map == {'优秀': 1, '良好': 1, '一般': 0, '较差': 0}

    r_7d = client.get('/api/dashboard-analytics?mode=last_7_days')
    assert r_7d.status_code == 200
    assert len(r_7d.get_json()['dates']) == 7


def test_sflt_dimension_upgrades():
    # 1. 禁用农药（甲胺磷）在 SP-3 与 T-3 均触发降分
    sp_ban, sp_reason = dimension_evaluator.evaluate_sp('小麦条锈病建议使用甲胺磷防治')
    t_ban, t_reason = dimension_evaluator.evaluate_t({'text': '使用甲胺磷喷雾', 'publish_date': '2026-04-20'})
    assert '禁用农药' in sp_reason
    assert '甲胺磷' in t_reason
    assert t_ban < 0.75

    # 2. 权威药剂用量在容差内得分高于超标用量
    fa_ok, _ = dimension_evaluator.evaluate_fa([{'head_entity': '小麦条锈病', 'relation': '防治药剂', 'tail_entity': '喷施20%三唑酮乳油15g/亩'}])
    fa_bad, _ = dimension_evaluator.evaluate_fa([{'head_entity': '小麦条锈病', 'relation': '防治药剂', 'tail_entity': '喷施20%三唑酮乳油300g/亩'}])
    assert fa_ok > fa_bad


def test_ahp_mathematical_consistency():
    calc, ref = create_paper_exact_ahp()
    actual = calc.get_results()
    assert actual['is_consistent'] is True
    assert actual['CR'] < 0.1
    assert ref['weights'] == {'SP': 0.20, 'FA': 0.35, 'LC': 0.25, 'T': 0.20}
    assert ref['CR'] == pytest.approx(actual['CR'], abs=1e-4)
    assert ref['CI'] == pytest.approx(actual['CI'], abs=1e-4)

    exact_calc = create_default_sflt_ahp(use_paper_values=False)
    exact_res = exact_calc.get_results()
    assert exact_res['CR'] == pytest.approx(0.0, abs=1e-6)
    assert exact_res['weights'] == pytest.approx([0.20, 0.35, 0.25, 0.20], abs=1e-4)


def test_frontend_templates_contain_ai_config_and_security_hooks(client):
    _login(client, 'admin', 'admin123')
    html = client.get('/').get_data(as_text=True)
    assert 'id="navAiBtn"' in html
    assert 'id="aiConfigModal"' in html
    assert 'id="changePwdModal"' in html
    assert 'function escapeHtml' in html
    assert '/api/dashboard-analytics' in html
    assert 'getMockData' not in html
