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

1. 访问公司 GitLab 实例 URL
2. 点击 **Register** 注册新账号，或使用 LDAP/SSO 登录
3. 填写用户名、邮箱和密码

### 2.2 SSH 密钥配置

```bash
# 1. 生成 SSH 密钥（如已有可跳过）
ssh-keygen -t ed25519 -C "your.email@company.com"

# 2. 查看并复制公钥
cat ~/.ssh/id_ed25519.pub

# 3. 在 GitLab 中添加 SSH 密钥
#    Settings → SSH Keys → 粘贴公钥 → Add key

# 4. 测试连接
ssh -T git@gitlab.company.com
```

### 2.3 Git 全局配置

```bash
git config --global user.name "Your Name"
git config --global user.email "your.email@company.com"
git config --global core.editor "vim"
```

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
# SSH 克隆（推荐）
git clone git@gitlab.company.com:group/project.git

# HTTPS 克隆
git clone https://gitlab.company.com/group/project.git

# 克隆特定分支
git clone -b branch-name git@gitlab.company.com:group/project.git
```

### 3.3 项目设置要点

- **Members** — 管理项目成员及权限（Guest/Reporter/Developer/Maintainer/Owner）
- **Protected branches** — 保护分支，防止直接推送
- **Merge request approvals** — 设置 MR 审批规则
- **CI/CD Settings** — 配置环境变量、Runner 等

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
- 使用 `/due 2024-12-31` 设置截止日期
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

## 截图（如有 UI 变更）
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
# 定义流水线阶段
stages:
  - build
  - test
  - deploy

# 定义变量
variables:
  DOCKER_IMAGE: registry.company.com/project:latest

# 构建阶段
build:
  stage: build
  script:
    - echo "Building..."
    - make build
  artifacts:
    paths:
      - build/
    expire_in: 1 week

# 测试阶段
unit_test:
  stage: test
  script:
    - make test
  coverage: '/TOTAL.*\s+(\d+%)$/'
  artifacts:
    reports:
      junit: test-results.xml

# 部署阶段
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

# 仅特定分支
only:
  - main
  - develop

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

### 8.3 审查意见类型

```markdown
# 建议（Suggestion）— 可直接应用
```suggestion:-1+0
原代码行
```
建议修改为：
新代码行
```

# 评论（Comment）— 讨论性质
这是一个讨论点，你觉得这样处理是否更好？

# 必须修改（Must）— 阻塞合并
必须修复才能合并。
```

---

## 9. 常用命令速查

### 9.1 基础操作

```bash
# 查看远程仓库
git remote -v

# 查看所有分支
git branch -a

# 切换到已有分支
git checkout branch-name

# 创建并切换到新分支
git checkout -b feature/my-feature

# 查看状态
git status

# 查看提交历史
git log --oneline --graph --decorate -20
```

### 9.2 暂存与提交

```bash
# 暂存所有修改
git add .

# 暂存特定文件
git add path/to/file

# 交互式暂存
git add -p

# 提交
git commit -m "type: brief description"

# 修改最后一次提交（未推送时）
git commit --amend

# 修改最后一次提交信息
git commit --amend -m "new message"
```

### 9.3 分支同步

```bash
# 拉取远程更新
git fetch origin

# 拉取并合并
git pull origin main

# 拉取并变基（推荐）
git pull --rebase origin main

# 将当前分支变基到 main
git rebase main

# 解决冲突后继续变基
git rebase --continue

# 中止变基
git rebase --abort
```

### 9.4 MR 操作

```bash
# 推送并设置上游分支
git push -u origin feature/my-feature

# 强制推送（变基后，谨慎使用）
git push --force-with-lease origin feature/my-feature

# 将 MR 检到本地
# 在 MR 页面点击 "Check out branch" 按钮获取命令
```

### 9.5 撤销与回退

```bash
# 撤销工作区修改
git checkout -- filename
git restore filename    # Git ≥2.23

# 撤销暂存区
git reset HEAD filename
git restore --staged filename

# 回退到指定提交（保留修改）
git reset <commit-hash>

# 回退到指定提交（丢弃修改）
git reset --hard <commit-hash>

# 创建回退提交（推荐用于已推送的分支）
git revert <commit-hash>

# 暂存当前修改（临时切换任务）
git stash
git stash pop
git stash list
```

### 9.6 高级操作

```bash
# 交互式变基（整理提交历史）
git rebase -i HEAD~3

# 挑取特定提交到当前分支
git cherry-pick <commit-hash>

# 二分查找引入Bug的提交
git bisect start
git bisect bad HEAD
git bisect good <known-good-commit>

# 查看谁修改了某行代码
git blame file-path -L 10,20
```

---

## 10. 最佳实践

### 10.1 提交信息规范

采用 Conventional Commits 规范：

```
<type>(<scope>): <description>

[optional body]

[optional footer]
```

| Type | 说明 | 示例 |
|------|------|------|
| `feat` | 新功能 | `feat(auth): add login page` |
| `fix` | Bug 修复 | `fix(api): handle null response` |
| `docs` | 文档更新 | `docs: update README` |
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
# 不要提交敏感信息
# 使用 .gitignore 排除文件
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
4. git pull --rebase origin main  # 同步主分支变更
5. git push -u origin feature/my-feature
6. 在 GitLab 上创建 MR
7. 等待 CI 通过 + 代码审查
8. 根据反馈修改（commit → push）
9. MR 审批通过后合并
10. git checkout main && git pull origin main
12. git branch -d feature/my-feature  # 删除本地分支
```

---

## 参考资源

- [GitLab 官方文档](https://docs.gitlab.com/)
- [Git 官方文档](https://git-scm.com/doc)
- [Conventional Commits](https://www.conventionalcommits.org/)

---

> **提示**：本文档可根据团队实际工作流进行定制。如有补充或修改建议，欢迎提交 MR 更新。
