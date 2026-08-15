# Remove People, Restore Background

[简体中文](#简体中文) · [English](#english)

一个保守、可审计的 Codex Skill：在获得授权后移除非主体人物，并把被遮挡区域重建为**合理推断的背景**。  
A conservative, auditable Codex Skill for removing authorized non-subject people and reconstructing a **plausible background** behind them.

> 遮挡物后面的真实像素不可知。本项目不会声称恢复了不可见的历史真相。  
> The true pixels behind an occluder are unknowable. This project never claims to recover hidden historical truth.

## 流程图 / Workflow Diagram

下面的图片通过仓库相对路径直接嵌入 README；克隆、Fork 或发布到 GitHub 后无需修改图片地址。  
The image below is embedded through a repository-relative path; cloning, forking, or publishing the repository requires no image URL changes.

![Remove People, Restore Background bilingual workflow](./docs/images/restoration-workflow-bilingual.png)

[查看原始流程图 PNG](./docs/images/restoration-workflow-bilingual.png) · [查看图片来源记录](./docs/images/restoration-workflow-bilingual.provenance.json)  
[Open the original workflow PNG](./docs/images/restoration-workflow-bilingual.png) · [Read the image provenance record](./docs/images/restoration-workflow-bilingual.provenance.json)

流程图由 OpenAI 图像生成工具制作。PNG 内嵌的 C2PA manifest 声明软件代理为 `gpt-image`、版本 `2.0`；本机构建未独立验证该签名，工具也没有返回请求 ID。  
The diagram was created with OpenAI image tooling. Its embedded C2PA manifest declares software agent `gpt-image`, version `2.0`; this local build did not independently validate the signature, and the tool returned no request ID.

## 简体中文

### 项目简介

这个仓库提供一套图片修复工作流和审计工具，用于：

- 冻结权威原图，只向新路径写入候选结果；
- 明确区分需要移除、必须保护、允许提交、可作为供体和需要重点复核的区域；
- 优先使用可追踪的真实供体像素；
- 在明确授权时记录生成式编辑的模型、请求和文件哈希；
- 对保护区、提交区外像素、alpha、尺寸和图像模式执行硬锁检查；
- 在 100%、200% 和 400% 下复核边界、残影、重复纹理和结构连续性；
- 输出 `FINAL`、`NOT_FINAL` 或拒绝，而不是强行交付一张看似完成的图片。

这不是人物分割模型、修复模型或一键去人引擎。仓库不会自动调用图片生成服务，也不自带模型权重。它负责规划、锁定合成、来源验证、质量门禁和证据打包；候选图必须由用户授权的编辑器或模型路线产生。

### 主要能力

- `target`：允许修改的目标人物或遮挡物。
- `protect`：主体、接触区或任何必须逐像素保持不变的区域。
- `support`：允许提交修改的外边界。
- `donor`：允许取样的真实来源区域。
- `risk`：脚部、阴影、栏杆、地平线等高风险复核区域。
- `commit`：最终实际写入的像素集合。

支持两条明确路线：

1. `exact-donor-copy`：每个已提交的供体像素都要通过 source map 绑定到原图坐标，并逐像素验证。
2. `authorized-generative`：必须得到明确授权并记录 requested/effective model、request ID、prompt、输入哈希和原生输出。本地自填 JSON 无法独立证明服务端模型身份，因此机械状态保持 `NOT_FINAL`，直到提供者证据和高倍率视觉复核得到独立确认。

### 图片处理流程（无障碍文本版）

1. **授权输入**：确认图片权利、可移除对象和不可触碰区域。
2. **检查并冻结**：记录尺寸、模式、alpha、ICC、EXIF 和原图哈希。
3. **规划遮罩**：创建并验证 `target`、`protect`、`support`、`donor`、`risk` 和 `commit`。
4. **检查供体**：评估供体容量、尺度、透视、纹理与空间连续性。
5. **选择可审计路线**：供体充足时走 `exact-donor-copy`；不足时，只有在用户明确授权且能够记录 provenance 时才走 `authorized-generative`，否则拒绝并保存决定证据。
6. **生成多个候选**：两条已授权路线都汇合到候选生成；任何路线都不能绕过硬锁或 QA。
7. **像素硬锁**：只通过无损 PNG 提交；保护区和提交区外必须零变化。
8. **来源与接缝质检**：检查 source map 或生成式 provenance、复用、坐标跳变、边界梯度、颜色与频谱。
9. **100–400% 多倍率复核**：检查残留人物、接缝、尺度岛、重复材料和主体泄漏。
10. **门禁决策**：全部门禁通过才可进入 `FINAL`；否则保持 `NOT_FINAL` 并继续迭代。
11. **打包证据与决定**：`FINAL`、`NOT_FINAL` 和拒绝都必须保存遮罩、来源记录、参数、报告、风险裁切图及决定依据。
12. **合理推断重建**：获准交付的结果是有证据支持的合理推断，并非恢复不可见的真实像素。

### 安装：二选一

Plugin 和 standalone Skill 暴露同一个 Skill 名称，请勿同时安装。

#### 方式一：Plugin Marketplace

将项目发布到 GitHub 并创建 `v0.1.2` 标签后，把下面的 `OWNER/REPOSITORY` 换成真实仓库：

```bash
codex plugin marketplace add OWNER/REPOSITORY --ref v0.1.2
codex plugin add remove-people-restore-background@remove-people-restoration
```

安装后请开启一个新的 Codex 会话。

#### 方式二：Standalone Skill

在 Codex 中执行：

```text
Use $skill-installer to install https://github.com/OWNER/REPOSITORY/tree/v0.1.2/plugins/remove-people-restore-background/skills/remove-people-restore-background
```

高级备用方式：

```bash
CODEX_SYSTEM_SKILLS="${CODEX_HOME:-$HOME/.codex}/skills/.system"
python3 "$CODEX_SYSTEM_SKILLS/skill-installer/scripts/install-skill-from-github.py" \
  --repo OWNER/REPOSITORY \
  --ref v0.1.2 \
  --path plugins/remove-people-restore-background/skills/remove-people-restore-background
```

### 运行依赖

- Python 3.10+
- `Pillow>=10,<13`
- `numpy>=1.26,<3`

从已克隆仓库安装：

```bash
python3 -m pip install -r plugins/remove-people-restore-background/skills/remove-people-restore-background/scripts/requirements.txt
```

只安装了 Plugin 或 Skill 时，也可以显式安装：

```bash
python3 -m pip install "Pillow>=10,<13" "numpy>=1.26,<3"
```

### 快速使用

附上权威原图，清楚说明哪些人物允许移除、主体和接触区域必须如何保护，然后调用：

```text
Use $remove-people-restore-background to remove the authorized non-subject people, preserve the main subject and contact/support zones, reconstruct only a plausible hidden background, and package the QA evidence.
```

建议执行顺序：

1. `inspect_input.py`
2. `validate_masks.py`
3. `plan_adaptive_regions.py`
4. 通过授权路线生成候选和 source map/provenance
5. `compose_locked.py`
6. `qa_candidate.py`
7. 人工完成 100%/200%/400% 视觉复核
8. `package_run.py`

所有公开脚本都支持 `--help`、拒绝覆盖既有输出，并在输入无效或门禁失败时返回非零状态。

### 状态含义

- `FINAL`：硬锁、定量门禁和明确的多倍率人工复核全部通过。
- `NOT_FINAL`：候选可继续研究，但至少一项来源、数值、模型证明或视觉门禁尚未通过。
- `REFUSE`：供体不足、可能伤及主体/接触区、权利不清、保护锁无法证明或指定模型身份无法验证时停止。

数值阈值只是风险信号，不是通用的感知质量保证。人工高倍率复核不能省略。

### 隐私、安全与限制

- 只处理你有权使用的照片、人物移除范围和供体素材。
- 用户照片、研究包、EXIF、输出和本地日志不包含在公开仓库中。
- 打包器默认排除 `input/`，并拒绝符号链接、常见凭据、主机绝对路径和保留清单冲突。
- 凭据扫描是保守筛查，不能证明任意秘密绝对不存在；公开前仍需人工检查。
- Plugin 不包含 MCP server、hook、遥测或网络安装器，也不会自动提供图片生成服务。
- 生成式路线不得用其他模型替代用户指定模型后继续声称使用了指定模型。

### 开发验证与发布

```bash
CODEX_SYSTEM_SKILLS="${CODEX_HOME:-$HOME/.codex}/skills/.system"
SKILL_PATH="plugins/remove-people-restore-background/skills/remove-people-restore-background"
PLUGIN_PATH="plugins/remove-people-restore-background"

python3 "$CODEX_SYSTEM_SKILLS/skill-creator/scripts/quick_validate.py" "$SKILL_PATH"
python3 "$CODEX_SYSTEM_SKILLS/plugin-creator/scripts/validate_plugin.py" "$PLUGIN_PATH"

TEST_ROOT="$(mktemp -d)"
python3 tests/make_synthetic_fixtures.py --output "$TEST_ROOT/fixtures"
python3 tests/run_skill_tests.py \
  --python "$(command -v python3)" \
  --skill "$SKILL_PATH" \
  --fixtures "$TEST_ROOT/fixtures" \
  --output "$TEST_ROOT/results"
```

发布前替换所有 `OWNER/REPOSITORY`，确认 `v0.1.2` 标签存在，并将 Skill ZIP、Plugin ZIP、GitHub 项目 ZIP 与 `SHA256SUMS` 一起作为 Release assets 发布。

## English

### Overview

This repository provides an image-restoration workflow and audit toolkit that:

- freezes the authoritative original and writes candidates only to new paths;
- separates removable targets, protected pixels, commit support, authorized donors, and high-risk review regions;
- prefers traceable real donor pixels;
- records model, request, prompt, and file hashes for explicitly authorized generative edits;
- enforces hard locks on protected pixels, pixels outside commit, alpha, dimensions, and image mode;
- reviews boundaries, residual silhouettes, repetition, and structural continuity at 100%, 200%, and 400%;
- returns `FINAL`, `NOT_FINAL`, or a refusal instead of forcing a plausible-looking image through the gates.

This is not a person-segmentation model, an inpainting model, or a one-click removal engine. It does not automatically call an image-generation service and ships no model weights. It provides planning, locked composition, source verification, QA gates, and evidence packaging; candidates must come from an editor or model route authorized by the user.

### Key capabilities

- `target`: the authorized person or occluder to change.
- `protect`: the main subject, contact zone, or any pixels that must remain exact.
- `support`: the outer boundary inside which a commit is allowed.
- `donor`: authentic source pixels authorized for sampling.
- `risk`: feet, shadows, railings, horizons, and other areas requiring elevated review.
- `commit`: the exact pixels written into the final candidate.

Two explicit routes are supported:

1. `exact-donor-copy`: every donor-based changed committed pixel must be bound to an original-image coordinate through a source map and checked pixel by pixel.
2. `authorized-generative`: requires explicit authorization and records requested/effective model, request ID, prompt, input hashes, and native output. A self-authored local JSON cannot independently prove provider identity, so the mechanical result remains `NOT_FINAL` until provider evidence and high-magnification review are independently confirmed.

### How the image workflow operates (accessible text version)

1. **Authorize input**: confirm image rights, removable objects, and untouched regions.
2. **Inspect and freeze**: record dimensions, mode, alpha, ICC, EXIF, and original hash.
3. **Plan masks**: build and validate `target`, `protect`, `support`, `donor`, `risk`, and `commit`.
4. **Check donors**: evaluate capacity, scale, perspective, texture, and spatial continuity.
5. **Choose an auditable route**: use `exact-donor-copy` when donors are adequate; when they are not, use `authorized-generative` only with explicit user authorization and recordable provenance, otherwise refuse and preserve the decision evidence.
6. **Build multiple candidates**: both authorized routes converge on candidate generation; neither route may bypass hard locks or QA.
7. **Apply hard pixel locks**: commit through lossless PNG; protected and outside-commit pixels must have zero change.
8. **Run source and seam QA**: inspect source maps or generative provenance, reuse, coordinate jumps, boundary gradients, color, and spectrum.
9. **Review at 100–400%**: check residual people, seams, scale islands, repeated material, and subject leakage.
10. **Decide at the gates**: enter `FINAL` only when every gate passes; otherwise preserve `NOT_FINAL` and iterate.
11. **Package evidence and the decision**: `FINAL`, `NOT_FINAL`, and refusal must all retain masks, source records, parameters, reports, risk crops, and decision rationale.
12. **Deliver a plausible reconstruction**: any approved result is evidence-backed inference, not recovered hidden pixels.

### Installation — choose one

The plugin and standalone routes expose the same Skill name. Do not install both.

#### Option 1: Plugin Marketplace

After publishing this repository and creating the `v0.1.2` tag, replace `OWNER/REPOSITORY` below:

```bash
codex plugin marketplace add OWNER/REPOSITORY --ref v0.1.2
codex plugin add remove-people-restore-background@remove-people-restoration
```

Start a new Codex session after installation.

#### Option 2: Standalone Skill

Ask Codex:

```text
Use $skill-installer to install https://github.com/OWNER/REPOSITORY/tree/v0.1.2/plugins/remove-people-restore-background/skills/remove-people-restore-background
```

Advanced fallback:

```bash
CODEX_SYSTEM_SKILLS="${CODEX_HOME:-$HOME/.codex}/skills/.system"
python3 "$CODEX_SYSTEM_SKILLS/skill-installer/scripts/install-skill-from-github.py" \
  --repo OWNER/REPOSITORY \
  --ref v0.1.2 \
  --path plugins/remove-people-restore-background/skills/remove-people-restore-background
```

### Requirements

- Python 3.10+
- `Pillow>=10,<13`
- `numpy>=1.26,<3`

From a cloned repository:

```bash
python3 -m pip install -r plugins/remove-people-restore-background/skills/remove-people-restore-background/scripts/requirements.txt
```

If only the plugin or Skill was installed, install the runtime dependencies explicitly:

```bash
python3 -m pip install "Pillow>=10,<13" "numpy>=1.26,<3"
```

### Quick start

Attach the authoritative image and state exactly which people may be removed and what subject/contact regions must remain untouched. Then invoke:

```text
Use $remove-people-restore-background to remove the authorized non-subject people, preserve the main subject and contact/support zones, reconstruct only a plausible hidden background, and package the QA evidence.
```

Recommended sequence:

1. `inspect_input.py`
2. `validate_masks.py`
3. `plan_adaptive_regions.py`
4. Create candidates plus source map/provenance through an authorized route
5. `compose_locked.py`
6. `qa_candidate.py`
7. Complete explicit 100%/200%/400% visual review
8. `package_run.py`

Every public script supports `--help`, refuses to overwrite an existing output, and returns a nonzero status for invalid input or failed gates.

### Status meanings

- `FINAL`: hard locks, quantitative gates, and explicit high-magnification visual review all pass.
- `NOT_FINAL`: the candidate may continue as research, but at least one source, numeric, model-proof, or visual gate remains open.
- `REFUSE`: stop when donor capacity is inadequate, the subject/contact zone may be damaged, rights are unclear, hard locks cannot be proven, or a required model identity is unavailable.

Numeric thresholds are risk signals, not universal perceptual guarantees. High-magnification human review is mandatory.

### Privacy, security, and limitations

- Process only photographs, removal scopes, and donor material you are authorized to use.
- User photographs, research handoffs, EXIF, outputs, and local logs are not included in this public repository.
- The packager excludes `input/` by default and rejects symbolic links, common credential indicators, host-absolute paths, and reserved manifest collisions.
- Credential screening is conservative, not proof that arbitrary secrets are absent. Review every package before sharing it.
- The plugin contains no MCP server, hook, telemetry, or network installer, and it does not automatically provide an image-generation service.
- Never substitute a different model for a user-required model and continue claiming the requested model was used.

### Development validation and release

```bash
CODEX_SYSTEM_SKILLS="${CODEX_HOME:-$HOME/.codex}/skills/.system"
SKILL_PATH="plugins/remove-people-restore-background/skills/remove-people-restore-background"
PLUGIN_PATH="plugins/remove-people-restore-background"

python3 "$CODEX_SYSTEM_SKILLS/skill-creator/scripts/quick_validate.py" "$SKILL_PATH"
python3 "$CODEX_SYSTEM_SKILLS/plugin-creator/scripts/validate_plugin.py" "$PLUGIN_PATH"

TEST_ROOT="$(mktemp -d)"
python3 tests/make_synthetic_fixtures.py --output "$TEST_ROOT/fixtures"
python3 tests/run_skill_tests.py \
  --python "$(command -v python3)" \
  --skill "$SKILL_PATH" \
  --fixtures "$TEST_ROOT/fixtures" \
  --output "$TEST_ROOT/results"
```

Before publishing, replace every `OWNER/REPOSITORY` placeholder, verify that the `v0.1.2` tag exists, and attach the Skill ZIP, plugin ZIP, GitHub project ZIP, and `SHA256SUMS` to the release.

Licensed under Apache-2.0. See [LICENSE](LICENSE).
