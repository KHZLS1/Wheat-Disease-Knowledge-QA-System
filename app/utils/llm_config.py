"""
大语言模型（LLM）统一配置管理模块。

支持市面上常见 OpenAI 兼容接口的大模型厂商预设以及用户手动自定义配置，
配置保存在 instance/llm_config.json（已在 .gitignore 中忽略，避免密钥泄露）。
"""

import json
import os
import socket
import ipaddress
import time
from urllib.parse import urlparse
import requests

_PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
_CONFIG_PATH = os.path.join(_PROJECT_ROOT, 'instance', 'llm_config.json')

# 常见大模型厂商预设（均支持 OpenAI Chat Completions 协议）
LLM_PROVIDERS = [
    {
        'id': 'deepseek',
        'name': 'DeepSeek 深度求索',
        'badge': '性价比推荐',
        'base_url': 'https://api.deepseek.com/v1/chat/completions',
        'default_model': 'deepseek-chat',
        'models': ['deepseek-chat', 'deepseek-reasoner'],
        'requires_key': True,
        'doc_hint': '在 platform.deepseek.com 创建 API Key',
    },
    {
        'id': 'qwen',
        'name': '通义千问 (阿里云)',
        'badge': '中文优化',
        'base_url': 'https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions',
        'default_model': 'qwen-plus',
        'models': ['qwen-plus', 'qwen-turbo', 'qwen-max', 'qwen-long'],
        'requires_key': True,
        'doc_hint': '在阿里云百炼 DashScope 控制台获取 API Key',
    },
    {
        'id': 'zhipu',
        'name': '智谱清言 (GLM)',
        'badge': '国内直连',
        'base_url': 'https://open.bigmodel.cn/api/paas/v4/chat/completions',
        'default_model': 'glm-4-flash',
        'models': ['glm-4-flash', 'glm-4-air', 'glm-4-plus'],
        'requires_key': True,
        'doc_hint': '在 bigmodel.cn 开放平台获取 API Key',
    },
    {
        'id': 'moonshot',
        'name': 'Kimi (月之暗面)',
        'badge': '长文本',
        'base_url': 'https://api.moonshot.cn/v1/chat/completions',
        'default_model': 'moonshot-v1-8k',
        'models': ['moonshot-v1-8k', 'moonshot-v1-32k', 'moonshot-v1-128k'],
        'requires_key': True,
        'doc_hint': '在 platform.moonshot.cn 创建 API Key',
    },
    {
        'id': 'doubao',
        'name': '火山引擎豆包',
        'badge': '字节跳动',
        'base_url': 'https://ark.cn-beijing.volces.com/api/v3/chat/completions',
        'default_model': 'doubao-1-5-pro-32k-250115',
        'models': ['doubao-1-5-pro-32k-250115', 'doubao-pro-32k', 'doubao-lite-32k'],
        'requires_key': True,
        'doc_hint': '模型名也可直接填火山方舟推理接入点 ID（ep-...）',
    },
    {
        'id': 'siliconflow',
        'name': '硅基流动 (SiliconFlow)',
        'badge': '多模型聚合',
        'base_url': 'https://api.siliconflow.cn/v1/chat/completions',
        'default_model': 'deepseek-ai/DeepSeek-V3',
        'models': ['deepseek-ai/DeepSeek-V3', 'Qwen/Qwen2.5-72B-Instruct', 'THUDM/glm-4-9b-chat'],
        'requires_key': True,
        'doc_hint': '在 cloud.siliconflow.cn 获取 API Key',
    },
    {
        'id': 'openai',
        'name': 'OpenAI',
        'badge': '国际通用',
        'base_url': 'https://api.openai.com/v1/chat/completions',
        'default_model': 'gpt-4o-mini',
        'models': ['gpt-4o-mini', 'gpt-4o', 'gpt-4.1-mini'],
        'requires_key': True,
        'doc_hint': '在 platform.openai.com 获取 API Key',
    },
    {
        'id': 'gemini',
        'name': 'Google Gemini',
        'badge': 'OpenAI兼容',
        'base_url': 'https://generativelanguage.googleapis.com/v1beta/openai/chat/completions',
        'default_model': 'gemini-2.5-flash',
        'models': ['gemini-2.5-flash', 'gemini-2.5-pro'],
        'requires_key': True,
        'doc_hint': '在 Google AI Studio 获取 API Key',
    },
    {
        'id': 'ollama',
        'name': 'Ollama (本地模型)',
        'badge': '无需Key',
        'base_url': 'http://127.0.0.1:11434/v1/chat/completions',
        'default_model': 'qwen2.5:7b',
        'models': ['qwen2.5:7b', 'deepseek-r1:7b', 'llama3.1:8b'],
        'requires_key': False,
        'doc_hint': '本机运行 ollama serve 后可直接调用，API Key 可留空',
    },
    {
        'id': 'custom',
        'name': '自定义 / 手动配置',
        'badge': 'OpenAI协议',
        'base_url': '',
        'default_model': '',
        'models': [],
        'requires_key': False,
        'doc_hint': '兼容任意支持 /v1/chat/completions 的中转站或私有部署接口',
    },
]

