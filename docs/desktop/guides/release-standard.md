# 桌面端发版规范

本规范适用于 OpenWorker 桌面端（`surfaces/gui`）的正式发布。当前发布范围是
**Windows x64 与 macOS（Apple Silicon / Intel）**，Linux 不进入桌面端发版流水线。

核心原则：**推送版本标签即发布**。构建、签名、生成更新清单和创建 GitHub Release
全部由 `.github/workflows/release.yml` 完成，不手工上传附件，不手工创建 Release。

每次 Release 只允许包含以下 9 个附件，不得上传 MSI、CLI 压缩包或重复的版本化
安装包：

```text
OpenWorker-macos-arm64.dmg
OpenWorker-macos-arm64.app.tar.gz
OpenWorker-macos-arm64.app.tar.gz.sig
OpenWorker-macos-x64.dmg
OpenWorker-macos-x64.app.tar.gz
OpenWorker-macos-x64.app.tar.gz.sig
OpenWorker-windows-setup.exe
OpenWorker-windows-setup.exe.sig
latest.json
```

## 1. 版本与标签

- 版本号使用 `MAJOR.MINOR.PATCH`，标签使用 `vX.Y.Z`。
- 发布前必须同时修改以下两处，且值完全一致：
  - `surfaces/gui/src-tauri/tauri.conf.json` 的 `version`
  - `pyproject.toml` 的 `project.version`
- 已发布标签不可移动、不可复用。发现问题时发布更高的补丁版本，例如
  `v0.3.6` 有问题就发 `v0.3.7`。
- 同版本号不会触发已安装客户端的更新，因此修复发布必须递增 `PATCH`。

## 2. 发布前检查

1. 工作区干净，`master` 已包含全部改动：

```bash
git status --short
git pull --ff-only origin master
```

2. 本地测试通过：

```bash
.venv/bin/pytest -q
npm test --prefix surfaces/gui
```

3. 工作流语法通过：

```bash
actionlint .github/workflows/release.yml
```

4. 仓库 Secrets 存在（只检查名称，不读取值）：

```bash
gh secret list -R wxsimon2022/metaontic-commerce
```

更新签名至少需要 `TAURI_SIGNING_PRIVATE_KEY` 和
`TAURI_SIGNING_PRIVATE_KEY_PASSWORD`。Apple 签名与公证密钥可选；缺失时 macOS
产物为未签名包，首次安装需右键打开或执行 `xattr -cr`。

## 3. 标准发布流程

```bash
# 1. 版本号已在两个文件中同步为 X.Y.Z
git add surfaces/gui/src-tauri/tauri.conf.json pyproject.toml
git commit -m "release: vX.Y.Z"
git push origin master

# 2. 等 master 推送完成后再打标签
git tag vX.Y.Z
git push origin vX.Y.Z

# 3. 跟踪流水线
gh run watch --repo wxsimon2022/metaontic-commerce
```

标签推送后，流水线自动执行：

- 构建 macOS ARM、macOS Intel、Windows 安装包；
- 生成并签名 Tauri 在线更新产物；
- 生成 `latest.json` 更新清单；
- 创建并发布非草稿 GitHub Release（`draft: false`）。

## 4. 发布后验收

以下项目全部通过才算发版完成：

```bash
gh release view vX.Y.Z -R wxsimon2022/metaontic-commerce
curl -fsSL https://github.com/wxsimon2022/metaontic-commerce/releases/latest/download/latest.json
```

检查清单：

- Release 的 `isDraft` 为 `false`，`isPrerelease` 为 `false`。
- 包含 macOS `.dmg`、`OpenWorker-macos-*.app.tar.gz` 与 `.sig`。
- 包含 `OpenWorker-windows-setup.exe` 与 `.sig`。
- 包含 `latest.json`。
- `latest.json` 的 `version` 与标签一致。
- `darwin-aarch64`、`darwin-x86_64`、`windows-x86_64` 三个平台均有非空
  `signature`，且 URL 使用当前标签的版本化下载地址。
- 用上一版本安装包实测：能发现更新、后台下载、重启后进入新版本，会话与
  sidecar 正常。

如果 `releases/latest/download` 或附件直链返回 503/504，先通过 GitHub API
确认附件的 `state` 为 `uploaded`。这通常是 GitHub 下载 CDN 的瞬时故障，不要
立即重发版本；等待数分钟后重试。只有附件确实缺失或损坏时才重新发版。

## 5. 发布说明

- Release notes 面向用户，只写用户可感知的新增、优化和修复。
- 不写内部重构、CI 调整、依赖升级等无用户感知内容。
- 保持简短，通常 1 到 3 句话；避免把多个版本的内容混在一起。
- 不包含密钥、内网地址、账号信息或调试日志。
- 发布前创建 `docs/desktop/releases/vX.Y.Z.md`；流水线会按标签名读取该文件作为
  GitHub Release 正文，文件缺失时发布失败。

## 6. 回滚与故障处理

- 不回滚或重写已发布标签；发布更高补丁版本修复。
- 紧急情况下可把有问题的 Release 标记为 prerelease 或删除，但必须尽快发布
  修复版本，确保 `releases/latest` 指向可用版本。
- 版本号不一致导致流水线失败时，统一两个版本文件后重新打新标签。
- 更新签名缺失时，检查两个签名 Secret；不要用未签名产物冒充可自动更新版本。
- 新仓库或工作流刚加入时，如果标签没有触发 Release，先确认默认分支包含
  `release.yml`，再删除并重新推送同一个标签。

## 7. 发版记录

每次发布至少保留以下信息：

- 版本号与标签；
- GitHub Release 链接；
- 流水线运行链接；
- 发布负责人；
- 是否完成上一版本在线更新实测；
- 已知问题与回滚版本。
