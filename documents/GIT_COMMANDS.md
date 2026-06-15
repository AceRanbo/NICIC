# Git 常用命令速查

这份文档用于日常开发时快速查 Git 命令。默认假设你在一个已有 Git 仓库中操作。

## 基础查看

### 查看当前状态

```bash
git status
```

常用参数：

- `--short`：简洁显示状态。
- `-s`：`--short` 的缩写。

示例：

```bash
git status --short
```

状态含义：

- `M file`：文件已修改。
- `A file`：新增文件已加入暂存区。
- `D file`：文件被删除。
- `?? file`：未跟踪的新文件。

### 查看提交历史

```bash
git log
```

常用参数：

- `--oneline`：每个 commit 显示一行。
- `--graph`：显示分支图。
- `--decorate`：显示分支名、tag 等引用。
- `-n <数量>`：只看最近 N 条。

示例：

```bash
git log --oneline --graph --decorate -n 10
```

### 查看某次提交内容

```bash
git show <commit>
```

常用参数：

- `--stat`：只看文件变更统计。
- `--name-only`：只看变更文件名。
- `--name-status`：看文件名和变更类型。

示例：

```bash
git show --stat HEAD
git show --name-status abc1234
```

## 查看差异

### 查看工作区未暂存改动

```bash
git diff
```

常用参数：

- `-- <file>`：只看某个文件。
- `--stat`：只看变更统计。

示例：

```bash
git diff -- README.md
git diff --stat
```

### 查看已暂存改动

```bash
git diff --staged
```

等价写法：

```bash
git diff --cached
```

### 比较两个分支或提交

```bash
git diff <a> <b>
```

示例：

```bash
git diff main feature/my-work
git diff HEAD~1 HEAD
```

## 暂存与提交

### 暂存文件

```bash
git add <file>
```

常用参数：

- `.`：暂存当前目录下所有变更。
- `-A`：暂存所有新增、修改、删除。
- `-p`：交互式选择部分改动暂存。

示例：

```bash
git add README.md
git add -A
git add -p
```

### 提交

```bash
git commit -m "message"
```

常用参数：

- `-m`：直接写提交信息。
- `-a`：自动暂存已跟踪文件的修改和删除，不包含未跟踪新文件。
- `--amend`：修改上一次提交。

示例：

```bash
git commit -m "Update git command notes"
git commit -am "Fix docs typo"
git commit --amend
```

注意：`--amend` 会改写上一次 commit。已经 push 给别人使用的 commit，谨慎 amend。

## 分支

### 查看分支

```bash
git branch
```

常用参数：

- `-a`：显示本地和远程分支。
- `-r`：只显示远程分支。
- `-vv`：显示本地分支跟踪的远程分支和领先/落后状态。

示例：

```bash
git branch -a
git branch -vv
```

### 创建分支

```bash
git branch <branch>
```

示例：

```bash
git branch feature/git-notes
```

### 切换分支

```bash
git switch <branch>
```

常用参数：

- `-c <branch>`：创建并切换到新分支。

示例：

```bash
git switch main
git switch -c feature/git-notes
```

旧写法：

```bash
git checkout <branch>
git checkout -b <branch>
```

### 删除分支

```bash
git branch -d <branch>
```

常用参数：

- `-d`：安全删除，分支未合并时会拒绝。
- `-D`：强制删除，可能丢失分支上的提交。

示例：

```bash
git branch -d feature/git-notes
```

## 远程仓库

### 查看远程地址

```bash
git remote -v
```

### 添加远程仓库

```bash
git remote add <name> <url>
```

示例：

```bash
git remote add origin git@github.com:user/repo.git
```

### 修改远程地址

```bash
git remote set-url <name> <url>
```

示例：

```bash
git remote set-url origin git@github.com:user/repo.git
```

### 拉取远程信息

```bash
git fetch
```

常用参数：

- `<remote>`：指定远程仓库，如 `origin`。
- `--all`：拉取所有远程仓库。
- `--prune`：清理本地已失效的远程分支引用。

示例：

```bash
git fetch origin
git fetch --all --prune
```

### 拉取并合并

```bash
git pull
```

常用参数：

- `--rebase`：用 rebase 方式整合远程提交。
- `<remote> <branch>`：指定远程分支。

示例：

```bash
git pull origin main
git pull --rebase origin main
```

### 推送

```bash
git push
```

常用参数：

- `-u`：设置当前分支的上游分支，后续可直接 `git push`。
- `<remote> <branch>`：指定推送到哪个远程和分支。
- `--force-with-lease`：较安全的强推，只有远程未被别人更新时才强推。

示例：

```bash
git push -u origin feature/git-notes
git push origin main
git push --force-with-lease
```

