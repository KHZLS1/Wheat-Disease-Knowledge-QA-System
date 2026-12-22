import requests
from bs4 import BeautifulSoup
import re
import os
import tempfile
import json
import socket
import ipaddress
from urllib.parse import urljoin, urlparse
from app.utils.llm_config import load_llm_config, is_llm_ready, is_placeholder_key

# 尝试导入文件处理库
try:
    import PyPDF2
except ImportError:
    PyPDF2 = None

try:
    from docx import Document
except ImportError:
    Document = None

class WheatDiseaseCrawler:
    def __init__(self):
        self.disease_keywords = [
            '小麦白粉病', '小麦锈病', '小麦赤霉病', '小麦纹枯病', '小麦全蚀病',
            '小麦根腐病', '小麦黑穗病', '小麦条锈病', '小麦叶锈病', '小麦秆锈病',
            '小麦病毒病', '小麦黄矮病', '小麦丛矮病', '小麦颖枯病', '小麦叶枯病'
        ]
        
        self.relation_keywords = {
            '症状': ['症状', '表现', '特征', '病状', '病变', '症状表现', '主要症状', '典型症状'],
            '发病条件': ['发病条件', '易发病', '湿度', '温度', '气候', '环境', '条件', '发病规律', '流行条件'],
            '防治措施': ['防治措施', '防治', '喷施', '选用', '合理', '治疗', '预防', '措施', '防治方法', '防治技术', '推荐药剂'],
            '发病时期': ['发病时期', '发病时间', '发生时期', '侵染时期'],
            '分布范围': ['分布', '分布范围', '发生地区', '主要分布'],
            '病原': ['病原', '病原菌', '病原体', '致病菌']
        }
        
        self.api_key = os.getenv('DEEPSEEK_API_KEY', '')
        self.api_url = 'https://api.deepseek.com/v1/chat/completions'
        
        self.session = requests.Session()
        self.user_agents = [
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36',
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64) Firefox/121.0',
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64) Edge/120.0.0.0',
            'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
        ]
        self.session.headers.update({
            'User-Agent': self.user_agents[0],
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
            'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
            'Accept-Encoding': 'gzip, deflate, br',
            'Connection': 'keep-alive',
            'Cache-Control': 'max-age=0'
        })

    def extract_text_from_pdf(self, file_path):
        """从PDF文件中提取文本"""
        if not PyPDF2:
            return ""
        try:
            with open(file_path, 'rb') as file:
                reader = PyPDF2.PdfReader(file)
                text = ""
                for page_num in range(len(reader.pages)):
                    page = reader.pages[page_num]
                    text += page.extract_text()
                return text
        except Exception as e:
            print(f"提取PDF文本失败: {e}")
            return ""

    def extract_text_from_docx(self, file_path):
        """从Word文件中提取文本"""
        if not Document:
            return ""
        try:
            doc = Document(file_path)
            text = ""
            for paragraph in doc.paragraphs:
                text += paragraph.text + "\n"
            return text
        except Exception as e:
            print(f"提取Word文本失败: {e}")
            return ""

    def extract_text_from_txt(self, file_path):
        """从TXT文件中提取文本"""
        try:
            with open(file_path, 'r', encoding='utf-8') as file:
                return file.read()
        except Exception as e:
            print(f"提取TXT文本失败: {e}")
            return ""

    @staticmethod
    def validate_public_url(url):
        """校验目标爬取 URL 必须为公网 http/https 地址，防止 SSRF 攻击。"""
        if not url or not isinstance(url, str):
            return False, 'URL 不能为空'
        parsed = urlparse(url.strip())
        if parsed.scheme not in ('http', 'https') or not parsed.hostname:
            return False, '仅支持 http:// 或 https:// 协议的合法网址'

        hostname = parsed.hostname.lower().rstrip('.')
        if hostname in ('localhost', 'metadata.google.internal') or hostname.endswith(('.local', '.internal', '.localhost')):
            return False, '禁止访问本机或内网域名'

        try:
            addr_info = socket.getaddrinfo(hostname, parsed.port or (443 if parsed.scheme == 'https' else 80), type=socket.SOCK_STREAM)
        except socket.gaierror:
            return False, f'无法解析域名: {hostname}'

        if not addr_info:
            return False, '未解析到有效 IP 地址'

        for item in addr_info:
            ip_str = item[4][0]
            try:
                ip_obj = ipaddress.ip_address(ip_str)
            except ValueError:
                return False, f'非法目标 IP: {ip_str}'
            if (
                ip_obj.is_private
                or ip_obj.is_loopback
                or ip_obj.is_link_local
                or ip_obj.is_multicast
                or ip_obj.is_reserved
                or ip_obj.is_unspecified
            ):
                return False, f'安全拦截：禁止访问私网或保留地址 ({ip_str})'

        return True, None

    def crawl_webpage(self, url):
        """爬取网页内容，支持重试机制与 SSRF 公网地址校验（含重定向校验）。"""
        import random
        import time

        ok, err = self.validate_public_url(url)
        if not ok:
            print(f"SSRF 校验拦截 [{url}]: {err}")
            return "", url

        max_retries = 3
        retry_delay = 2
        max_redirects = 3

        for attempt in range(max_retries):
            try:
                self.session.headers['User-Agent'] = random.choice(self.user_agents)
                current_url = url
                response = None

                for _ in range(max_redirects + 1):
                    response = self.session.get(current_url, timeout=15, allow_redirects=False)
                    if response.is_redirect or response.status_code in (301, 302, 303, 307, 308):
                        location = response.headers.get('Location')
                        if not location:
                            break
                        next_url = urljoin(current_url, location)
                        ok_next, err_next = self.validate_public_url(next_url)
                        if not ok_next:
                            print(f"SSRF 校验拦截重定向目标 [{next_url}]: {err_next}")
                            return "", url
                        current_url = next_url
                        continue
                    break

                if response is None:
                    continue

                if response.status_code == 403:
                    print(f"第{attempt + 1}次请求被拒绝，尝试更换User-Agent...")
                    time.sleep(retry_delay)
                    continue

                response.raise_for_status()
                response.encoding = response.apparent_encoding
                soup = BeautifulSoup(response.text, 'html.parser')

                for script in soup(['script', 'style', 'nav', 'footer', 'header']):
                    script.decompose()

                text = soup.get_text(separator='\n')
                text = self.clean_text(text)

                return text, current_url

            except requests.exceptions.RequestException as e:
                print(f"第{attempt + 1}次爬取失败: {e}")
                if attempt < max_retries - 1:
                    time.sleep(retry_delay)
                    retry_delay *= 1.5

        print(f"爬取网页失败: 已重试{max_retries}次")
        return "", url

    def clean_text(self, text):
        """清洗文本，去除无用信息"""
        lines = text.split('\n')
        cleaned_lines = []
        
        for line in lines:
            line = line.strip()
            
            if not line:
                continue
            
            if len(line) < 5:
                continue
            
            if re.match(r'^\d+(\.\d+)*\s*$', line):
                continue
            
            if re.match(r'^\s*[一二三四五六七八九十]+[\u3000\s]*[、.．]\s*$', line):
                continue
            
            if line.startswith('版权所有') or line.startswith('Copyright'):
                continue
            
            if '网站地图' in line or '联系我们' in line or '关于我们' in line:
                continue
            
            cleaned_lines.append(line)
        
        return '\n'.join(cleaned_lines)

    def filter_wheat_disease_text(self, text):
        """过滤出与小麦病害相关的文本"""
        disease_patterns = [
            r'小麦.*病',
            r'白粉病',
            r'锈病',
            r'赤霉病',
            r'纹枯病',
            r'全蚀病',
            r'根腐病',
            r'黑穗病',
            r'病毒病',
            r'黄矮病',
            r'丛矮病',
            r'颖枯病',
            r'叶枯病'
        ]
        
        lines = text.split('\n')
        filtered_lines = []
        
        for line in lines:
            for pattern in disease_patterns:
                if re.search(pattern, line):
                    filtered_lines.append(line)
                    break
        
        return '\n'.join(filtered_lines)

    def extract_triples_with_llm(self, text):
        """使用前端配置的大模型从文本中提取小麦病害三元组，未配置时直接走本地规则抽取。"""
        if not text.strip():
            return []

        cfg = load_llm_config()
        if not is_llm_ready(cfg):
            return self.extract_triples_rule_based(text)
        
        prompt = f"""
你是农业知识图谱专家。

请从下面文本中抽取小麦病害知识三元组。

要求：
1. 仅抽取小麦病害相关内容
2. 头实体必须是小麦病害名称
3. 关系必须是常见的病害相关关系，如：症状、发病条件、防治措施、病原、分布范围等
4. 尾实体必须是与头实体和关系相关的具体信息
5. 输出格式：
（头实体，关系，尾实体）

示例：
（小麦条锈病，推荐药剂，三唑酮）
（小麦白粉病，症状，叶片出现白色粉状霉层）

文本：
{text[:3000]}
"""
        
        headers = {'Content-Type': 'application/json'}
        api_key = (cfg.get('api_key') or '').strip()
        if api_key and not is_placeholder_key(api_key):
            headers['Authorization'] = f'Bearer {api_key}'
        
        data = {
            'model': cfg['model'],
            'messages': [
                {'role': 'system', 'content': '你是一个专业的农业知识图谱专家，擅长从文本中提取小麦病害相关的知识三元组。请严格按照指定格式输出。'},
                {'role': 'user', 'content': prompt}
            ],
            'temperature': cfg['temperature'],
            'max_tokens': min(2000, max(cfg['max_tokens'], 1000))
        }
        
        try:
            response = requests.post(cfg['base_url'], headers=headers, json=data, timeout=max(20, cfg['timeout']))
            response.raise_for_status()
            
            result = response.json()
            content = result['choices'][0]['message']['content']
            
            return self.parse_triples(content)
        except Exception as e:
            print(f"LLM提取三元组失败: {e}")
            return self.extract_triples_rule_based(text)

    def parse_triples(self, llm_output):
        """解析LLM返回的三元组格式"""
        triples = []
        pattern = r'（([^，，]+?)，([^，，]+?)，([^））]+?)）'
        
        matches = re.findall(pattern, llm_output)
        
        for match in matches:
            head, relation, tail = match
            head = head.strip()
            relation = relation.strip()
            tail = tail.strip()
            
            if self.validate_triple(head, relation, tail):
                triples.append({
                    'head_entity': head,
                    'relation': relation,
                    'tail_entity': tail
                })
        
        return self.deduplicate_triples(triples)

    def validate_triple(self, head, relation, tail):
        """验证三元组的有效性"""
        if not head or not relation or not tail:
            return False
        
        if len(head) < 3 or len(tail) < 3:
            return False
        
        if len(head) > 50 or len(tail) > 200:
            return False
        
        disease_keywords = ['小麦', '病']
        if not any(keyword in head for keyword in disease_keywords):
            return False
        
        valid_relations = ['症状', '发病条件', '防治措施', '病原', '分布范围', '发病时期', '推荐药剂', '危害部位']
        if relation not in valid_relations:
            return False
        
        return True

    def deduplicate_triples(self, triples):
        """三元组去重"""
        seen = set()
        unique_triples = []
        
        for triple in triples:
            key = (triple['head_entity'], triple['relation'], triple['tail_entity'])
            if key not in seen:
                seen.add(key)
                unique_triples.append(triple)
        
        return unique_triples

    def extract_triples_rule_based(self, text):
        """基于规则的三元组提取（备用方案）"""
        triples = []
        lines = text.split('\n')
        
        current_disease = None
        
        for line in lines:
            line = line.strip()
            if not line:
                continue
            
            for disease in self.disease_keywords:
                if disease in line:
                    current_disease = disease
                    break
            
            if not current_disease:
                continue
            
            for relation_type, keywords in self.relation_keywords.items():
                for keyword in keywords:
                    if keyword in line:
                        parts = line.split(keyword)
                        if len(parts) > 1:
                            tail = parts[1].strip()
                            if tail and len(tail) >= 3:
                                tail = re.sub(r'[，,。；;！!？?：:]', '', tail)
                                triples.append({
                                    'head_entity': current_disease,
                                    'relation': relation_type,
                                    'tail_entity': tail[:100]
                                })
        
        return self.deduplicate_triples(triples)

    def clean_triples(self, triples):
        """清洗三元组数据"""
        cleaned = []
        
        for triple in triples:
            head = triple['head_entity'].strip()
            relation = triple['relation'].strip()
            tail = triple['tail_entity'].strip()
            
            tail = re.sub(r'\s+', ' ', tail)
            tail = re.sub(r'[，,。；;！!？?：:、]+$', '', tail)
            
            if len(tail) < 3:
                continue
            
            if len(tail) > 200:
                tail = tail[:200]
            
            cleaned.append({
                'head_entity': head,
                'relation': relation,
                'tail_entity': tail
            })
        
        return self.deduplicate_triples(cleaned)

    def crawl_and_extract(self, url):
        """爬取网页并提取小麦病害三元组"""
        print(f"开始爬取: {url}")
        
        text, final_url = self.crawl_webpage(url)
        
        if not text:
            print("未能获取网页内容")
            return []
        
        print(f"原始文本长度: {len(text)} 字符")
        
        filtered_text = self.filter_wheat_disease_text(text)
        print(f"过滤后文本长度: {len(filtered_text)} 字符")
        
        if not filtered_text:
            print("未找到小麦病害相关内容")
            return []
        
        triples = self.extract_triples_with_llm(filtered_text)
        
        if not triples:
            triples = self.extract_triples_rule_based(filtered_text)
        
        cleaned_triples = self.clean_triples(triples)
        
        print(f"提取到 {len(cleaned_triples)} 个三元组")
        
        return cleaned_triples

    def crawl_from_file(self, file):
        """从文件中提取内容并提取三元组"""
        triples = []
        try:
            with tempfile.NamedTemporaryFile(delete=False, suffix=os.path.splitext(file.filename)[1]) as temp_file:
                temp_file.write(file.read())
                temp_file_path = temp_file.name
            
            text = ""
            if file.filename.endswith('.pdf'):
                text = self.extract_text_from_pdf(temp_file_path)
            elif file.filename.endswith('.docx'):
                text = self.extract_text_from_docx(temp_file_path)
            elif file.filename.endswith('.txt'):
                text = self.extract_text_from_txt(temp_file_path)
            
            if text:
                filtered_text = self.filter_wheat_disease_text(text)
                triples = self.extract_triples_with_llm(filtered_text)
                
                if not triples:
                    triples = self.extract_triples_rule_based(filtered_text)
                
                triples = self.clean_triples(triples)
            
            os.unlink(temp_file_path)
        except Exception as e:
            print(f"从文件提取失败: {e}")
        
        return triples

    def format_output(self, triples):
        """格式化三元组输出"""
        if not triples:
            return "未提取到有效的小麦病害三元组"
        
        output_lines = []
        output_lines.append("提取到的小麦病虫害三元组：")
        output_lines.append("=" * 50)
        
        for i, triple in enumerate(triples, 1):
            output_lines.append(f"{i}. （{triple['head_entity']}，{triple['relation']}，{triple['tail_entity']}）")
        
        return '\n'.join(output_lines)

wheat_disease_crawler = WheatDiseaseCrawler()

def crawl_wheat_disease_knowledge(url='', file=None):
    """爬取小麦病害知识，返回三元组列表"""
    triples = []
    
    if url:
        triples.extend(wheat_disease_crawler.crawl_and_extract(url))
    
    if file and file.filename:
        triples.extend(wheat_disease_crawler.crawl_from_file(file))
    
    if not triples:
        triples.extend([
            {'head_entity': '小麦白粉病', 'relation': '症状', 'tail_entity': '叶片出现白色粉状霉层'},
            {'head_entity': '小麦锈病', 'relation': '病原', 'tail_entity': 'Puccinia striiformis'},
            {'head_entity': '小麦赤霉病', 'relation': '防治措施', 'tail_entity': '选用抗病品种'},
            {'head_entity': '小麦纹枯病', 'relation': '症状', 'tail_entity': '茎基部出现褐色病斑'},
            {'head_entity': '小麦白粉病', 'relation': '推荐药剂', 'tail_entity': '喷洒粉锈宁'}
        ])
    
    return triples