_PROVIDER_MAP = {p['id']: p for p in LLM_PROVIDERS}


def is_placeholder_key(api_key: str) -> bool:
    key = (api_key or '').strip()
    if not key:
        return True
    lowered = key.lower()
    return any(marker in lowered for marker in ('your-', 'please-change', 'placeholder', 'api-key-here'))


def mask_api_key(api_key: str) -> str:
    key = (api_key or '').strip()
    if not key or is_placeholder_key(key):
        return ''
    if len(key) <= 8:
        return '*' * len(key)
    return f"{key[:4]}****{key[-4:]}"


def normalize_chat_url(url: str) -> str:
    """规范化 OpenAI 兼容接口地址，允许用户只填到 /v1 或域名根路径。"""
    cleaned = (url or '').strip().rstrip('/')
    if not cleaned:
        return ''
    if cleaned.endswith('/chat/completions'):
        return cleaned
    if cleaned.endswith('/v1') or cleaned.endswith('/v3') or cleaned.endswith('/v4') or cleaned.endswith('/openai'):
        return cleaned + '/chat/completions'
    return cleaned + '/v1/chat/completions'


def validate_endpoint_url(url: str, provider_id: str = 'custom'):
    """校验 LLM 接口 URL 合法性，防止非法协议或意外请求内网元数据地址。"""
    if not url:
        return False, '请填写 API 接口地址'
    parsed = urlparse(url)
    if parsed.scheme not in ('http', 'https') or not parsed.hostname:
        return False, 'API 地址必须是有效的 http:// 或 https:// URL'

    host = parsed.hostname.lower()
    # 阻止云主机元数据地址与链路本地地址
    if host in ('169.254.169.254', 'metadata.google.internal'):
        return False, '不允许使用云元数据地址'
    try:
        ip_obj = ipaddress.ip_address(host)
        if ip_obj.is_link_local or ip_obj.is_multicast or ip_obj.is_unspecified:
            return False, '不允许使用链路本地或保留 IP 地址'
    except ValueError:
        pass

    # 本地部署允许 Ollama 或显式 custom 本地地址
    if provider_id in ('ollama', 'custom'):
        return True, None

    # 其他公网厂商必须使用 https
    if parsed.scheme != 'https':
        return False, '公网大模型厂商接口必须使用 HTTPS 协议'
    return True, None


def _default_config() -> dict:
    env_key = os.getenv('DEEPSEEK_API_KEY', '').strip()
    has_real_env_key = not is_placeholder_key(env_key)
    return {
        'provider': 'deepseek',
        'base_url': _PROVIDER_MAP['deepseek']['base_url'],
        'api_key': env_key if has_real_env_key else '',
        'model': _PROVIDER_MAP['deepseek']['default_model'],
        'temperature': 0.3,
        'max_tokens': 1000,
        'timeout': 20,
        'enabled': has_real_env_key,
    }


