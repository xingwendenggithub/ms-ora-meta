# OpenAI Codex for Open Source 申请材料

## 一、表单预填内容

| 字段 | 预填内容 | 状态 |
|------|---------|------|
| 姓氏 | Wen（文） | 待填写 |
| 名字 | Dengxing（登星） | 待填写 |
| 电子邮箱 | **[填写你的 ChatGPT 绑定邮箱]** | ⚠️ 须与 ChatGPT 账户一致 |
| GitHub 用户名 | **[填写你的 GitHub 用户名]** | ⚠️ 需公开个人资料 |
| GitHub 仓库 URL | `https://github.com/[username]/ms-ora-meta` | ⚠️ 需先 push 到 GitHub |
| 角色 | 主要维护者 (Primary Maintainer) | ✅ |
| 感兴趣的支持 | API 额度 (API Credits) | ✅ |
| OpenAI 组织 ID | **[登录 platform.openai.com 获取]** | ⚠️ 需登录获取 |

## 二、申请理由（500字符以内）→ 英文填写

> 请在提交前根据实际 stars/downloads 数据更新 `[X]` 占位符

```
ms-ora-meta provides automated Oracle metadata management tools
for Spring Boot + Erupt framework projects. It solves the critical
problem of syncing 8000+ column metadata across 188+ database tables
with Java entity annotations — a manual process that causes UI
rendering failures and broken data dictionaries in production.

The project eliminates human error in metadata maintenance by
comparing Oracle schemas, Java source code, and CSV metadata exports,
then generating precise SQL repair scripts. It also produces Word
design documentation for database schemas automatically.

While tailored for China's vocational education MIS ecosystem,
the pattern it solves — code-to-database metadata synchronization
in annotation-driven frameworks — is universally applicable to
any Spring Boot project using Erupt or similar low-code platforms.

Stars: [X] | Monthly downloads: [X]
```

## 三、API 额度使用计划（500字符以内）→ 英文填写

```
We plan to integrate OpenAI Codex API into the following workflows:

1. **Intelligent SQL generation**: Convert business requirements
   documents written in Chinese into configuration SQL for our
   SYS_CONFIGTABLE_CONFIG system, reducing manual SQL writing by 80%.

2. **Code-to-documentation**: Automatically generate field-level
   metadata descriptions for 188+ tables by analyzing Java Entity
   annotations, code comments, and business logic context.

3. **Natural language query builder**: Enable non-technical
   administrators to query the Oracle database using plain Chinese,
   translating natural language into optimized Oracle SQL.

4. **Test case generation**: Auto-generate comprehensive unit and
   integration tests for Spring Boot 3 services, covering edge
   cases from production data patterns.

Estimated usage: Moderate, primarily during batch processing of
metadata (weekly sync cycles) and on-demand SQL generation.
```

## 四、操作步骤

### Step 1: 创建 GitHub 公开仓库

```bash
cd /Users/wendengxing/xpcCodeWorkSpace/msc3/ms-ora-meta
git init
git add .
git commit -m "feat: initial release of ms-ora-meta"
git remote add origin https://github.com/[你的用户名]/ms-ora-meta.git
git push -u origin main
```

### Step 2: 确保个人资料公开
在 GitHub Settings → Public profile 中检查可见性。

### Step 3: 获取 OpenAI 组织 ID
访问 https://platform.openai.com/settings/organization/general 复制组织 ID。

### Step 4: 提交申请
访问 https://openai.com/zh-Hans-CN/form/codex-for-oss/ 填写并提交。
