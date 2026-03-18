# API故障转移机制说明

## 功能概述

实现了自动API故障转移机制，当主API端点出现403、401、429等错误或配额不足时，自动切换到备用API端点。

## 配置方法

### 1. 编辑 config.yaml

在 `research` 部分配置多个API端点：

```yaml
research:
  # API配置（支持多个端点，按优先级排序）
  api_endpoints:
    - name: primary
      api_key: sk-xxxxx  # 主API密钥
      api_base: http://172.23.40.126:8112/v1
      model_name: gpt-5
      priority: 1  # 优先级，数字越小优先级越高

    - name: backup
      api_key: sk-yyyyy  # 备用API密钥
      api_base: http://backup-server:8112/v1
      model_name: gpt-5
      priority: 2

  # 故障转移配置
  failover:
    enabled: true  # 是否启用故障转移
    fatal_status_codes: [401, 403, 429]  # 触发故障转移的HTTP状态码
    max_failures_before_switch: 2  # 连续失败多少次后切换端点
    cooldown_seconds: 300  # 端点冷却时间（秒），失败后多久可以重新尝试
```

### 2. 配置说明

**api_endpoints**: API端点列表
- `name`: 端点名称（用于日志识别）
- `api_key`: API密钥
- `api_base`: API基础URL
- `model_name`: 模型名称
- `priority`: 优先级（1最高，数字越大优先级越低）

**failover**: 故障转移配置
- `enabled`: 是否启用故障转移（true/false）
- `fatal_status_codes`: 触发立即切换的HTTP状态码列表
  - 401: 未授权
  - 403: 禁止访问（通常是配额不足）
  - 429: 请求过多（速率限制）
- `max_failures_before_switch`: 连续失败多少次后切换端点
- `cooldown_seconds`: 端点失败后的冷却时间（秒）

## 工作原理

### 1. 端点选择
- 系统按优先级（priority）从低到高排序端点
- 默认使用优先级最高的端点

### 2. 故障检测
- **致命错误**: 遇到配置的fatal_status_codes或配额不足错误时，立即标记端点为不可用
- **普通错误**: 连续失败次数达到max_failures_before_switch时，标记端点为不可用

### 3. 自动切换
- 当前端点不可用时，自动切换到下一个可用端点
- 切换时会在日志中记录：`Switching to endpoint 'backup' (index: 1)`

### 4. 端点恢复
- 失败的端点进入冷却期（cooldown_seconds）
- 冷却期结束后，端点自动恢复为可用状态
- 恢复时会在日志中记录：`Endpoint 'primary' cooldown completed, marking as available`

### 5. 重试机制
- 非致命错误会在当前端点重试
- 致命错误会立即切换到下一个端点
- 所有端点都失败后，抛出异常

## 日志示例

### 正常运行
```
INFO - Initialized API Manager with 2 endpoints
INFO -   - primary: http://172.23.40.126:8112/v1 (priority: 1)
INFO -   - backup: http://backup-server:8112/v1 (priority: 2)
INFO - Calling LLM API via 'primary' (timeout=300.0s)...
```

### 故障转移
```
WARNING - Endpoint 'primary' failed (count: 1, fatal: True): Error code: 403 - insufficient_user_quota
ERROR - Endpoint 'primary' marked as unavailable (cooldown: 300s)
INFO - Switching to endpoint 'backup' (index: 1)
INFO - Calling LLM API via 'backup' (timeout=300.0s)...
```

### 端点恢复
```
INFO - Endpoint 'primary' cooldown completed, marking as available
INFO - Endpoint 'primary' recovered, resetting failure count
```

## 兼容性

如果不配置多个端点，系统会自动兼容旧的配置格式：

```yaml
research:
  api_key: sk-xxxxx
  api_base: http://172.23.40.126:8112/v1
  model_name: gpt-5
```

此时系统会创建一个名为"default"的端点，故障转移功能不生效。

## 测试建议

1. **配置两个有效的API端点**
2. **故意让主端点失败**（如使用错误的API密钥）
3. **观察日志**，确认系统自动切换到备用端点
4. **等待冷却期结束**，确认主端点恢复

## 注意事项

1. 确保至少配置一个有效的API端点
2. 备用端点的model_name应与主端点兼容
3. cooldown_seconds不宜设置过短，避免频繁重试失败的端点
4. 建议将priority设置为连续的整数（1, 2, 3...）
