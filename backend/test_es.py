import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

# 测试ES连接
try:
    print("🔍 正在测试Elasticsearch连接...")
    
    from utils.es_tools import SearchPapers, SearchPolicies
    print("✅ ES工具导入成功")
    
    # 尝试创建实例
    paper_tool = SearchPapers()
    policy_tool = SearchPolicies()
    print("✅ ES工具实例创建成功")
    
    # 检查配置信息
    from utils.es_tools import ES_CONFIG_DATA
    print(f"📡 ES配置: {ES_CONFIG_DATA}")
    
except ImportError as e:
    print(f"❌ ES工具导入失败: {e}")
except Exception as e:
    print(f"❌ ES测试出现问题: {e}")

print("\n🔍 正在检查环境和依赖...")

try:
    import elasticsearch
    print(f"✅ Elasticsearch客户端版本: {elasticsearch.__version__}")
except ImportError:
    print("❌ Elasticsearch客户端未安装")

try:
    import yaml
    print("✅ YAML解析器可用")
except ImportError:
    print("❌ YAML解析器未安装")

print(f"\n📚 当前工作目录: {os.getcwd()}")
print(f"📦 ES配置数据路径: {os.path.join(os.path.dirname(__file__), '..', 'config.yaml')}")