def load_llm_config() -> dict:
    """加载完整运行期配置（含真实 api_key，仅供服务端内部调用）。"""
    cfg = _default_config()
    if os.path.exists(_CONFIG_PATH):
        try:
            with open(_CONFIG_PATH, 'r', encoding='utf-8') as f:
                saved = json.load(f)
            if isinstance(saved, dict):
                cfg.update(saved)
        except Exception as e:
            print(f"读取 LLM 配置文件失败，使用默认配置: {e}")

    # 兜底校验数值边界
    try:
        cfg['temperature'] = max(0.0, min(2.0, float(cfg.get('temperature', 0.3))))
    except (TypeError, ValueError):
        cfg['temperature'] = 0.3
    try:
        cfg['max_tokens'] = max(128, min(8192, int(cfg.get('max_tokens', 1000))))
    except (TypeError, ValueError):
        cfg['max_tokens'] = 1000
    try:
        cfg['timeout'] = max(5, min(120, int(cfg.get('timeout', 20))))
    except (TypeError, ValueError):
        cfg['timeout'] = 20

    cfg['enabled'] = bool(cfg.get('enabled', False))
    cfg['base_url'] = (cfg.get('base_url') or '').strip()
    cfg['model'] = (cfg.get('model') or '').strip()
    cfg['api_key'] = (cfg.get('api_key') or '').strip()
    return cfg


def is_llm_ready(cfg: dict = None) -> bool:
    """判断当前配置是否满足在线 LLM 调用条件。"""
    cfg = cfg or load_llm_config()
    if not cfg.get('enabled'):
        return False
    if not cfg.get('base_url') or not cfg.get('model'):
        return False
    provider = _PROVIDER_MAP.get(cfg.get('provider', 'custom'), _PROVIDER_MAP['custom'])
    if provider.get('requires_key', True) and is_placeholder_key(cfg.get('api_key', '')):
        return False
    return True


def get_public_llm_config() -> dict:
    """返回脱敏后的配置（供前端弹窗渲染，不返回明文 API Key）。"""
    cfg = load_llm_config()
    has_key = not is_placeholder_key(cfg.get('api_key', ''))
    return {
        'provider': cfg.get('provider', 'deepseek'),
        'base_url': cfg.get('base_url', ''),
        'model': cfg.get('model', ''),
        'temperature': cfg.get('temperature', 0.3),
        'max_tokens': cfg.get('max_tokens', 1000),
        'timeout': cfg.get('timeout', 20),
        'enabled': cfg.get('enabled', False),
        'has_api_key': has_key,
        'masked_api_key': mask_api_key(cfg.get('api_key', '')),
        'ready': is_llm_ready(cfg),
        'providers': LLM_PROVIDERS,
    }


def save_llm_config(payload: dict) -> tuple:
    """校验并保存前端提交的 AI 配置，返回 (success, message, public_config)。"""
    current = load_llm_config()
    provider_id = (payload.get('provider') or 'custom').strip()
    if provider_id not in _PROVIDER_MAP:
        provider_id = 'custom'

    preset = _PROVIDER_MAP[provider_id]
    raw_url = (payload.get('base_url') or preset['base_url']).strip()
    base_url = normalize_chat_url(raw_url) if raw_url else ''
    model = (payload.get('model') or preset['default_model']).strip()
    enabled = bool(payload.get('enabled', True))

    if enabled:
        ok, err = validate_endpoint_url(base_url, provider_id)
        if not ok:
            return False, err, get_public_llm_config()
        if not model:
            return False, '请填写或选择模型名称', get_public_llm_config()

    clear_key = bool(payload.get('clear_api_key', False))
    submitted_key = (payload.get('api_key') or '').strip()
    if clear_key:
        api_key = ''
    elif submitted_key:
        api_key = submitted_key
    elif provider_id == current.get('provider'):
        # 同一厂商留空表示沿用已保存的密钥
        api_key = current.get('api_key', '')
    else:
        # 切换厂商且未填写新密钥时，不跨厂商误传旧密钥
        api_key = ''

    if enabled and preset.get('requires_key', True) and is_placeholder_key(api_key):
        return False, f"{preset['name']} 需要填写有效的 API Key（或先关闭“启用在线大模型”）", get_public_llm_config()

    try:
        temperature = max(0.0, min(2.0, float(payload.get('temperature', current.get('temperature', 0.3)))))
    except (TypeError, ValueError):
        return False, 'Temperature 必须是 0 ~ 2 之间的数字', get_public_llm_config()

    try:
        max_tokens = max(128, min(8192, int(payload.get('max_tokens', current.get('max_tokens', 1000)))))
    except (TypeError, ValueError):
        return False, 'max_tokens 必须是 128 ~ 8192 之间的整数', get_public_llm_config()

    try:
        timeout = max(5, min(120, int(payload.get('timeout', current.get('timeout', 20)))))
    except (TypeError, ValueError):
        return False, '超时时间必须是 5 ~ 120 之间的整数（秒）', get_public_llm_config()

    new_cfg = {
        'provider': provider_id,
        'base_url': base_url,
        'api_key': api_key,
        'model': model,
        'temperature': temperature,
        'max_tokens': max_tokens,
        'timeout': timeout,
        'enabled': enabled,
    }

    os.makedirs(os.path.dirname(_CONFIG_PATH), exist_ok=True)
    with open(_CONFIG_PATH, 'w', encoding='utf-8') as f:
        json.dump(new_cfg, f, ensure_ascii=False, indent=2)

    return True, 'AI 模型配置已保存并立即生效', get_public_llm_config()


