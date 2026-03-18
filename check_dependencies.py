#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
检查项目依赖安装情况
"""

import subprocess
import sys
from pathlib import Path

# 定义项目根目录
PROJECT_ROOT = Path("/Users/wensifan/Desktop/PaperResearch")

# 所有requirements.txt文件
REQUIREMENTS_FILES = [
    PROJECT_ROOT / "backend" / "requirements.txt",
    PROJECT_ROOT / "web_service" / "requirements.txt",
    PROJECT_ROOT / "ai_mode" / "requirements.txt",
]

def parse_requirements(filepath):
    """解析requirements.txt文件，提取包名"""
    packages = []
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                # 跳过注释和空行
                if not line or line.startswith('#'):
                    continue
                # 提取包名（去除版本号）
                if '==' in line:
                    pkg = line.split('==')[0]
                elif '>=' in line:
                    pkg = line.split('>=')[0]
                elif '[' in line:
                    pkg = line.split('[')[0]
                else:
                    pkg = line
                packages.append(pkg)
    except FileNotFoundError:
        print(f"⚠️  文件不存在: {filepath}")
    return packages

def check_package_installed(pkg_name):
    """检查包是否已安装"""
    try:
        subprocess.run(
            [sys.executable, '-c', f'import {pkg_name.replace("-", "_")}'],
            capture_output=True,
            check=True
        )
        return True
    except subprocess.CalledProcessError:
        return False

def main():
    print("=" * 60)
    print("PaperResearch 项目依赖检查")
    print("=" * 60)
    
    all_packages = {}
    
    # 收集所有依赖
    for req_file in REQUIREMENTS_FILES:
        print(f"\n📋 检查: {req_file.relative_to(PROJECT_ROOT)}")
        packages = parse_requirements(req_file)
        all_packages[req_file] = packages
        print(f"   发现 {len(packages)} 个依赖")
    
    # 合并所有唯一的包
    all_unique_packages = set()
    for packages in all_packages.values():
        all_unique_packages.update(packages)
    
    print("\n" + "=" * 60)
    print(f"总计需要检查: {len(all_unique_packages)} 个唯一依赖")
    print("=" * 60)
    
    # 检查每个包
    installed = []
    missing = []
    
    for pkg in sorted(all_unique_packages):
        if check_package_installed(pkg):
            installed.append(pkg)
            print(f"✅ {pkg}")
        else:
            missing.append(pkg)
            print(f"❌ {pkg}")
    
    print("\n" + "=" * 60)
    print("检查结果汇总")
    print("=" * 60)
    print(f"✅ 已安装: {len(installed)} 个")
    print(f"❌ 未安装: {len(missing)} 个")
    
    if missing:
        print("\n⚠️  缺失的依赖:")
        for pkg in missing:
            print(f"   - {pkg}")
        print("\n💡 安装命令:")
        print(f"   cd {PROJECT_ROOT}/backend && pip install -r requirements.txt")
        print(f"   cd {PROJECT_ROOT}/web_service && pip install -r requirements.txt")
        print(f"   cd {PROJECT_ROOT}/ai_mode && pip install -r requirements.txt")
    else:
        print("\n🎉 所有依赖都已安装！")
    
    return len(missing)

if __name__ == "__main__":
    sys.exit(main())
