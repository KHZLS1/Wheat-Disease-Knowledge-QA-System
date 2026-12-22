import json
import time
from collections import OrderedDict
import hashlib

class SmartCache:
    def __init__(self, max_size=1000, expiration_time=3600):
        """初始化智能缓存
        
        Args:
            max_size: 缓存最大容量
            expiration_time: 缓存过期时间（秒）
        """
        self.max_size = max_size
        self.expiration_time = expiration_time
        self.cache = OrderedDict()  # 使用OrderedDict实现LRU
        self.access_count = {}  # 记录访问次数
    
    def _generate_key(self, data):
        """生成缓存键"""
        if isinstance(data, dict):
            # 对字典进行排序，确保相同内容生成相同的键
            sorted_data = sorted(data.items())
            data_str = json.dumps(sorted_data, ensure_ascii=False)
        else:
            data_str = str(data)
        
        # 使用MD5生成哈希值作为键
        return hashlib.md5(data_str.encode('utf-8')).hexdigest()
    
    def get(self, key):
        """获取缓存"""
        cache_key = self._generate_key(key)
        
        if cache_key in self.cache:
            # 检查是否过期
            value, timestamp = self.cache[cache_key]
            if time.time() - timestamp < self.expiration_time:
                # 更新访问时间（移动到OrderedDict末尾）
                self.cache.move_to_end(cache_key)
                # 增加访问次数
                self.access_count[cache_key] = self.access_count.get(cache_key, 0) + 1
                return value
            else:
                # 过期，删除
                del self.cache[cache_key]
                if cache_key in self.access_count:
                    del self.access_count[cache_key]
        
        return None
    
    def set(self, key, value):
        """设置缓存"""
        cache_key = self._generate_key(key)
        
        # 检查缓存大小
        if len(self.cache) >= self.max_size:
            # 删除最不常用的项
            self._evict_items()
        
        # 设置缓存
        self.cache[cache_key] = (value, time.time())
        self.access_count[cache_key] = 1
    
    def _evict_items(self):
        """驱逐缓存项"""
        # 按访问次数和时间排序，删除最不常用的项
        items_to_evict = len(self.cache) - self.max_size + 1
        
        # 计算每个缓存项的优先级（访问次数和时间的加权）
        item_scores = []
        for key in self.cache:
            value, timestamp = self.cache[key]
            access_count = self.access_count.get(key, 0)
            # 计算分数：访问次数权重0.7，时间权重0.3
            score = 0.7 * access_count + 0.3 * (time.time() - timestamp)
            item_scores.append((score, key))
        
        # 按分数排序，删除分数低的项
        item_scores.sort(key=lambda x: x[0])
        for _, key in item_scores[:items_to_evict]:
            if key in self.cache:
                del self.cache[key]
            if key in self.access_count:
                del self.access_count[key]
    
    def clear(self):
        """清空缓存"""
        self.cache.clear()
        self.access_count.clear()
    
    def size(self):
        """获取缓存大小"""
        return len(self.cache)
    
    def get_stats(self):
        """获取缓存统计信息"""
        return {
            'size': len(self.cache),
            'max_size': self.max_size,
            'expiration_time': self.expiration_time,
            'access_count': sum(self.access_count.values())
        }

# 全局缓存实例
llm_cache = SmartCache(max_size=500, expiration_time=7200)  # LLM评估缓存
extraction_cache = SmartCache(max_size=300, expiration_time=3600)  # 三元组提取缓存
normalization_cache = SmartCache(max_size=400, expiration_time=3600)  # 数据标准化缓存

# 缓存装饰器
def cache_result(cache_instance):
    """缓存结果的装饰器"""
    def decorator(func):
        def wrapper(*args, **kwargs):
            # 生成缓存键
            key = (func.__name__, args, frozenset(kwargs.items()))
            
            # 尝试从缓存获取
            cached_result = cache_instance.get(key)
            if cached_result is not None:
                print(f"从缓存获取结果: {func.__name__}")
                return cached_result
            
            # 执行函数
            result = func(*args, **kwargs)
            
            # 缓存结果
            cache_instance.set(key, result)
            print(f"缓存结果: {func.__name__}")
            
            return result
        return wrapper
    return decorator
