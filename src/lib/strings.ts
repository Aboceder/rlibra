export const UI = {
  locale: "zh-CN",
  common: {
    anonymous: "匿名",
    anonymousUsernames: ["Anonymous", "anonymous", "匿名", "deleted_user"],
    unknown: "未知",
    none: "无",
    untitled: "（无标题）",
    badge: "徽章",
    unknownNode: "未知节点",
    pinned: "置顶",
    comments: "评论",
    views: "浏览",
    image: "[图片]",
    emptyComment: "（空评论）",
    deletedComment: "该评论已删除",
    coins: (amount: number) => `${amount} 金币`,
    retry: "重试",
    refresh: "刷新",
    about: "关于",
    openOn2Libra: "打开 2Libra",
    copyLink: "复制链接",
  },
  format: {
    postTypeNormal: "普通",
    postTypeAnonymous: "匿名",
    postTypeMoment: "动态",
    accessLogin: "需要登录后查看",
    accessLevel: (level: number) => `需要等级 ${level}`,
    accessLevelInsufficient: "等级不足",
    accessAttribute: "当前账号不满足访问条件",
    accessGuardian: "仅守护者可见",
    accessUnavailable: "当前无法查看正文",
    parentDeleted: (author: string) => `${author}：该评论已删除`,
    parentText: (author: string, text: string) => `${author}：${text}`,
  },
  time: {
    justNow: "刚刚",
    secondsAgo: "几秒前",
    yesterday: (time: string) => `昨天 ${time}`,
    minutesAgo: (minutes: number) => `${minutes} 分钟前`,
    hoursAgo: (hours: number) => `${hours} 小时前`,
    daysAgo: (days: number) => `${days} 天前`,
    monthsAgo: (months: number) => `${months} 个月前`,
  },
  browse: {
    feedLatest: "最新",
    feedHot24h: "24 小时热门",
    feedHot7d: "7 天热门",
    loadMoreFailed: "加载更多失败",
    navigationFeed: "2Libra 帖子",
    navigationSearch: "2Libra 搜索",
    searchPlaceholder: "搜索全站帖子（至少 2 个字符）…",
    sortTooltip: "帖子排序",
    queryTooShortTitle: "至少输入 2 个字符",
    queryTooShortDescription: "2Libra 全站搜索要求关键词至少 2 个字符",
    loadingFeed: "正在加载帖子…",
    loadingSearch: "正在搜索帖子…",
    loadFailed: "加载失败",
    noPosts: "暂无帖子",
    noSearchResults: "没有找到相关帖子",
    noPostsDescription: "当前排序下没有可显示的公开帖子",
    noSearchResultsDescription: (query: string) =>
      `没有找到包含“${query}”的公开帖子`,
    loadingMore: "正在加载更多",
    viewDetails: "查看详情",
    loadMore: "加载更多",
    accountSection: "账号",
    signOut: "退出登录",
    waitingForAuthorization: "等待 2Libra 授权…",
    checkingSignIn: "正在检查登录状态…",
    signIn: "登录 2Libra",
  },
  post: {
    attribution: (url: string) =>
      `\n\n---\n\n内容来自 2Libra 用户，版权归原作者所有。原文链接：[在 2Libra 查看](${url})`,
    guardianOnlyHeading: "仅守护者可见",
    accessDenied: "当前访问状态不满足该限制，无法绕过。",
    emptyContent: "_这篇帖子没有正文_",
    emojiLoadFailedTitle: "表情加载失败",
    emojiLoadFailedMessage: "正文中的表情短码将原样显示",
    detailsTitle: "帖子详情",
    targetLabel: (title: string) => `帖子《${title}》`,
    loadFailed: (error: string) => `**加载失败**\n\n${error}`,
    loading: "正在加载帖子详情…",
    metadataAuthor: "作者",
    metadataIdentity: "身份标识",
    metadataNode: "节点",
    metadataTags: "标签",
    metadataPublished: "发布",
    metadataViewsComments: "浏览 / 评论",
    metadataType: "类型",
    metadataAccessRestriction: "访问限制",
    metadataMyReward: "我的打赏",
    tagSeparator: "、",
    rewarded: "已打赏",
    commentsCount: (count: number) => `${count} 条回复`,
    viewsCount: (count: number) => `${count} 次浏览`,
    viewComments: (count?: number) =>
      count && count > 0 ? `查看评论 (${count})` : "查看评论",
    reward: "打赏",
    copyTitle: "复制标题",
  },
  comments: {
    attribution: (url: string) =>
      `内容来自 2Libra 用户，版权归原作者所有。原文链接：[在 2Libra 查看](${url})`,
    deletedBold: "**该评论已删除**",
    emptyMarkdown: "_这条评论没有正文_",
    noneMarkdown: "_暂无评论_",
    pinnedPrefix: "[置顶] ",
    loadFailed: (error: string) => `**评论加载失败**\n\n${error}`,
    refreshFailed: "评论刷新失败",
    navigationTitle: (count?: number) =>
      count && count > 0 ? `评论 (${count})` : "评论",
    loading: "正在加载评论…",
    reactOrReward: "评论表态 / 打赏",
    copyAll: "复制全部评论",
    openPost: "在 2Libra 打开帖子",
  },
  commentInteractions: {
    navigationTitle: "评论表态 / 打赏",
    searchPlaceholder: "搜索评论…",
    empty: "暂无可互动的评论",
    targetLabel: (label: string) => `评论（${label}）`,
    reward: "打赏",
    copyComment: "复制评论",
    rewarded: "已打赏",
    rewardedAmount: (amount: number) => `已打赏 ${amount} 金币`,
  },
  reactions: {
    submenu: "表态…",
    activeTitle: (emoji: string) => `${emoji}（已表态，再次选择将取消）`,
    inactiveTitle: (emoji: string, coins: number, authorReward: number) =>
      `${emoji}（-${coins} 金币${authorReward > 0 ? `，作者 +${authorReward} 金币` : ""}）`,
    activeFallback: (emoji: string) => `${emoji}（已表态）`,
    adding: "正在表态",
    added: (emoji: string) => `已表态 ${emoji}`,
    removed: (emoji: string) => `已取消表态 ${emoji}`,
    failed: "表态失败",
    removeTitle: "取消表态",
    removeMessage: (targetLabel: string, emoji: string) =>
      `确认取消对${targetLabel}的 ${emoji} 表态吗？`,
    removeConfirm: "取消表态",
    removeDismiss: "保留表态",
    addTitle: "确认表态",
    addMessage: (
      targetLabel: string,
      emoji: string,
      coins: number,
      note: string,
    ) =>
      `确认向${targetLabel}发送 ${emoji} 表态吗？\n\n本次将消耗 ${coins} 金币。${note}\n\n金币支出不可撤销。`,
    noteAuthorReward: (amount: number) => `内容作者将获得 ${amount} 金币。`,
    noteSelf: "给自己的内容发送表态不会获得作者收益。",
    noteStandard: "普通表情不会给内容作者带来金币收益。",
    addConfirm: (coins: number) => `消耗 ${coins} 金币`,
    addDismiss: "暂不表态",
  },
  rewards: {
    navigationTitle: "打赏",
    targetLabel: "打赏对象",
    balanceLabel: "当前余额",
    amountLabel: "打赏金额",
    limitsLabel: "限制",
    amountPlaceholder: (min: number, max: number) => `${min}–${max}`,
    amountInfo: "由你填写金额；提交后会再次确认，金币支出不可撤销。",
    limitsDescription: (
      min: number,
      max: number,
      userLimit: number,
      appLimit: number,
    ) =>
      `单次 ${min}–${max} 金币；每人每日 ${userLimit} 金币，当前应用所有用户每日合计 ${appLimit} 金币；达到任一额度后当日不可继续。`,
    confirmButton: "确认打赏",
    refreshBalance: "刷新余额",
    cannotRewardSelf: "不能打赏自己的内容",
    alreadyRewarded: "你已经打赏过这份内容",
    integerError: (min: number, max: number) => `请输入 ${min}–${max} 的整数`,
    rangeError: (min: number, max: number) => `金额范围为 ${min}–${max} 金币`,
    balanceUnavailableTitle: "暂时无法确认余额",
    balanceUnavailableMessage: "请刷新余额后重试",
    insufficientBalanceTitle: "金币余额不足",
    insufficientBalanceMessage: (balance: number) => `当前余额 ${balance} 金币`,
    confirmTitle: "确认打赏",
    confirmMessage: (targetLabel: string, amount: number) =>
      `确认向${targetLabel}打赏 ${amount} 金币吗？\n\n金币支出不可撤销。`,
    confirmAction: (amount: number) => `打赏 ${amount} 金币`,
    cancel: "取消",
    submitting: "正在打赏",
    success: (amount: number) => `已打赏 ${amount} 金币`,
    failed: "打赏失败",
    loadingBalance: "正在读取余额…",
  },
  about: {
    navigationTitle: (extensionTitle: string) => `关于 ${extensionTitle}`,
    markdown: (extensionTitle: string, developerName: string) =>
      `# ${extensionTitle}

浏览 2Libra 公开帖子与评论，支持匿名使用，也可选择登录获取账号身份、个性化字段与更高读取配额。

本应用由 ${developerName} 独立开发运营，与 2Libra 无隶属或合作关系。

本扩展使用 2Libra 提供的开放 API，2Libra 不对本应用的可用性、内容与数据处理负责。

内容由 2Libra 用户创作，版权归原作者所有。本扩展仅用于用户主动浏览，不做批量抓取、站外镜像或 AI 训练。

登录使用无服务端的公开客户端 PKCE 流程，不包含 \`client_secret\`，令牌由 Raycast 安全存储。请求的权限范围：

- \`profile\`：读取当前登录用户的公开资料，用于展示账号身份。
- \`read\`：携带令牌浏览公开帖子、评论与用户内容，获得更高配额与个性化字段。
- \`interact\`：对帖子和评论进行表态。
- \`read:economy\`：读取你的金币余额。
- \`write:economy\`：提交打赏及可能产生金币变动的互动。

表态按 2Libra 站内规则计费：普通表态 20 金币；点赞或爱心表态对帖子为 45 金币（作者 +24）、对评论为 35 金币（作者 +16）。每次发送表态前都会展示金额并确认。打赏前会展示当前余额和金额，并再次确认。

打赏金额为 100 至 500 金币，并受每人每日 3,000、每应用每日 20,000 金币的额度限制。不能打赏自己的内容，也不能重复打赏同一帖子或评论。

已有登录令牌的用户需要退出后重新登录，才能取得新增权限；应用本身也需在 2Libra 获得 \`interact\`、\`read:economy\`、\`write:economy\` 权限。你可以随时在 2Libra 的「授权应用」页面撤销本应用的授权。当前版本不会发帖、评论或自动执行任何金币操作。`,
  },
  auth: {
    expiredMessage: "登录已过期，请重新登录",
    oauthDescription: "连接你的 2Libra 账号",
    missingAccessToken: "2Libra Token 响应缺少 access_token",
    refreshFailed: "刷新登录状态失败，请稍后重试",
    unexpectedUser: "当前用户信息响应格式不符合预期",
    missingProfileScope: "2Libra 授权缺少 profile 权限，请重新登录",
    loginFailed: "登录失败，请稍后重试",
    expiredTitle: "登录已过期",
    expiredToastMessage: "请重新登录 2Libra",
    checkFailedTitle: "检查登录状态失败",
    tryLater: "请稍后重试",
    waitingTitle: "等待 2Libra 授权",
    waitingMessage: "请在浏览器中完成登录",
    loginFailedTitle: "登录失败",
    signedOutTitle: "已退出登录",
    logoutFailedTitle: "退出登录失败",
  },
  oauth: {
    htmlLang: "zh-CN",
    serverStartFailed: "无法启动本地登录回调服务，请检查端口权限后重试",
    serverAddressUnavailable: "无法获取本地登录回调端口",
    stateMismatchTitle: "授权校验失败",
    stateMismatchMessage: "state 不匹配，请返回 Raycast 重新登录。",
    stateMismatchError: "授权校验失败（state 不匹配）",
    authorizationIncompleteTitle: "授权未完成",
    providerReturned: (message: string) => `2Libra 返回：${message}`,
    authorizationFailedTitle: "授权失败",
    missingCodeMessage: "回调中缺少授权码，请返回 Raycast 重试。",
    missingCodeError: "回调中缺少授权码",
    authorizationSuccessTitle: "授权成功",
    authorizationSuccessMessage: "可以关闭此页面并返回 Raycast。",
    callbackFailedMessage: "处理授权回调时出错，请返回 Raycast 重试。",
    callbackFailedError: "授权回调处理失败",
    cancelledError: "登录已取消",
    timeoutError: "授权超时，请重试",
  },
  api: {
    signInRequired: "请先登录 2Libra",
    invalidPostList: "帖子列表响应格式不符合预期",
    invalidSearch: "搜索结果响应格式不符合预期",
    postNotFound: "帖子不存在或不可见",
    commentNotFound: "评论不存在或当前不可见",
    invalidComments: "评论响应格式不符合预期",
    invalidEmojiMap: "表情映射响应格式不符合预期",
    invalidBalance: "金币余额响应格式不符合预期",
    unknown: "发生未知错误",
    insufficientScope: (message: string, scopes: string[]) => {
      const base = message.trim().replace(/[.!?。！？]$/, "");
      const suffix =
        scopes.length > 0 ? `以授权 ${scopes.join("、")}` : "以更新授权";
      return `${base}。请退出登录后重新登录${suffix}。`;
    },
    withDetails: (message: string, details: string[]) =>
      details.length > 0 ? `${message}（${details.join("，")}）` : message,
  },
  envelope: {
    htmlPage: (status: number) =>
      `2Libra 返回了 HTML 页面（HTTP ${status}），请关闭代理或稍后重试`,
    emptyResponse: (status: number) => `服务端返回了空响应（HTTP ${status}）`,
    unreadableResponse: (status: number) =>
      `服务端返回了无法解析的响应（HTTP ${status}）`,
    invalidEnvelope: "响应格式不符合 2Libra API 约定",
    requestFailed: (status: number) => `请求失败（HTTP ${status}）`,
  },
  http: {
    requestCancelled: "请求已取消",
    requestTimedOut: "请求超时",
    responseInterrupted: "响应被中断",
    bothTimedOut: "直连和代理请求均超时，请检查网络后重试",
    timeout: "请求超时，请稍后重试",
    bothFailed: "直连和代理请求均失败，请检查网络或代理设置",
    networkFailed: "网络请求失败，请检查网络连接后重试",
  },
};
