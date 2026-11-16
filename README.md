# kirocrew-bots

Kiro Crew Bots 的开发闭环：扫描 → 整理 → 修复 → 审查，合并永远由人点。

## 导入

Bots 页 > Import from file，选 `dist/` 里的 `.kirobot` 文件。导入后把规则开头「配置」里的 `<占位>` 换成真实值。

| Bot | 作用 | 触发 |
|---|---|---|
| secure-committer | 提交前用 Continuum 差异扫描；有 Critical/High 不提交并提 issue | 你说「提交」 |
| triage | 读 PR 上 Continuum 的评论，去重；旧代码问题建 issue，PR 自己的问题交给 issue-fixer | 给它 PR 编号 |
| code-reviewer | 审质量和逻辑，发评论，不批准 | 给它 PR 编号 |
| issue-fixer | 领 issue 或 PR 问题，在 `fix/` 分支改代码、跑测试、提 PR | 给它 issue 或 PR 编号 |

## 流程

```
本地改代码 → secure-committer 扫描 → 提交 → 推送 → 提 PR
  ├ Continuum 自动扫安全（控制台配置，见下）
  └ code-reviewer 看质量
triage 读评论
  ├ PR 自己的问题 → issue-fixer 在原 PR 追加提交 → Continuum 重扫
  └ 旧代码问题 → 建 issue → issue-fixer 领走 → 新 PR
你点合并
```

## 开发

规则在 `bots/<name>/rules.md`，名字和说明在 `bots/<name>/bot.json`。改完重新生成：

```
<KiroCrew.app>/Contents/Resources/backend-dist/kirocrew-backend-arm64/bin/python3 build.py
```

`build.py` 会用导入器自己的检查读回每个文件，通不过就报错。

## 前置配置

**Continuum PR 扫描**（AWS Security Agent 控制台）：建 Agent Space；Integrations 里连 GitHub（账号需是组织 Owner）；Code review 里打开仓库的 Code review comments；可选打开 Code remediation。PR 评论只支持私有仓库。

**secure-committer 的 AWS 权限**：单独一个角色，只允许上传 `SCAN_BUCKET`、`securityagent:StartCodeReviewJob`、读扫描状态和结果。终端先 `aws sso login --profile <名字>`，不要把 Access Key 写进规则。

**GitHub**：`gh auth login`。triage 只需 issue 和 PR 评论；issue-fixer 只推自己的 `fix/` 分支。

## 共同规矩

- 不推 main，不合并，不 `--force`，不 `--no-verify`。
- issue 去重：正文末行 `<!-- kirobots-fp:<指纹> -->`，建之前先查。
- 正文不贴密钥和大段源码。
