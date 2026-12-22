import sys
import os

# 添加当前目录到Python路径
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# 从app包中导入应用实例和数据库实例
from app import app, db

# 打印所有注册的路由
print("\n==========================================")
print("注册的路由:")
print("==========================================")
for rule in app.url_map.iter_rules():
    print(f"{rule.endpoint}: {rule.rule}")
print("==========================================\n")

if __name__ == '__main__':
    # 创建数据库表
    with app.app_context():
        db.create_all()
    
    # 打印管理页面链接
    print("\n==========================================")
    print("小麦病害知识质量评估系统已启动")
    print("==========================================")
    print("主页面: http://127.0.0.1:5002")
    print("管理页面: http://127.0.0.1:5002/admin")
    print("==========================================\n")
    
    app.run(debug=True, port=5002)