注意：避免使用 `git push --force`。如果必须改写远程历史，优先用 `--force-with-lease`。

## 合并与变基

### 合并分支

```bash
git merge <branch>
```

常用参数：

- `--no-ff`：即使可以快进，也创建 merge commit。
- `--abort`：合并冲突时放弃本次 merge。

示例：

```bash
git switch main
git merge feature/git-notes
git merge --abort
```

### 变基

```bash
git rebase <branch>
```

常用参数：

- `-i`：交互式 rebase，用于整理 commit。
- `--continue`：解决冲突后继续。
- `--abort`：放弃本次 rebase。

示例：

```bash
git switch feature/git-notes
git rebase main
git rebase -i HEAD~3
```

注意：不要随意 rebase 已经共享给别人使用的分支。

## 撤销与恢复

### 丢弃工作区某个文件的修改

```bash
git restore <file>
```

示例：

```bash
git restore README.md
```

注意：这会丢弃未提交修改，执行前先确认 `git diff`。

### 取消暂存

```bash
git restore --staged <file>
```

示例：

```bash
git restore --staged README.md
```

### 恢复某个文件到指定提交版本

```bash
git restore --source <commit> -- <file>
```

示例：

```bash
git restore --source HEAD~1 -- README.md
```

### 反做某个提交

```bash
git revert <commit>
```

常用参数：

- `--no-edit`：使用默认 revert 提交信息。
- `--no-commit`：只应用反向改动，不自动提交。

示例：

```bash
git revert abc1234
git revert --no-commit abc1234
```

`revert` 会新增一个反向提交，适合已经推送的历史。

### 重置当前分支

```bash
git reset <mode> <commit>
```

常用模式：

- `--soft`：只移动 HEAD，保留暂存区和工作区。
- `--mixed`：默认模式，保留工作区，清空相关暂存。
- `--hard`：丢弃工作区和暂存区改动，风险高。

示例：

```bash
git reset --soft HEAD~1
git reset --mixed HEAD~1
```

注意：`git reset --hard` 会丢失未提交修改。除非明确知道后果，否则不要用。

## 临时保存工作

### 保存当前未提交改动

```bash
git stash push -m "message"
```

常用参数：

- `-m`：添加说明。
- `-u`：同时保存未跟踪文件。
- `-a`：保存未跟踪和 ignored 文件。

示例：

```bash
git stash push -m "wip before rebase"
git stash push -u -m "include new files"
```

### 查看 stash

```bash
git stash list
```

### 恢复 stash

```bash
git stash pop
```

常用命令：

- `pop`：恢复并删除该 stash。
- `apply`：恢复但保留该 stash。
- `drop`：删除指定 stash。

示例：

```bash
git stash apply stash@{0}
git stash drop stash@{0}
```

## 标签

### 查看标签

```bash
git tag
```

### 创建标签

```bash
git tag <tag>
```

常用参数：

- `-a`：创建 annotated tag。
- `-m`：写 tag 信息。

示例：

```bash
git tag v0.1.0
git tag -a v0.1.0 -m "release v0.1.0"
```

### 推送标签

```bash
git push origin <tag>
```

推送所有标签：

```bash
git push origin --tags
```

## 常用排查

### 查看某行是谁改的

```bash
git blame <file>
```

常用参数：

- `-L <start>,<end>`：只看指定行范围。

示例：

```bash
git blame -L 10,30 README.md
```

### 搜索提交历史

```bash
git log --grep "keyword"
```

搜索改动内容：

```bash
git log -S "function_name"
```

常用参数：

- `--grep`：按提交信息搜索。
- `-S`：按代码内容新增/删除搜索。
- `--all`：搜索所有分支。

示例：

```bash
git log --all --grep "verilator"
git log --all -S "BuildState"
```

### 找回最近操作

```bash
git reflog
```

`reflog` 可以看到 HEAD 最近移动记录，常用于找回误 reset、误 rebase 前的位置。

## 推荐日常流程

### 开始新功能

```bash
git switch main
git pull --rebase origin main
git switch -c feature/my-work
```

### 提交改动

```bash
git status --short
git diff
git add -A
git diff --staged
git commit -m "Describe the change"
```

### 推送分支

```bash
git push -u origin feature/my-work
```

### 合并前更新分支

```bash
git fetch origin
git rebase origin/main
```

## 安全习惯

- 改文件前先看 `git status --short`。
- 提交前先看 `git diff` 和 `git diff --staged`。
- 不确定时优先用 `git revert`，少用 `git reset --hard`。
- 强推优先用 `git push --force-with-lease`，不要直接用 `--force`。
- 遇到冲突时先读冲突文件，再决定 `--continue` 或 `--abort`。
