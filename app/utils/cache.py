import time
from functools import wraps
from collections import OrderedDict

class SimpleCache:
    """简单的内存缓存实现"""
    def __init__(self, max_size=1000, default_ttl=300):
        self.cache = OrderedDict()
        self.max_size = max_size
        self.default_ttl = default_ttl
    
    def get(self, key):
        """获取缓存值"""
        if key not in self.cache:
            return None
        
        value, expire_at = self.cache[key]
        if time.time() > expire_at:
            del self.cache[key]
            return None
        
        # 移到末尾，表示最近使用
        self.cache.move_to_end(key)
        return value
    
    def set(self, key, value, ttl=None):
        """设置缓存值"""
        ttl = ttl or self.default_ttl
        expire_at = time.time() + ttl
        
        # 如果缓存已满，删除最旧的项
        if len(self.cache) >= self.max_size:
            self.cache.popitem(last=False)
        
        self.cache[key] = (value, expire_at)
    
    def delete(self, key):
        """删除缓存值"""
        if key in self.cache:
            del self.cache[key]
    
    def clear(self):
        """清空缓存"""
        self.cache.clear()

# 创建全局缓存实例
cache = SimpleCache()

def cached(ttl=None):
    """缓存装饰器"""
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            # 生成缓存键
            key_parts = [func.__name__]
            key_parts.extend(str(arg) for arg in args)
            key_parts.extend(f"{k}={v}" for k, v in sorted(kwargs.items()))
            cache_key = "_".join(key_parts)
            
            # 尝试从缓存获取
            cached_value = cache.get(cache_key)
            if cached_value is not None:
                return cached_value
            
            # 执行函数并缓存结果
            result = func(*args, **kwargs)
            cache.set(cache_key, result, ttl)
            return result
        return wrapper
    return decorator

# 缓存管理工具
class CacheManager:
    @staticmethod
    def invalidate_pattern(pattern):
        """根据模式清除缓存"""
        keys_to_delete = []
        for key in list(cache.cache.keys()):
            if pattern in key:
                keys_to_delete.append(key)
        
        for key in keys_to_delete:
            cache.delete(key)
    
    @staticmethod
    def invalidate_function(func_name):
        """清除指定函数的所有缓存"""
        CacheManager.invalidate_pattern(func_name)
    
    @staticmethod
    def get_cache_stats():
        """获取缓存统计信息"""
        valid_count = 0
        expired_count = 0
        current_time = time.time()
        
        for key, (_, expire_at) in list(cache.cache.items()):
            if current_time > expire_at:
                expired_count += 1
            else:
                valid_count += 1
        
        return {
            'total': len(cache.cache),
            'valid': valid_count,
            'expired': expired_count,
            'max_size': cache.max_size
        }
