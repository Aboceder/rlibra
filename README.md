# Rlibra

一个匿名只读的 2Libra Raycast 扩展：浏览最新 / 热门帖子，查看帖子详情和评论，不需要登录、OAuth 或 API Key。

## 功能

- 最新帖子、24 小时热门、7 天热门切换
- 帖子列表分页加载
- 全站帖子搜索（500ms 防抖，匿名限流 5 次/分）
- 帖子详情 Markdown 渲染
- 评论列表、嵌套回复展开与评论详情侧栏
- 作者 PRO 图标、佩戴徽章与 Guardian / Admin / OP 身份标识
- 评论 @ 用户名可点击跳转用户主页，评论头像圆形显示
- 评论分页加载
- 使用 `GET /api/v1/emojis` 映射渲染正文中的 `:code:` 表情短码
- 访问限制帖子展示访问墙，不误用空正文判断
- 打开 2Libra 原文、复制链接、刷新

## 使用的接口

- `GET /api/v1/topics/latest`
- `GET /api/v1/topics/hot`
- `GET /api/v1/search`
- `GET /api/v1/topics/:short_id`
- `GET /api/v1/topics/:short_id/replies`
- `GET /api/v1/emojis`

所有接口均匿名调用。响应按 `{ c, m, d, t }` 信封解析，并严格使用文档中的 `posts`、`short_id`、`node.slug`、`access_guard` 等字段名。

## 合规说明

本应用由 Aboceder 独立开发运营，与 2Libra 无隶属或合作关系。内容来自 2Libra 用户，版权归原作者所有；本扩展仅用于用户主动浏览，不做批量抓取、站外镜像或 AI 训练。

## 开发

```bash
npm install
npm run dev
npm run build
npm run lint
```
