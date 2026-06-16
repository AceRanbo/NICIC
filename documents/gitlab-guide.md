# GitLab 使用指南

## 目录

1. [GitLab 简介](#1-gitlab-简介)
2. [账号与基础设置](#2-账号与基础设置)
3. [项目管理](#3-项目管理)
4. [Issue 使用指南](#4-issue-使用指南)
5. [Merge Request 工作流](#5-merge-request-工作流)
6. [CI/CD 流水线](#6-cicd-流水线)
7. [分支策略与工作流](#7-分支策略与工作流)
8. [代码审查](#8-代码审查)
9. [常用命令速查](#9-常用命令速查)
10. [最佳实践](#10-最佳实践)
11. [附录：命令参数解析](#11-附录命令参数解析)

---

## 1. GitLab 简介

GitLab 是一个基于 Git 的 DevOps 平台，提供源代码管理、CI/CD、项目管理、安全扫描等一体化功能。本指南基于自托管 GitLab 实例编写。

### 核心概念

| 概念 | 说明 |
|------|------|
| **Project** | 代码仓库，包含源代码、Wiki、Issue 等 |
| **Group** | 项目组，用于组织和管理多个项目 |
| **Issue** | 任务、Bug、功能请求的跟踪单元 |
| **Merge Request (MR)** | 代码合并请求，对应 GitHub 的 Pull Request |
| **Pipeline** | CI/CD 流水线，自动化构建、测试、部署 |
| **Runner** | 执行 Pipeline 任务的代理程序 |

---

## 2. 账号与基础设置

### 2.1 注册与登录

1. 访问 GitLab 实例 URL（如 `http://192.168.0.188`）
2. 点击 **Register** 注册新账号，或使用 LDAP/SSO 登录
3. 填写用户名、邮箱和密码

### 2.2 查看当前 Git 配置

在对配置做任何修改之前，先看看自己已经配了什么：

```bash
# 查看所有全局配置（通常很短）
git config --global --list

# 只查看用户名和邮箱
git config --global user.name
git config --global user.email

# 查看所有生效的配置（global + local 合并，local 优先）
# 如果内容太长进入了分页器，按 q 退出
git config --list

# 查看 SSH 目录下有没有密钥
ls -la ~/.ssh/
```

### 2.3 SSH 密钥配置（推荐，免除每次输入密码）

SSH 密钥是一种免密认证方式。配置后，Git 操作（clone/push/pull）不再需要输入账号密码。

#### 工作流程

```
本机生成密钥  →  公钥上传 GitLab  →  SSH 测试连通  →  远程地址用 SSH 格式
     ↓  步骤①②          ↓  步骤③             ↓  步骤④             ↓  步骤⑤
```

每一步的作用和命令如下。

#### 步骤①：生成 SSH 密钥

```bash
ssh-keygen -t ed25519 -C "your.email@company.com"
```

执行后会提示：
```
Enter file in which to save the key (/home/you/.ssh/id_ed25519):   ← 直接回车
Enter passphrase (empty for no passphrase):                         ← 回车跳过，或设密码
```

> **说明**：`-t ed25519` 指定密钥类型为 Ed25519（目前最推荐的算法，快且安全）；`-C` 是注释，通常写邮箱方便识别。

#### 步骤②：查看并复制公钥

```bash
cat ~/.ssh/id_ed25519.pub
```

输出类似：
```
ssh-ed25519 AAAAC3NzaC1l...很长一串... your.email@company.com
```

把整行复制下来。

> **注意**：`id_ed25519.pub` 是**公钥**（可以给任何人），同目录下 `id_ed25519` 是**私钥**（绝不给别人）。

#### 步骤③：将公钥上传 GitLab

1. 浏览器登录 GitLab → 右上角头像 → **Settings**
2. 左侧菜单 → **SSH Keys**
3. 把步骤②复制的公钥粘贴到 **Key** 文本框
4. **Title** 随意填（如 "我的开发机"），**Expiration date** 可选
5. 点击 **Add key**

#### 步骤④：测试 SSH 连接

```bash
ssh -T git@你的GitLab主机
```

实际示例：
```bash
ssh -T git@192.168.0.188
```

成功输出：
```
Welcome to GitLab, @你的用户名!
```

> **常见错误**：`ssh: Could not resolve hostname http://192.168.0.188/`
> 
> 不要在地址前加 `http://`，SSH 格式是 `git@主机`，不是 `git@http://主机`。

#### 步骤⑤：确保远程地址是 SSH 格式 ⚠️

**这是最容易踩坑的一步。** SSH 密钥配好了，但远程地址如果是 HTTP 格式，照样会要密码。

```bash
# 查看当前远程地址
git remote -v

# HTTP 地址（错误 ❌）—— 会要密码
# gitlab  http://192.168.0.188/AI4IC/ai4ic.git

# SSH 地址（正确 ✅）—— 用密钥
# gitlab  git@192.168.0.188:AI4IC/ai4ic.git
```

如果远程地址是 HTTP 格式，用 `git remote set-url` 修改：

```bash
# 把 gitlab 远程地址从 HTTP 改成 SSH
git remote set-url gitlab git@192.168.0.188:AI4IC/ai4ic.git
```

> **核心规则**：
> - `git@主机:路径` → 走 SSH 密钥，无需密码
> - `http(s)://主机/路径` → 走账号密码/token

#### 完整验证

```bash
# 1. 确认密钥已上传 GitLab
ssh -T git@192.168.0.188
# 期望：Welcome to GitLab, @username!

# 2. 确认远程地址是 SSH 格式
git remote -v
# 期望：git@192.168.0.188:...

# 3. 推送测试
git push gitlab main
# 期望：直接成功，不询问密码
```

### 2.4 Git 全局配置

```bash
# 设置提交时显示的用户名和邮箱（和认证无关，仅用于标注提交者身份）
git config --global user.name "Your Name"
git config --global user.email "your.email@company.com"

# 设置默认编辑器
git config --global core.editor "vim"
```

### 2.5 同时使用 GitHub 和 GitLab（多远程仓库）

在实际工作中，同一个项目可能同时托管在 GitHub 和 GitLab 上。一个仓库可以添加多个远程。

#### 添加多个远程

```bash
# 查看现有远程
git remote -v

# 添加 GitLab 远程（取名 gitlab，和 origin 不冲突）
git remote add gitlab git@192.168.0.188:group/project.git

# 一个叫 origin（GitHub），一个叫 gitlab（GitLab），互不影响
```

#### 推送时选择目标

```bash
git push origin main    # 推到 GitHub
git push gitlab main    # 推到 GitLab
```

#### 清理重复远程

```bash
# 删除不需要的远程
git remote remove 远程名

# 修改已有远程的地址
git remote set-url 远程名 新地址
```

### 2.6 GitHub 和 GitLab 的配置会冲突吗？

**不会冲突。** 各司其职：

| 配置项 | 作用域 | 是否冲突 |
|--------|--------|----------|
| `user.name` / `user.email` | Git 全局，与平台无关 | ❌ 不冲突，一套配置两个平台共用 |
| SSH 公钥 | 要分别上传到各平台 | ❌ 同一个 `.pub` 可以同时添加到 GitHub 和 GitLab |
| 远程地址 | 每个仓库独立维护 | ❌ 不同名称（`origin` vs `gitlab`）互不影响 |
| 认证方式 | 可以混合 | ❌ GitHub 用 `gh` 凭证助手 + HTTPS，GitLab 用 SSH，完全独立 |

> **一句话**：`user.name`/`user.email` 决定提交记录上的名字，跟登录无关。一把 SSH 公钥可以贴到 N 个平台。

---

## 3. 项目管理

### 3.1 创建项目

1. 点击顶部导航栏 **+** → **New project**
2. 选择创建方式：
   - **Create blank project** — 创建空项目
   - **Create from template** — 从模板创建
   - **Import project** — 从 GitHub/Bitbucket 等导入
3. 填写项目名称、描述、可见性级别（Private/Internal/Public）
4. 可选择初始化 README

### 3.2 克隆项目

```bash
# SSH 克隆（推荐，需先配好 SSH 密钥）
git clone git@192.168.0.188:group/project.git

# HTTPS 克隆（需要账号密码或 token）
git clone https://gitlab.company.com/group/project.git

# 克隆特定分支
git clone -b branch-name git@192.168.0.188:group/project.git
```

### 3.3 项目设置要点

- **Members** — 管理项目成员及权限（Guest/Reporter/Developer/Maintainer/Owner）
- **Protected branches** — 保护分支，防止直接推送
- **Merge request approvals** — 设置 MR 审批规则
- **CI/CD Settings** — 配置环境变量、Runner 等

### 3.4 保护分支（Protected Branches）

**防止有人直接 push 到 `main`。** 设置路径：

```
GitLab 网页 → Settings → Repository → Protected branches
```

推荐配置：

| 选项 | 建议值 | 效果 |
|------|--------|------|
| Allowed to push | **No one** | 禁止 `git push` 直接推到 main |
| Allowed to merge | **Maintainers** | 只有 Maintainer 能点合并按钮 |
| Code owner approval | **勾选** | 必须指定的人审批后才能合并 |

> 所有人只能通过 **创建 MR → 审查 → 合并** 来修改 main，无法绕过。
> 这就是 `git push --force` 被 GitLab 拒绝的原因——main 分支受保护，服务端直接拦截。

### 3.5 推送时本地和远端分支名需要相同吗？

**不需要，但强烈建议保持一致。**

```bash
# 本地名和远端名不同（合法但不推荐）
git push origin local-branch:remote-branch

# -u 的完整写法
git push -u origin feature/login:feature/login

# 简写（本地和远端同名）
git push -u origin feature/login
```

> 团队协作时分支名不一致会带来沟通成本，保持同名是最简单有效的约定。

---

## 4. Issue 使用指南

### 4.1 创建 Issue

1. 进入项目 → **Issues** → **New issue**
2. 填写标题和描述（支持 Markdown）
3. 选择 **Assignee**（负责人）、**Milestone**（里程碑）、**Labels**（标签）
4. 设置权重（Weight）和截止日期（Due date）

### 4.2 Issue 模板

在项目根目录创建 `.gitlab/issue_templates/` 目录，放置 Markdown 模板：

```
.gitlab/issue_templates/
├── bug_report.md
├── feature_request.md
└── task.md
```

**Bug 报告模板示例：**

```markdown
## 问题描述
<!-- 简要描述问题 -->

## 复现步骤
1. 
2. 
3. 

## 预期行为

## 实际行为

## 环境信息
- 操作系统：
- 浏览器/版本：

## 截图/日志
```

### 4.3 Issue 管理技巧

- 使用 `/label ~bug ~frontend` 快速添加标签
- 使用 `/assign @username` 分配任务
- 使用 `/due 2026-12-31` 设置截止日期
- 在提交信息中引用 Issue：`fix: resolve login bug (#42)`
- 使用 `/estimate 4h` 估算工时（需要配置时间跟踪）

---

## 5. Merge Request 工作流

### 5.1 创建 Merge Request

**方式一：从分支推送自动提示**

```bash
git checkout -b feature/my-feature
# ... 编写代码 ...
git add .
git commit -m "feat: add my feature"
git push -u origin feature/my-feature
# GitLab 会显示创建 MR 的链接
```

**方式二：手动创建**

1. 进入项目 → **Merge Requests** → **New merge request**
2. 选择源分支和目标分支
3. 填写标题、描述
4. 选择 Assignee 和 Reviewer
5. 勾选 **Delete source branch when merge request is accepted**（推荐）

### 5.2 MR 描述模板

在 `.gitlab/merge_request_templates/` 下创建模板：

```markdown
## 变更说明
<!-- 简要描述本次变更 -->

## 变更类型
- [ ] Bug 修复
- [ ] 新功能
- [ ] 重构
- [ ] 文档更新

## 测试
- [ ] 单元测试通过
- [ ] 集成测试通过
- [ ] 手动测试完成

## 关联 Issue
Closes #
```

### 5.3 MR 生命周期

```
[Open] → [Draft/WIP] → [Ready for Review] → [Approved] → [Merged] → [Closed]
                                                        ↘ [Closed（未合并）]
```

### 5.4 合并策略

| 策略 | 说明 |
|------|------|
| **Merge commit** | 保留完整的分支历史，创建一个合并提交 |
| **Merge commit with semi-linear history** | 要求分支是目标分支的最新状态，然后创建合并提交 |
| **Fast-forward merge** | 直接将目标分支指针移动到源分支的 HEAD，线性历史 |

---

## 6. CI/CD 流水线

### 6.1 `.gitlab-ci.yml` 基础

在项目根目录创建 `.gitlab-ci.yml`：

```yaml
stages:
  - build
  - test
  - deploy

variables:
  DOCKER_IMAGE: registry.company.com/project:latest

build:
  stage: build
  script:
    - echo "Building..."
    - make build
  artifacts:
    paths:
      - build/
    expire_in: 1 week

unit_test:
  stage: test
  script:
    - make test
  coverage: '/TOTAL.*\s+(\d+%)$/'
  artifacts:
    reports:
      junit: test-results.xml

deploy_staging:
  stage: deploy
  script:
    - echo "Deploying to staging..."
    - ansible-playbook deploy.yml
  environment:
    name: staging
  only:
    - main
```

### 6.2 Pipeline 触发方式

| 触发方式 | 说明 |
|---------|------|
| **Push** | 每次推送自动触发 |
| **MR** | 创建/更新 MR 时触发 |
| **Schedule** | 按 Cron 表达式定时触发 |
| **Manual** | 手动点击触发 |
| **API** | 通过 API 调用触发 |

### 6.3 常用 CI 配置片段

```yaml
# 仅在 MR 中运行
only:
  - merge_requests

# 缓存依赖
cache:
  key: ${CI_COMMIT_REF_SLUG}
  paths:
    - node_modules/
    - .venv/

# 条件执行
rules:
  - if: $CI_COMMIT_BRANCH == "main"
    when: always
  - if: $CI_PIPELINE_SOURCE == "merge_request_event"
    when: manual

# 多阶段并行
test_parallel:
  stage: test
  script: pytest
  parallel: 4
```

---

## 7. 分支策略与工作流

### 7.1 Git Flow（推荐用于发布周期明确的项目）

```
main        ★ ────── ★ ────── ★ ────── ★    (生产版本)
            \       / \       /
develop     ★ ─ ★ ─ ★ ─ ★ ─ ★ ─ ★ ─ ★      (开发主线)
              \   /     \   /
feature/       ★─★       ★─★                (功能分支)
```

| 分支 | 用途 |
|------|------|
| `main` | 生产就绪代码，只接受来自 develop 或 hotfix 的 MR |
| `develop` | 集成开发分支 |
| `feature/*` | 新功能开发，从 develop 分出，合并回 develop |
| `release/*` | 发布准备，从 develop 分出，合并到 main 和 develop |
| `hotfix/*` | 紧急修复，从 main 分出，合并到 main 和 develop |

### 7.2 GitHub Flow（推荐用于持续部署项目）

```
main  ★ ───────── ★ ────────── ★
       \         / \          /
feat/   ★ ─ ★ ─ ★   ★ ─ ★ ─ ★
```

- `main` 始终可部署
- 所有分支从 `main` 分出
- 通过 MR 合并回 `main`
- 合并后立即部署

### 7.3 分支命名规范

```
feature/<模块>-<简短描述>     # feature/multiplier-add-pipeline
bugfix/<issue-id>-<描述>      # bugfix/42-login-error
hotfix/<描述>-<日期>           # hotfix/critical-fix-20240601
release/<版本号>               # release/v1.2.0
docs/<描述>                    # docs/api-documentation
refactor/<模块>-<描述>         # refactor/auth-module
```

---

## 8. 代码审查

### 8.1 审查者指南

1. **阅读 MR 描述** — 理解变更意图
2. **检查 CI 状态** — 流水线是否通过
3. **逐文件审查** — 关注逻辑正确性、代码风格、安全性
4. **提出建议或问题** — 使用 Comment 或 Suggestion
5. **批准或请求修改** — 做出明确决定

### 8.2 提交者指南

1. **保持 MR 小而聚焦** — 一个 MR 做一件事
2. **创建 Draft MR** — 使用 `Draft:` 前缀或 Draft 状态标记未完成的工作
3. **及时回应审查意见** — 修复、讨论或说明理由
4. **自行审查** — 提交前先走一遍自己的 diff

---

## 9. 常用命令速查

### 9.1 远程管理

```bash
git remote -v                        # 查看所有远程仓库和地址
git remote add <名称> <地址>          # 添加远程
git remote remove <名称>              # 删除远程
git remote set-url <名称> <新地址>    # 修改远程地址
```

### 9.2 暂存与提交

```bash
git add .                            # 暂存所有修改
git add path/to/file                 # 暂存特定文件
git commit -m "type: brief desc"     # 提交
git commit --amend                   # 修改最后一次提交（未推送时）
```

### 9.3 分支同步

```bash
git fetch origin                     # 拉取远程更新（不合并）
git pull --rebase origin main        # 拉取并变基（推荐）
git rebase main                      # 将当前分支变基到 main
git rebase --continue                # 解决冲突后继续变基
git rebase --abort                   # 中止变基
```

### 9.4 推送

```bash
git push -u origin feature/foo       # 推送并设置上游分支
git push origin main                 # 推到 origin 的 main
git push gitlab main                 # 推到 gitlab 的 main
git push --force-with-lease          # 安全强制推送（仅推送到自己分支时用）
```

### 9.5 撤销与回退

```bash
git restore filename                 # 撤销工作区修改
git restore --staged filename        # 撤销暂存区
git reset --hard <commit-hash>       # 回退到指定提交（丢弃修改）
git revert <commit-hash>             # 创建回退提交（推荐用于已推送的分支）
git stash                            # 暂存修改，临时切换任务
git stash pop                        # 恢复暂存的修改
```

### 9.6 查看历史

```bash
git log --oneline --graph -20        # 图形化提交历史
git blame file-path -L 10,20         # 查看谁修改了某行代码
git status                           # 查看当前状态
git branch -a                        # 查看所有分支（本地 + 远程跟踪）
```

---

## 10. 最佳实践

### 10.1 提交信息规范（Conventional Commits）

```
<type>(<scope>): <description>
```

| Type | 说明 | 示例 |
|------|------|------|
| `feat` | 新功能 | `feat(auth): add login page` |
| `fix` | Bug 修复 | `fix(api): handle null response` |
| `docs` | 文档更新 | `docs: add GitLab guide` |
| `style` | 代码格式 | `style: format with prettier` |
| `refactor` | 重构 | `refactor(db): extract query builder` |
| `test` | 测试 | `test: add unit tests for utils` |
| `chore` | 构建/工具 | `chore(deps): update dependencies` |

### 10.2 工作流建议

1. **提交前先拉取** — `git pull --rebase` 避免不必要的合并提交
2. **保持提交原子化** — 一个提交只做一件事
3. **尽早创建 MR** — 使用 Draft 状态，便于提前获得反馈
4. **小步快跑** — MR 控制在 500 行以内，便于审查
5. **清理分支** — 合并后删除远程和本地特性分支

### 10.3 安全建议

```bash
# .gitignore 示例
*.log
.env
*.local
build/
.vscode/
node_modules/

# 如果意外提交了敏感信息：
git filter-branch --force --index-filter \
  "git rm --cached --ignore-unmatch path/to/secret-file" \
  --prune-empty -- --all
```

### 10.4 日常开发流程总结

```
1. git checkout main && git pull origin main
2. git checkout -b feature/my-feature
3. [编写代码 + 频繁原子提交]
4. git pull --rebase origin main         # 同步主分支变更
5. git push -u origin feature/my-feature # 推送
6. 在 GitLab 上创建 MR
7. 等待 CI 通过 + 代码审查
8. 根据反馈修改（commit → push）
9. MR 审批通过后合并
10. git checkout main && git pull origin main
11. git branch -d feature/my-feature     # 删除本地分支
```

---

## 11. 附录：命令参数解析

本附录按命令分类，解释每个参数的含义，方便初学者理解"为什么这么写"。

### A. SSH 相关

| 命令 | 参数 | 含义 |
|------|------|------|
| `ssh-keygen` | — | SSH Key Generator，生成密钥对 |
| | `-t ed25519` | **t**ype，指定密钥类型。`ed25519` 是目前最推荐的算法，比老式 `rsa` 快且安全 |
| | `-C "..."` | **C**omment，给密钥贴标签（通常是邮箱），方便以后区分 |
| `cat` | — | Con**cat**enate，把文件内容打印到终端 |
| | `~/.ssh/id_ed25519.pub` | 公钥文件路径。`~` = 家目录，`.pub` = 公钥（public key） |
| `ssh` | — | 建立 SSH 连接 |
| | `-T` | 禁用伪终端分配，不打开交互 shell，只测连接 |
| | `git@主机` | 以 `git` 用户身份连接目标主机 |

### B. Git 配置相关

| 命令 | 参数 | 含义 |
|------|------|------|
| `git config` | — | 读取或写入 Git 配置 |
| | `--global` | 操作用户级配置（`~/.gitconfig`），对所有仓库生效 |
| | `--local` | 操作仓库级配置（`.git/config`），只对当前仓库生效 |
| | `--list` | 列出所有配置项 |
| | `user.name "..."` | 设置提交者姓名 |
| | `user.email "..."` | 设置提交者邮箱 |
| | `core.editor "vim"` | 设置 Git 使用的默认文本编辑器 |

### C. 远程管理相关

| 命令 | 参数 | 含义 |
|------|------|------|
| `git remote` | — | 管理远程仓库 |
| | `-v` | **v**erbose，详细模式，显示远程地址（否则只显示名称） |
| | `add <名> <址>` | 添加一个新远程 |
| | `remove <名>` | 删除一个远程 |
| | `set-url <名> <新址>` | 修改已有远程的 URL |
| `git clone` | — | 克隆远程仓库到本地 |
| | `-b <分支名>` | **b**ranch，克隆指定分支（不写则克隆默认分支） |

### D. 分支与提交相关

| 命令 | 参数 | 含义 |
|------|------|------|
| `git branch` | — | 管理分支 |
| | `-a` | **a**ll，列出所有分支（本地 + 远程跟踪） |
| | `-d <分支名>` | **d**elete，删除已合并的分支 |
| `git checkout` | — | 切换分支或恢复文件 |
| | `-b <分支名>` | **b**ranch，创建新分支并切换到它 |
| `git add` | `.` | 暂存当前目录下所有变更 |
| | `-p` | **p**atch，交互式暂存，逐块确认 |
| `git commit` | `-m "..."` | **m**essage，直接写提交信息（不加则打开编辑器） |
| | `--amend` | 修改上一次提交（替换而非新建） |
| `git log` | `--oneline` | 每个提交只显示一行 |
| | `--graph` | 用 ASCII 画出分支图 |
| | `--decorate` | 显示分支名和标签 |
| | `-20` | 只显示最近 20 条 |

### E. 同步与推送相关

| 命令 | 参数 | 含义 |
|------|------|------|
| `git fetch` | — | 从远程拉取更新，**但不合并**到当前分支 |
| `git pull` | — | 从远程拉取并合并（= fetch + merge） |
| | `--rebase` | 拉取后用变基代替合并，产生更干净的历史 |
| `git push` | — | 推送本地提交到远程 |
| | `-u <远程> <分支>` | **u**pstream，推送并设置上游跟踪（之后只需 `git push`） |
| | `<本地>:<远端>` | 指定不同的本地和远端分支名，如 `git push origin local:remote` |
| | `--force-with-lease` | 安全强制推送：远程分支和自己上次看到的一致才推（防止覆盖他人提交） |
| | `--force` | 强制覆盖远程（危险，受保护分支会拒绝） |

### F. 撤销相关

| 命令 | 参数 | 含义 |
|------|------|------|
| `git restore` | `<文件>` | 丢弃工作区修改，恢复到上次提交的状态 |
| | `--staged <文件>` | 把文件从暂存区撤回到工作区（不丢修改） |
| `git reset` | `--hard <hash>` | 回退到指定提交，丢弃所有后续修改（不可逆） |
| `git revert` | `<hash>` | 创建一个新提交来撤销某次提交的变更（安全，保留历史） |
| `git stash` | — | 把当前修改暂存到栈里，恢复干净工作区 |
| | `pop` | 取出最近一次 stash 并恢复 |
| | `list` | 查看 stash 列表 |

### G. 常用符号速记

| 符号 | 含义 |
|------|------|
| `~` | 当前用户的家目录（`/home/用户名`） |
| `*` | 在 `git branch` 输出中标记**当前所在分支** |
| `remotes/origin/main` | 远程跟踪分支——远程仓库 `origin` 上 `main` 分支的本地快照 |
| `-u` | upstream 的缩写，设置上游跟踪 |
| `-v` | verbose 的缩写，显示详细信息 |
| `-a` | all 的缩写，显示全部 |
| `-b` | branch 的缩写，创建分支 |
| `-d` | delete 的缩写，删除 |
| `-t` | type 的缩写，指定类型 |
| `-C` | comment 的缩写，添加注释 |
| `-T` | 在 SSH 中禁用伪终端 |

---

## 参考资源

- [GitLab 官方文档](https://docs.gitlab.com/)
- [Git 官方文档](https://git-scm.com/doc)
- [Conventional Commits](https://www.conventionalcommits.org/)

---

> **提示**：本文档可根据团队实际工作流进行定制。如有补充或修改建议，欢迎提交 MR 更新。
