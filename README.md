# Rlibra

一个浏览 2Libra 的 Raycast 扩展：支持匿名浏览最新 / 热门帖子、搜索、帖子详情与层级评论，也可选择登录 2Libra 获取账号身份和个性化读取体验。

## 功能

- 最新帖子、24 小时热门、7 天热门切换
- 帖子列表分页加载
- 全站帖子搜索（500ms 防抖；匿名限流 5 次/分，登录后 20 次/分）
- 帖子详情 Markdown 渲染
- 评论列表、嵌套回复展开与评论详情侧栏
- 作者 PRO 图标、佩戴徽章与 Guardian / Admin / OP 身份标识
- 评论 @ 用户名可点击跳转用户主页，评论头像圆形显示
- 评论分页加载
- 使用 `GET /api/v1/emojis` 映射渲染正文中的 `:code:` 表情短码
- 访问限制帖子展示访问墙，不误用空正文判断
- 可选 2Libra 账号登录：公开客户端 + PKCE、无服务端、无 `client_secret`
- 登录后调用 `GET /api/v1/me` 校验令牌并展示当前账号
- 自动刷新与单飞刷新，持久化轮换后的 `refresh_token`
- 登录后可对帖子与评论进行表情表态（toggle）：发送前明确展示并确认金币消耗
- 登录后可打赏帖子与评论：先展示余额，再确认金额，支出不可撤销
- 打开 2Libra 原文、复制链接、刷新

## 使用的接口

- `GET /api/v1/topics/latest`
- `GET /api/v1/topics/hot`
- `GET /api/v1/search`
- `GET /api/v1/topics/:short_id`
- `GET /api/v1/topics/:short_id/replies`
- `GET /api/v1/emojis`
- `POST /api/oauth/token`（登录、刷新）
- `GET /api/v1/me`（登录后连通性验证）
- `POST /api/v1/topics/:short_id/reaction`
- `POST /api/v1/replies/:id/reaction`
- `GET /api/v1/me/coins/balance`
- `POST /api/v1/rewards`

未登录时所有读取端点均匿名调用；登录后读取端点会携带 Bearer Token 以获得个性化字段与更高配额。所有响应按 `{ c, m, d, t }` 信封解析，并严格使用文档中的 `posts`、`short_id`、`node.slug`、`access_guard` 等字段名。

## OAuth 登录

- 客户端形态：无服务端公开客户端，仅使用 `client_id` + `code_verifier`，不包含 `client_secret`。
- 回调地址：`http://127.0.0.1:17654/oauth/callback`；端口被占用时按 2Libra 回环 URI 规则回退到本机临时端口，授权与换 Token 始终使用同一个 `redirect_uri`。
- 请求 scope：`profile read interact read:economy write:economy`。
- 授权码与刷新响应都从 `{ c, m, d, t }` 的 `d` 中读取；不依赖 top-level `access_token`。
- 令牌由 Raycast `OAuth.PKCEClient` 安全存储，不写入源码、日志或明文文件。
- 并发刷新使用 single-flight；每次刷新后用响应中的新值覆盖 `refresh_token`。刷新返回 400/401 时清除本地令牌并要求重新登录。
- 已有登录令牌需退出后重新登录，才能取得新增的互动和打赏权限。
- 表态计费按 2Libra 官方帮助中心当前规则展示：普通表情 20 金币；`👍` / `❤️` 对帖子为 45 金币（作者 +24）、对评论为 35 金币（作者 +16）。公开 API 文档未提供报价端点，平台调价时需同步更新 `src/lib/reactions.ts`。
- 打赏金额为 100–500 金币，最终以服务端校验为准，界面会保留并展示服务端错误文案。每条内容仅允许当前用户打赏一次，且不能打赏自己的内容。
- 打赏请求涉及同一 `Idempotency-Key` 的幂等重试；刷新令牌或 `409 idempotency_in_progress` 重试时复用同一请求体与 Key，只有确认成功或收到明确 4xx 失败时才清除待重试 Key。

### 验证 refresh 轮换

1. 在 Raycast 中点击「登录 2Libra」并完成浏览器授权，确认操作面板显示 `@username`。
2. 等待 access token 自然过期（3600 秒），或在仅本地测试构建中把 `expiresIn` 临时改为几秒后等待过期，再触发一次帖子刷新。
3. 确认触发一次 `POST /api/oauth/token`（`grant_type=refresh_token`）后，`GET /api/v1/me` 或帖子请求成功。
4. 在受控调试环境中只比较新旧 `refresh_token` 是否不同、`updatedAt` 是否更新，并确认重启扩展后仍可访问；不要输出令牌值或写入日志。

## 合规说明

本应用由 Aboceder 独立开发运营，与 2Libra 无隶属或合作关系。内容来自 2Libra 用户，版权归原作者所有；本扩展仅用于用户主动浏览，不做批量抓取、站外镜像或 AI 训练。

## 开发

```bash
pnpm install
pnpm run dev
pnpm run build
pnpm run lint
```