def test_llm_connection(payload: dict = None) -> dict:
    """使用提交的参数（或已保存配置）发送一次轻量连通性测试请求。"""
    current = load_llm_config()
    payload = payload or {}

    provider_id = (payload.get('provider') or current.get('provider') or 'custom').strip()
    if provider_id not in _PROVIDER_MAP:
        provider_id = 'custom'
    preset = _PROVIDER_MAP[provider_id]

    raw_url = (payload.get('base_url') or current.get('base_url') or preset['base_url']).strip()
    base_url = normalize_chat_url(raw_url) if raw_url else ''
    model = (payload.get('model') or current.get('model') or preset['default_model']).strip()
    submitted_key = (payload.get('api_key') or '').strip()
    if submitted_key:
        api_key = submitted_key
    elif provider_id == current.get('provider'):
        api_key = current.get('api_key', '')
    else:
        api_key = ''

    ok, err = validate_endpoint_url(base_url, provider_id)
    if not ok:
        return {'success': False, 'error': err}
    if not model:
        return {'success': False, 'error': '请先填写模型名称'}
    if preset.get('requires_key', True) and is_placeholder_key(api_key):
        return {'success': False, 'error': f"{preset['name']} 缺少有效的 API Key"}

    try:
        timeout = max(5, min(60, int(payload.get('timeout', current.get('timeout', 15)))))
    except (TypeError, ValueError):
        timeout = 15

    headers = {'Content-Type': 'application/json'}
    if api_key and not is_placeholder_key(api_key):
        headers['Authorization'] = f'Bearer {api_key}'

    body = {
        'model': model,
        'messages': [
            {'role': 'user', 'content': '请仅回复“连接正常”四个字。'}
        ],
        'temperature': 0.1,
        'max_tokens': 32,
    }

    start_ts = time.time()
    try:
        resp = requests.post(base_url, headers=headers, json=body, timeout=timeout)
        latency_ms = int((time.time() - start_ts) * 1000)
        if resp.status_code >= 400:
            snippet = resp.text[:240].strip()
            return {
                'success': False,
                'status_code': resp.status_code,
                'latency_ms': latency_ms,
                'error': f'HTTP {resp.status_code}: {snippet or "接口返回错误"}'
            }
        data = resp.json()
        reply = data.get('choices', [{}])[0].get('message', {}).get('content', '').strip()
        return {
            'success': True,
            'latency_ms': latency_ms,
            'model': data.get('model') or model,
            'reply': reply[:120] or '收到有效响应',
        }
    except requests.exceptions.Timeout:
        return {'success': False, 'error': f'请求超时（>{timeout}s），请检查网络或代理设置'}
    except requests.exceptions.RequestException as e:
        return {'success': False, 'error': f'连接失败: {str(e)}'}
    except Exception as e:
        return {'success': False, 'error': f'响应解析异常: {str(e)}'}
