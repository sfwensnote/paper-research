#!/bin/bash

# AI学术辅助平台 - 启动脚本

# 获取脚本所在目录
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

# 配置
HOST="0.0.0.0"
PORT=${PORT:-28765}  # 默认28765，可通过环境变量覆盖
PID_FILE="$SCRIPT_DIR/app.pid"
LOG_DIR="$SCRIPT_DIR/logs"

# 创建日志目录
mkdir -p "$LOG_DIR"

# 生成日志文件名（以时间命名）
LOG_FILE="$LOG_DIR/$(date +%Y%m%d_%H%M%S).log"

# 检查是否已经在运行
if [ -f "$PID_FILE" ]; then
    PID=$(cat "$PID_FILE")
    if ps -p "$PID" > /dev/null 2>&1; then
        echo "❌ 服务已在运行 (PID: $PID)"
        echo "如需重启，请先运行 ./stop.sh"
        exit 1
    else
        echo "⚠️  发现残留PID文件，正在清理..."
        rm -f "$PID_FILE"
    fi
fi

# 检查Python环境
if ! command -v python3 &> /dev/null; then
    echo "❌ 未找到 python3，请先安装Python 3"
    exit 1
fi

# 检查uvicorn
if ! python3 -c "import uvicorn" &> /dev/null; then
    echo "❌ 未找到 uvicorn，请先安装: pip install uvicorn"
    exit 1
fi

# 启动服务
echo "🚀 正在启动 AI学术辅助平台..."
echo "📍 主机: $HOST"
echo "📍 端口: $PORT"
echo "📝 日志: $LOG_FILE"

nohup python3 -m uvicorn main:app \
    --host "$HOST" \
    --port "$PORT" \
    --log-level info \
    > "$LOG_FILE" 2>&1 &

# 保存PID
echo $! > "$PID_FILE"

# 等待服务启动
sleep 2

# 检查服务状态
if ps -p $(cat "$PID_FILE") > /dev/null 2>&1; then
    echo "✅ 服务启动成功 (PID: $(cat "$PID_FILE"))"
    echo "📡 API地址: http://localhost:$PORT"
    echo "📖 API文档: http://localhost:$PORT/docs"
    echo ""
    echo "💡 使用 ./stop.sh 停止服务"
    echo "💡 使用 tail -f $LOG_FILE 查看日志"
else
    echo "❌ 服务启动失败，请查看日志: $LOG_FILE"
    rm -f "$PID_FILE"
    exit 1
fi
