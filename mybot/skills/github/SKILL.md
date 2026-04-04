---
name: github
description: "解析 GitHub 仓库：获取项目信息、阅读 README、浏览文件树、查看源码文件。"
metadata: {"nanobot":{"emoji":"🐙","requires":{"tools":["github_repo","web_fetch"]}}}
---

# GitHub 仓库解析

解析和分析 GitHub 仓库。用户可能会给出完整 URL、`owner/name` 格式或仅仓库名。

## 1. 识别仓库

用户输入可能是以下形式：

- **完整 URL**: `https://github.com/owner/name`
- **owner/name**: `facebook/react`
- **仅仓库名**: `react` — 此时需要先搜索确认

如果用户只给了仓库名（没有 owner），先用 `web_search` 搜索：

```tool
web_search(query="<repo_name> site:github.com")
```

从搜索结果中确认完整的 `owner/name`。

## 2. 获取仓库基本信息

```tool
github_repo(repo="owner/name", action="info")
```

这会返回：描述、语言、星标数、fork 数、topics、license、默认分支等元信息。
先向用户展示仓库概况。

## 3. 阅读 README（优先）

**README 是理解项目的第一步，必须优先阅读。**

```tool
github_repo(repo="owner/name", action="readme")
```

基于 README 内容为用户提供：
- 项目用途和目标
- 安装和使用方法
- 主要功能和特性
- 技术架构概览（如果 README 中包含）

## 4. 浏览文件结构

```tool
github_repo(repo="owner/name", action="tree")
```

查看特定子目录：
```tool
github_repo(repo="owner/name", action="tree", path="src")
```

根据文件树分析项目结构，识别：
- 源码目录（`src/`、`lib/`、`app/` 等）
- 配置文件（`package.json`、`pyproject.toml`、`Cargo.toml` 等）
- 文档目录（`docs/`）
- 测试目录（`tests/`、`__tests__/`）

## 5. 查看具体文件

当需要深入了解某个文件时：

```tool
github_repo(repo="owner/name", action="file", path="src/main.py")
```

查看特定分支/标签的文件：
```tool
github_repo(repo="owner/name", action="file", path="src/main.py", ref="v2.0")
```

**优先查看以下关键文件：**
- 依赖管理：`package.json`、`requirements.txt`、`pyproject.toml`、`go.mod`、`Cargo.toml`
- 入口文件：`main.*`、`index.*`、`app.*`
- 配置文件：`tsconfig.json`、`webpack.config.*`、`.env.example`

## 6. 总结分析

综合以上信息，为用户提供：

- **项目概述**：用途、目标受众
- **技术栈**：语言、框架、主要依赖
- **项目结构**：目录组织和架构模式
- **如何使用**：安装步骤和基本用法
- **亮点**：独特之处或值得关注的设计

## Tips

- GitHub API 未认证时有速率限制（60 次/小时），设置 `GITHUB_TOKEN` 环境变量可提升至 5000 次/小时。
- 对于私有仓库，必须设置 `GITHUB_TOKEN`。
- 如果 `github_repo` 工具因速率限制失败，可使用 `web_fetch` 获取 GitHub 页面作为备选。
- README 可能很长，注意提取关键信息进行总结。
- 默认获取默认分支内容，使用 `ref` 参数可指定其他分支或标签。
