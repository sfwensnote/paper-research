#!/bin/bash

# AI学术辅助平台 - 停止脚本

# 获取脚本所在目录
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

# 配置
PID_FILE="$SCRIPT_DIR/app.pid"

# 检查PID文件是否存在
if [ ! -f "$PID_FILE" ]; then
    echo "⚠️  未找到PID文件，服务可能未运行"
    exit 0
fi

# 读取PID
PID=$(cat "$PID_FILE")

# 检查进程是否存在
if ! ps -p "$PID" > /dev/null 2>&1; then
    echo "⚠️  进程不存在 (PID: $PID)，清理PID文件"
    rm -f "$PID_FILE"
    exit 0
fi

# 停止服务
echo "🛑 正在停止服务 (PID: $PID)..."

# 尝试优雅停止 (SIGTERM)
kill "$PID" 2>/dev/null

# 等待进程结束
for i in {1..10}; do
    if ! ps -p "$PID" > /dev/null 2>&1; then
        echo "✅ 服务已停止"
        rm -f "$PID_FILE"
        exit 0
    fi
    sleep 1
done

# 如果还未停止，强制终止 (SIGKILL)
echo "⚠️  优雅停止超时，强制终止进程..."
kill -9 "$PID" 2>/dev/null

# 再次检查
sleep 1
if ! ps -p "$PID" > /dev/null 2>&1; then
    echo "✅ 服务已强制停止"
    rm -f "$PID_FILE"
    exit 0
else
    echo "❌ 无法停止服务，请手动处理"
    exit 1
fi
