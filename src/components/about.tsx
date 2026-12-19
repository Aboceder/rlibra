import { Action, ActionPanel, Detail, Icon } from "@raycast/api";

import { DEVELOPER_NAME, EXTENSION_TITLE, SITE_URL } from "../lib/constants";

export function AboutView() {
  return (
    <Detail
      navigationTitle={`关于 ${EXTENSION_TITLE}`}
      markdown={`# ${EXTENSION_TITLE}

浏览 2Libra 公开帖子与评论，支持匿名使用，也可选择登录获取账号身份、个性化字段与更高读取配额。

本应用由 ${DEVELOPER_NAME} 独立开发运营，与 2Libra 无隶属或合作关系。

2Libra 仅提供接口，不对本应用的可用性、内容与数据处理负责。

内容来自 2Libra 用户，版权归原作者所有。本扩展仅用于用户主动浏览，不做批量抓取、站外镜像或 AI 训练。

登录使用无服务端的公开客户端 PKCE 流程，不包含 client_secret，令牌由 Raycast 安全存储。申请权限：

- \`profile\`：读取当前登录用户的公开资料，用于展示账号身份。
- \`read\`：携带令牌浏览公开帖子、评论与用户内容，获得更高配额与个性化字段。
- \`interact\`：对帖子和评论进行表情表态。
- \`read:economy\`：读取你的金币余额。
- \`write:economy\`：用于打赏及可能产生金币变动的互动。

表情表态按 2Libra 站内规则计费：普通表情 20 金币；\`👍\` / \`❤️\` 对帖子为 45 金币（作者 +24）、对评论为 35 金币（作者 +16）。每次发送表态前都会明确展示金额并确认。打赏前会显示当前余额和金额，并再次确认。

打赏金额为 100–500 金币，并受每人每日 3000、每应用每日 20000 金币的额度限制。不能打赏自己的内容，也不能重复打赏同一帖子或评论。

已有登录令牌需要退出后重新登录，才能取得新增权限；应用本身也需在 2Libra 获得 \`interact\`、\`read:economy\`、\`write:economy\` 权限。你可以随时在 2Libra 的「授权应用」页面撤销本应用的授权。当前版本不会发帖、评论或自动执行任何金币操作。`}
      actions={
        <ActionPanel>
          <Action.OpenInBrowser
            title="打开 2Libra"
            url={SITE_URL}
            icon={Icon.Globe}
          />
        </ActionPanel>
      }
    />
  );
}
