# MySQL 安装指南

## 方案一：下载官方 DMG 安装包（推荐）

### 1. 下载 MySQL

访问以下链接下载 macOS 版本：
```
https://dev.mysql.com/downloads/mysql/
```

操作步骤：
1. 选择 **macOS** 作为操作系统
2. 选择 **macOS 14 (x86, 64-bit), DMG Archive**（根据你的系统版本）
3. 点击 **Download** 按钮
4. 选择 **No thanks, just start my download**

### 2. 安装 MySQL

1. 双击下载的 `.dmg` 文件
2. 双击 `.pkg` 安装包
3. 按照向导完成安装
4. **重要**：安装过程中会提示设置 root 密码，请记住这个密码！

### 3. 启动 MySQL

安装完成后，在系统设置中找到 MySQL 并启动：
```
系统设置 → MySQL → Start MySQL Server
```

或者使用命令行：
```bash
sudo mysql.server start
```

### 4. 验证安装

```bash
mysql --version
mysql -u root -p
```

输入安装时设置的密码，如果进入 MySQL 命令行界面，说明安装成功。

### 5. 创建数据库

```sql
CREATE DATABASE education_research CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
EXIT;
```

---

## 方案二：使用 Homebrew 安装（需要网络）

如果你之后网络恢复了，可以用以下命令：

```bash
# 安装 Homebrew
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"

# 安装 MySQL
brew install mysql

# 启动 MySQL 服务
brew services start mysql

# 设置 root 密码
mysql_secure_installation

# 创建数据库
mysql -u root -p
CREATE DATABASE education_research CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
EXIT;
```

---

## 方案三：使用 SQLite（如果项目支持）

检查你的项目是否支持 SQLite 作为替代方案。编辑 `backend/database.py` 查看是否可以使用 SQLite。

但根据当前代码，项目使用的是 PyMySQL，所以建议使用方案一或方案二。

---

## 安装完成后

请告诉我：
1. MySQL root 密码是什么？
2. MySQL 是否成功启动了？

然后我会帮你完成项目的配置文件。
