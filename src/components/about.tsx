import { Action, ActionPanel, Detail, Icon } from "@raycast/api";

import { DEVELOPER_NAME, EXTENSION_TITLE, SITE_URL } from "../lib/constants";

export function AboutView() {
  return (
    <Detail
      navigationTitle={`关于 ${EXTENSION_TITLE}`}
      markdown={`# ${EXTENSION_TITLE}

匿名只读浏览 2Libra 公开帖子与评论，不需要登录、OAuth 或 API Key。

本应用由 ${DEVELOPER_NAME} 独立开发运营，与 2Libra 无隶属或合作关系。

2Libra 仅提供接口，不对本应用的可用性、内容与数据处理负责。

内容来自 2Libra 用户，版权归原作者所有。本扩展仅用于用户主动浏览，不做批量抓取、站外镜像或 AI 训练。

当前版本只读取公开帖子、评论与表情映射，不会写入、发帖、评论、点赞或产生金币变动。`}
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
