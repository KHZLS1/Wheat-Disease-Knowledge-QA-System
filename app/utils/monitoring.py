import logging
import time
import os
from datetime import datetime
from functools import wraps

# 日志目录固定在项目根目录下，避免因启动时工作目录不同而在别处建 logs/
_PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))
_LOG_DIR = os.path.join(_PROJECT_ROOT, 'logs')

# 确保logs目录存在
os.makedirs(_LOG_DIR, exist_ok=True)

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(os.path.join(_LOG_DIR, 'app.log'), encoding='utf-8'),
        logging.StreamHandler()
    ]
)

class Logger:
    """日志记录工具"""
    
    @staticmethod
    def get_logger(name):
        """获取日志记录器"""
        return logging.getLogger(name)
    
    @staticmethod
    def info(message, extra=None):
        """记录信息日志"""
        logging.info(message, extra=extra)
    
    @staticmethod
    def error(message, extra=None):
        """记录错误日志"""
        logging.error(message, extra=extra)
    
    @staticmethod
    def warning(message, extra=None):
        """记录警告日志"""
        logging.warning(message, extra=extra)
    
    @staticmethod
    def debug(message, extra=None):
        """记录调试日志"""
        logging.debug(message, extra=extra)

def log_function(func):
    """函数执行日志装饰器"""
    @wraps(func)
    def wrapper(*args, **kwargs):
        logger = Logger.get_logger(func.__name__)
        start_time = time.time()
        
        try:
            logger.info(f"开始执行 {func.__name__}")
            result = func(*args, **kwargs)
            execution_time = time.time() - start_time
            logger.info(f"执行 {func.__name__} 完成，耗时 {execution_time:.2f} 秒")
            return result
        except Exception as e:
            execution_time = time.time() - start_time
            logger.error(f"执行 {func.__name__} 失败: {str(e)}")
            raise
    return wrapper

class HealthChecker:
    """健康检查工具"""
    
    @staticmethod
    def check_database():
        """检查数据库连接"""
        try:
            from app import db
            from sqlalchemy import text
            db.session.execute(text('SELECT 1'))
            return True
        except Exception as e:
            Logger.error(f"数据库检查失败: {str(e)}")
            return False
    
    @staticmethod
    def check_neo4j():
        """检查Neo4j连接"""
        try:
            from app.utils.neo4j_manager import neo4j_manager
            return neo4j_manager.check_connection()
        except Exception as e:
            Logger.error(f"Neo4j检查失败: {str(e)}")
            return False
    
    @staticmethod
    def get_system_status():
        """获取系统状态"""
        from app.models import SystemStats, Triple, Disease
        from app import db
        
        try:
            stats = SystemStats.query.first()
            total_triples = Triple.query.count()
            total_diseases = Disease.query.count()
            
            return {
                'status': 'healthy',
                'timestamp': datetime.now().isoformat(),
                'components': {
                    'database': HealthChecker.check_database(),
                    'neo4j': HealthChecker.check_neo4j()
                },
                'stats': {
                    'total_triples': total_triples,
                    'total_diseases': total_diseases,
                    'audit_count': stats.audit_count if stats else 0
                }
            }
        except Exception as e:
            Logger.error(f"获取系统状态失败: {str(e)}")
            return {
                'status': 'unhealthy',
                'timestamp': datetime.now().isoformat(),
                'error': str(e)
            }

# 全局日志实例
logger = Logger.get_logger('app')
