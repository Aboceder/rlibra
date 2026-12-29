[English](README.md) | 简体中文

# Rlibra for Alfred

非官方 [2Libra](https://2libra.com) 客户端 **Alfred 5 Workflow**，功能对齐 Raycast 扩展 [Aboceder/rlibra](https://github.com/Aboceder/rlibra)。

纯 Python 标准库实现，只依赖 macOS 自带的 `/usr/bin/python3`、`sips` 和 `osascript`，无需安装任何第三方包。

## 功能

- 匿名浏览：最新帖子、今日热议、近 7 日热议，支持分页加载、刷新与头像预取
- 全站搜索：`rl 关键词`（至少 2 个字符）
- 互动列表：帖子 + 层级评论树（置顶、楼层号、OP / Admin / Guardian 身份标签、已删除、表态汇总、已打赏标记）
- 帖子 / 评论统一 Markdown 详情页：层级引用、@提及、`:emoji:` 本地表情图、内容图预缩放、头像、打赏与表态聚合
- 回复与评论：支持 Markdown、`\n` 字面换行、Markdown 预览；按楼层自动计算 `level`、`parentId`、`replyCommentId`
- 表态：按帖子 / 评论推荐表情，显示金币消耗与作者奖励，强制确认页
- 打赏：100–500 金币；固定金额二次确认；随机金额立即提交并通知实际金额；拦截打赏自己 / 重复打赏
- 通知中心：`rln` 全部通知、`rlu` 未读通知；14 类通知中文标签；支持筛选、关键词搜索、单条 / 全部已读、分页
- 个人信息页：头像、简介（清理自定义标签与模板变量）、社区数据、六维属性（财富 / 经验 / 魅力 / 幸运 / 勤奋 / 技艺）
- 登录：2Libra 官方 OAuth 2.0 Authorization Code + PKCE（loopback `127.0.0.1`，无 client_secret）；令牌 0600 保存在本机 Workflow Data 目录，自动刷新
- 代理兼容：自动读取环境变量与 macOS 系统代理，直连失败时按策略回退
- 幂等与防误触：评论 / 表态 / 打赏带 `Idempotency-Key`；金币操作有确认页与不可撤销说明

## 安装

### 方式一：双击安装包

双击 [`Rlibra.alfredworkflow`](Rlibra.alfredworkflow)，Alfred 会导入名为 **Rlibra** 的 Workflow。

### 方式二：命令行安装到本机 Alfred

```bash
git clone https://github.com/Aboceder/rlibra.git
cd rlibra/alfred
/usr/bin/python3 build.py --install --restart
```

脚本会生成 `workflow/info.plist`、打包 `Rlibra.alfredworkflow`，并把工作流复制到当前激活的 Alfred 偏好设置目录，然后重启 Alfred。默认固定 UUID，重复安装会原地更新。

> 首次使用请确认 Alfred 5 → Preferences → Workflows → Rlibra 已启用；若系统弹出 Python 或自动化权限（控制 Alfred / 浏览器）提示，请允许。

## 快速使用

| 输入 | 作用 |
| --- | --- |
| `rl` | 主菜单：最新 / 今日热议 / 近期热议 / 通知中心 / 未读通知 / 个人信息或登录 / 帮助 / 退出登录 / 打开 2Libra |
| `rl new` | 最新帖子（加载更多… / 刷新列表） |
| `rl hot` | 今日热议 |
| `rl week` | 近 7 日热议 |
| `rl 关键词` 或 `rl search 关键词` | 全站搜索（至少 2 字符，最多 100 字符） |
| `rl interact <short_id>` | 帖子 + 评论互动列表 |
| `rl reply <short_id> <下标> [内容]` | 评论（帖子下标 `-1`）或回复评论（下标来自互动列表） |
| `rl react <short_id> <下标>` | 选择表态表情（帖子下标 `0`，评论为互动列表下标） |
| `rl confirm-react <short_id> <下标> <表情>` | 表态确认页 |
| `rl reward <short_id> <下标> [金额]` | 打赏表单 / 固定金额下一步确认 / 随机金额（100–500） |
| `rl confirm-reward <short_id> <下标> <金额>` | 固定金额打赏确认页 |
| `rl notif [筛选] [关键词]` / `rln ...` | 通知中心（筛选：`all` / `unread` / 通知类型英文名） |
| `rlu [关键词]` | 只看未读通知（对应 Raycast 版未读小组件） |
| `rl emoji [关键词]` | 搜索 2Libra 表情短码并复制 |
| `rl me` / `rl profile` | 查看个人信息 |
| `rl login` / `rl logout` | 登录 / 退出登录 |
| `rl help` | 在 Alfred 文本视图打开完整帮助 |

### 快捷键

- **帖子列表**：`↩` 阅读详情 · `⌘↩` 浏览器打开 · `⌥↩` 互动列表 · `⌃↩` 表态 · `⇧↩` 打赏
- **互动列表 - 帖子项**：`↩` 评论帖子 · `⌘↩` 查看详情 · `⌥↩` 表态 · `⌃↩` 打赏 · `⇧↩` 复制链接
- **互动列表 - 评论项**：`↩` 回复 · `⌥↩` 表态 · `⌃↩` 打赏 · `⌘↩` 复制内容 · `⇧↩` 查看详情
- **通知列表**：`↩` 打开并标为已读 · `⌘↩` 浏览器打开 · `⌥↩` 仅标为已读 · `⌃↩` 复制链接
- **表单**：`Esc` 关闭；再次输入 `rl` 返回主菜单

## 登录流程

1. 输入 `rl login`（或任意需要登录的操作，会先引导登录）。
2. 工作流在后台启动 `login.py`，生成 PKCE `code_verifier` / `code_challenge` 与 `state`，打开系统默认浏览器跳转 2Libra 授权页。
3. 授权后浏览器回调 `http://127.0.0.1:<随机端口>/oauth/callback`，工作流用授权码交换令牌并拉取当前用户。
4. 成功后自动回到登录前的命令（例如已输入的回复内容会保留）；`Esc` 可取消等待。

令牌保存在 `~/Library/Application Support/Alfred/Workflow Data/com.rlibra.alfred/auth.json`（权限 0600），缓存位于 `~/Library/Caches/com.runningwithcrayons.Alfred/Workflow Data/com.rlibra.alfred/`。`rl logout` 会立即清除本机令牌与缓存。

## 金币与互动规则

- 表态消耗（会从金币余额扣除，撤回不退）：特殊表情 `👍` / `❤️` 帖子 45 金币（作者 +24）、评论 35 金币（作者 +16）；其他表情 20 金币（作者无奖励）；给自己的内容表态不产生作者奖励。
- 打赏：单次 100–500 金币；固定金额必须经过确认页；随机金额在提交时用系统安全随机数在 100–500 之间取值并立即提交，成功后通知实际金额；每日上限用户 3,000 金币、应用 20,000 金币；同一内容仅可打赏一次，不能打赏自己的内容。
- 发布评论 / 回复：最多 20,000 字符；`\n` 字面量会转换为换行；回复嵌套按原版规则取 `level = min(depth + 1, 3)`。
- 写操作使用 `Idempotency-Key` 防止重复提交（网络超时重试同一请求不会重复扣费/发评论）。

## 数据与缓存

| 用途 | 路径 |
| --- | --- |
| 登录令牌、状态、错误日志、幂等键 | `~/Library/Application Support/Alfred/Workflow Data/com.rlibra.alfred/` |
| API / 图片 / 表情 / 头像缓存 | `~/Library/Caches/com.runningwithcrayons.Alfred/Workflow Data/com.rlibra.alfred/` |

需要自定义位置或对接测试环境时可用环境变量覆盖：

- `RLIBRA_DATA_DIR`、`RLIBRA_CACHE_DIR`
- `RLIBRA_SITE_URL`、`RLIBRA_API_BASE`、`RLIBRA_OAUTH_AUTHORIZE_URL`、`RLIBRA_OAUTH_TOKEN_URL`
- `RLIBRA_NO_PROXY=1` 强制直连；`HTTPS_PROXY` / `HTTP_PROXY` / `ALL_PROXY` 指定代理
- `RLIBRA_DRY_RUN=1` 不真正打开 / 复制 / 回填，仅写日志（测试用）
- `RLIBRA_NO_BROWSER=1`、`RLIBRA_NO_REFILL=1`（测试 / 调试登录用）

## 开发与测试

```bash
# 重新生成 info.plist 并打包
/usr/bin/python3 build.py

# 运行自动化测试（48 项：纯函数、评论树、CLI 视图、Text View、Actions、OAuth / 刷新、打包）
/usr/bin/python3 tests/test_workflow.py -v

# 重新生成图标（macOS + Swift/AppKit；可选，需要仓库根目录的 assets/icon.png）
/usr/bin/python3 scripts/make_icons.py --force
```

测试完全基于本地 mock 2Libra API，不会访问真实账号或消耗金币。

### 目录结构

```text
alfred/
├── Rlibra.alfredworkflow       # 可双击安装的成品包
├── build.py                    # 生成 info.plist / 打包 / --install / --restart
├── README.md                   # English README
├── README.zh-CN.md             # 中文说明
├── LICENSE
├── scripts/make_icons.py       # 生成 workflow/icon.png 与 icons/*.png（调用 render_icons.swift）
├── scripts/render_icons.swift  # AppKit 图标渲染器
├── tests/test_workflow.py      # 48 项单元 + mock 端到端测试
└── workflow/
    ├── info.plist
    ├── icon.png / icons/
    ├── rlibra.py               # Script Filter 入口（rl / rln / rlu）
    ├── action.py               # 统一 JSON action 分发
    ├── textview.py             # Alfred Text View 数据源
    ├── login.py                # OAuth PKCE loopback 登录
    ├── avatar_worker.py        # 后台头像预取
    └── rlibra_core/            # 业务模块（api / auth / service / views / textviews / text / comments ...）
```

## 致谢与声明

- 功能与交互参考：[Aboceder/rlibra](https://github.com/Aboceder/rlibra)（MIT License）。本项目为独立的 Alfred 实现，与其作者无隶属关系。
- 2Libra 内容与表情版权归 2Libra 及原作者所有；本项目为非官方客户端，使用官方公开 API 与 OAuth 2.0 PKCE。

MIT License，详见 [LICENSE](LICENSE)。