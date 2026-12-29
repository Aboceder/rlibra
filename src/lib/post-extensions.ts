import { environment } from "@raycast/api";

import type {
  BetOption,
  Emoji,
  LotteryWinner,
  PostBet,
  PostCollection,
  PostCollectionLink,
  PostDetail,
  PostExtra,
  PostRewardPool,
  PostScore,
  PostScript,
  PostVote,
  RedeemCode,
  VoteOption,
} from "./api";
import {
  escapeHtml,
  formatDateTime,
  formatRelativeTime,
  measureTextWidth,
  renderCapsulePill,
  renderMarkdown,
} from "./format";
import { UI } from "./strings";

const MAX_REDEEM_CODES = 10;
const MAX_LOTTERY_WINNERS = 20;
const MAX_POSTSCRIPTS = 10;
const META_SEPARATOR = " · ";

type PillTone = "neutral" | "green" | "gold" | "red";

interface PillColors {
  background: string;
  text: string;
}

const PILL_COLORS: Record<PillTone, { light: PillColors; dark: PillColors }> = {
  neutral: {
    light: { background: "#ECECF2", text: "#55555F" },
    dark: { background: "#3B3B42", text: "#E2E2EA" },
  },
  green: {
    light: { background: "#EAFBF4", text: "#006B4A" },
    dark: { background: "#123B32", text: "#00D290" },
  },
  gold: {
    light: { background: "#FFF4D6", text: "#9A6700" },
    dark: { background: "#3B2F1A", text: "#FFD166" },
  },
  red: {
    light: { background: "#FDECEC", text: "#B42318" },
    dark: { background: "#3B1F20", text: "#FF8A8A" },
  },
};

function isFiniteNumber(value: unknown): value is number {
  return typeof value === "number" && Number.isFinite(value);
}

function nonNegativeNumber(value: unknown): number | undefined {
  return isFiniteNumber(value) && value >= 0 ? value : undefined;
}

function trimmed(value: unknown): string {
  return typeof value === "string" ? value.trim() : "";
}

function collapseWhitespace(value: string): string {
  return value.replace(/\s+/g, " ").trim();
}

function joinSections(sections: Array<string | undefined>): string {
  return sections
    .filter((section): section is string => Boolean(section))
    .join("\n\n");
}

function joinMeta(parts: Array<string | undefined>): string {
  return parts
    .filter((part): part is string => Boolean(part))
    .join(META_SEPARATOR);
}

function renderStatusPill(label: string, tone: PillTone): string {
  const colors =
    PILL_COLORS[tone][environment.appearance === "dark" ? "dark" : "light"];
  return renderCapsulePill(label, {
    backgroundColor: colors.background,
    textColor: colors.text,
    title: label,
  });
}

function renderBlockHeader(
  label: string,
  title?: string,
  pill?: { label: string; tone: PillTone },
): string {
  const heading = title
    ? `${label}${META_SEPARATOR}${collapseWhitespace(title)}`
    : label;
  return `**${heading}**${pill ? ` ${renderStatusPill(pill.label, pill.tone)}` : ""}`;
}

function orderByIndex<T extends { order?: number }>(
  items: T[] | undefined,
): T[] {
  return (Array.isArray(items) ? items : [])
    .map((item, index) => ({ item, index }))
    .filter(({ item }) => Boolean(item))
    .sort((left, right) => {
      const leftOrder = isFiniteNumber(left.item.order)
        ? left.item.order
        : left.index;
      const rightOrder = isFiniteNumber(right.item.order)
        ? right.item.order
        : right.index;
      return leftOrder === rightOrder
        ? left.index - right.index
        : leftOrder - rightOrder;
    })
    .map(({ item }) => item);
}

const SVG_TEXT_TOKEN_PATTERN =
  /\s+|[\u2E80-\u9FFF\uF900-\uFAFF\uFF00-\uFFEF]|[^\s\u2E80-\u9FFF\uF900-\uFAFF\uFF00-\uFFEF]+/g;

function wrapSvgText(
  text: string,
  fontSize: number,
  maxWidth: number,
): string[] {
  const lines: string[] = [];

  for (const paragraph of text.split(/\r?\n/)) {
    const normalized = paragraph.replace(/\s+/g, " ").trim();
    if (!normalized) continue;

    const tokens = normalized.match(SVG_TEXT_TOKEN_PATTERN) ?? [normalized];
    let line = "";

    for (const token of tokens) {
      const candidate = line + token;
      if (measureTextWidth(candidate, fontSize) <= maxWidth) {
        line = candidate;
        continue;
      }

      if (line.trim()) {
        lines.push(line.trimEnd());
        line = "";
      }

      if (measureTextWidth(token, fontSize) <= maxWidth) {
        line = token.trimStart();
        continue;
      }

      for (const character of Array.from(token)) {
        const next = line + character;
        if (line && measureTextWidth(next, fontSize) > maxWidth) {
          lines.push(line);
          line = character;
        } else {
          line = next;
        }
      }
    }

    if (line.trim()) lines.push(line.trimEnd());
  }

  return lines;
}

function truncateSvgText(
  text: string,
  fontSize: number,
  maxWidth: number,
): string {
  const normalized = collapseWhitespace(text);
  if (measureTextWidth(normalized, fontSize) <= maxWidth) return normalized;

  let result = "";
  for (const character of Array.from(normalized)) {
    if (measureTextWidth(`${result}${character}…`, fontSize) > maxWidth) break;
    result += character;
  }
  return result ? `${result}…` : "…";
}

const REDEEM_AVATAR_COLORS = [
  "#D97706",
  "#DB2777",
  "#7C3AED",
  "#0891B2",
  "#059669",
  "#DC2626",
  "#2563EB",
  "#4F46E5",
];

function redeemAvatarColor(username: string): string {
  let hash = 0;
  for (const character of Array.from(username)) {
    hash = (hash * 31 + (character.codePointAt(0) ?? 0)) >>> 0;
  }
  return REDEEM_AVATAR_COLORS[hash % REDEEM_AVATAR_COLORS.length];
}

function scoreValueLabel(value: number): string {
  return Number.isInteger(value)
    ? String(value)
    : value.toFixed(1).replace(/\.0$/, "");
}

function renderReviewCard(score: PostScore): string {
  const category = trimmed(score.category);
  const target = trimmed(score.target_name);
  const value = nonNegativeNumber(score.score);
  const comment = trimmed(score.comment);
  if (!category && !target && value === undefined && !comment) return "";

  const isDark = environment.appearance === "dark";
  const textColor = isDark ? "#FFFFFF" : "#000000";
  const badgeFill = "#F3FA9A";
  const badgeText = "#1C1C1E";
  const title = target || category;
  const scoreLabel = value !== undefined ? scoreValueLabel(value) : "";
  const viewWidth = 720;
  const paddingX = 20;
  const paddingY = 14;
  const badgeWidth = 40;
  const badgeHeight = 48;
  const badgeGap = 16;
  const hasBadge = value !== undefined;
  const textX = paddingX + (hasBadge ? badgeWidth + badgeGap : 0);
  const textMaxWidth = viewWidth - textX - paddingX;
  const titleFontSize = 18;
  const titleLineHeight = 23;
  const commentFontSize = 14;
  const commentLineHeight = 20;
  const titleGap = 5;
  const titleLines = title
    ? wrapSvgText(title, titleFontSize, textMaxWidth)
    : [];
  const commentLines = comment
    ? wrapSvgText(comment, commentFontSize, textMaxWidth)
    : [];
  const textHeight =
    titleLines.length * titleLineHeight +
    (titleLines.length > 0 && commentLines.length > 0 ? titleGap : 0) +
    commentLines.length * commentLineHeight;
  const cardHeight = Math.max(
    paddingY * 2 + badgeHeight,
    paddingY * 2 + textHeight,
    84,
  );
  const intrinsicWidth = 4096;
  const intrinsicHeight = Math.round((intrinsicWidth * cardHeight) / viewWidth);
  const textTop = (cardHeight - textHeight) / 2;
  const fontFamily =
    "-apple-system,BlinkMacSystemFont,'PingFang SC','Microsoft YaHei',sans-serif";

  const titleTexts = titleLines
    .map((line, index) => {
      const y = textTop + titleFontSize + index * titleLineHeight;
      return `<text x="${textX}" y="${y.toFixed(1)}" font-family="${fontFamily}" font-size="${titleFontSize}" font-weight="600" fill="${textColor}">${escapeHtml(line)}</text>`;
    })
    .join("");

  const commentTop =
    textTop +
    titleLines.length * titleLineHeight +
    (titleLines.length > 0 ? titleGap : 0);
  const commentTexts = commentLines
    .map((line, index) => {
      const y = commentTop + commentFontSize + index * commentLineHeight;
      return `<text x="${textX}" y="${y.toFixed(1)}" font-family="${fontFamily}" font-size="${commentFontSize}" fill="${textColor}" fill-opacity="${isDark ? 0.7 : 0.68}">${escapeHtml(line)}</text>`;
    })
    .join("");

  let badge = "";
  if (hasBadge) {
    const centerX = paddingX + badgeWidth / 2;
    const centerY = cardHeight / 2;
    const halfWidth = badgeWidth / 2 - 3;
    const halfHeight = badgeHeight / 2 - 3;
    const upperY = halfHeight * 0.52;
    const points = [
      `${centerX},${centerY - halfHeight}`,
      `${centerX + halfWidth},${centerY - upperY}`,
      `${centerX + halfWidth},${centerY + upperY}`,
      `${centerX},${centerY + halfHeight}`,
      `${centerX - halfWidth},${centerY + upperY}`,
      `${centerX - halfWidth},${centerY - upperY}`,
    ].join(" ");
    const fontSize =
      scoreLabel.length >= 4 ? 16 : scoreLabel.length === 3 ? 19 : 24;
    badge = `<polygon points="${points}" fill="${badgeFill}" stroke="${badgeFill}" stroke-width="6" stroke-linejoin="round"/>`;
    badge += `<text x="${centerX}" y="${(centerY + fontSize * 0.35).toFixed(1)}" text-anchor="middle" font-family="${fontFamily}" font-size="${fontSize}" font-weight="700" fill="${badgeText}">${escapeHtml(scoreLabel)}</text>`;
  }

  const alt = joinMeta([
    UI.postExtensions.review,
    category || undefined,
    title || undefined,
    value !== undefined ? UI.postExtensions.reviewScore(value) : undefined,
    comment ? collapseWhitespace(comment) : undefined,
  ]);
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="${intrinsicWidth}" height="${intrinsicHeight}" viewBox="0 0 ${viewWidth} ${cardHeight}">
    <rect x="0.5" y="0.5" width="${viewWidth - 1}" height="${cardHeight - 1}" rx="12" fill="${textColor}" fill-opacity="${isDark ? 0.07 : 0.045}" stroke="${textColor}" stroke-opacity="${isDark ? 0.14 : 0.1}" stroke-width="1"/>
    ${badge}
    ${titleTexts}
    ${commentTexts}
  </svg>`;
  const source = `data:image/svg+xml;base64,${Buffer.from(svg).toString("base64")}`;
  return `<img src="${source}" alt="${escapeHtml(alt)}" title="${escapeHtml(alt)}" />`;
}

export function buildPostScoreMarkdown(post: PostDetail): string {
  const score = post.score;
  if (!score) return "";

  return renderReviewCard(score);
}

function voteTypeLabel(vote: PostVote): string | undefined {
  if (vote.type === "pk") return UI.postExtensions.voteSingle;
  if (vote.type === "multiple") {
    const maxChoices = nonNegativeNumber(vote.max_choices);
    return maxChoices && maxChoices > 0
      ? UI.postExtensions.voteMultipleLimit(maxChoices)
      : UI.postExtensions.voteMultiple;
  }
  return undefined;
}

function renderVoteCard(vote: PostVote): string {
  const title = trimmed(vote.title);
  const options = orderByIndex<VoteOption>(vote.options).filter((option) =>
    Boolean(trimmed(option.text)),
  );
  if (!title && options.length === 0) return "";

  const isDark = environment.appearance === "dark";
  const textColor = isDark ? "#FFFFFF" : "#000000";
  const accentColor = isDark ? "#E879F9" : "#6366F1";
  const showResults =
    vote.result_visible === true || vote.voting_finished === true;
  const maxChoices = nonNegativeNumber(vote.max_choices);
  const totalVotes = showResults
    ? options.reduce(
        (sum, option) =>
          sum +
          (isFiniteNumber(option.vote_count) && option.vote_count > 0
            ? option.vote_count
            : 0),
        0,
      )
    : 0;
  const viewWidth = 720;
  const fontFamily =
    "-apple-system,BlinkMacSystemFont,'PingFang SC','Microsoft YaHei',sans-serif";
  const optionFontSize = 14;
  const optionLineHeight = 18;
  const rowPaddingX = 12;
  const rowPaddingY = 8;
  const rowGap = 8;
  const countReserve = showResults ? 44 : 0;
  const optionMaxWidth =
    viewWidth - rowPaddingX * 2 - countReserve - (showResults ? 8 : 0);
  const headerLabel = showResults
    ? UI.postExtensions.voteResults
    : UI.postExtensions.vote;
  const headerFontSize = 15;
  const dividerX = Math.ceil(
    measureTextWidth(headerLabel, headerFontSize) + 12,
  );
  const contentTop = 34;
  const titleLines = title ? wrapSvgText(title, 14, viewWidth) : [];
  const titleHeight = titleLines.length * 20;
  const rowsTop = contentTop + (titleLines.length > 0 ? titleHeight + 8 : 0);
  const rows = options.map((option) => {
    const text = trimmed(option.text);
    const lines = wrapSvgText(text, optionFontSize, optionMaxWidth);
    const count =
      isFiniteNumber(option.vote_count) && option.vote_count > 0
        ? option.vote_count
        : 0;
    const percent = totalVotes > 0 ? count / totalVotes : 0;
    const height = Math.max(
      36,
      lines.length * optionLineHeight + rowPaddingY * 2,
    );
    return { lines, count, percent, height };
  });
  let rowY = rowsTop;
  const rowMarkup = rows
    .map((row, index) => {
      const top = rowY;
      rowY += row.height + rowGap;
      const clipId = `vote-row-${index}`;
      const fillWidth = showResults ? viewWidth * row.percent : 0;
      const textTop =
        top +
        (row.height - row.lines.length * optionLineHeight) / 2 +
        optionFontSize;
      const optionTexts = row.lines
        .map(
          (line, lineIndex) =>
            `<text x="${rowPaddingX}" y="${(textTop + lineIndex * optionLineHeight).toFixed(1)}" font-family="${fontFamily}" font-size="${optionFontSize}" fill="${textColor}" fill-opacity="0.8">${escapeHtml(line)}</text>`,
        )
        .join("");
      const countText = showResults
        ? `<text x="${viewWidth - rowPaddingX}" y="${(top + row.height / 2 + 5).toFixed(1)}" text-anchor="end" font-family="${fontFamily}" font-size="${optionFontSize}" fill="${textColor}" fill-opacity="0.8">${row.count}</text>`
        : "";
      return `<defs><clipPath id="${clipId}"><rect x="0" y="${top}" width="${viewWidth}" height="${row.height}" rx="16"/></clipPath></defs>
    <rect x="0" y="${top}" width="${viewWidth}" height="${row.height}" rx="16" fill="${accentColor}" fill-opacity="0.05"/>
    ${fillWidth > 0 ? `<rect x="0" y="${top}" width="${fillWidth.toFixed(1)}" height="${row.height}" fill="${accentColor}" fill-opacity="0.2" clip-path="url(#${clipId})"/>` : ""}
    ${optionTexts}${countText}`;
    })
    .join("\n    ");
  const rowsBottom = rows.length > 0 ? rowY - rowGap : rowsTop;
  const footerText = showResults
    ? maxChoices !== undefined && maxChoices > 1
      ? UI.postExtensions.voteTotal(totalVotes)
      : UI.postExtensions.voteParticipants(totalVotes)
    : UI.postExtensions.voteResultsHidden;
  const footerBaseline = rowsBottom + 20;
  const cardHeight = footerBaseline + 10;
  const titleMarkup = titleLines
    .map(
      (line, index) =>
        `<text x="0" y="${(contentTop + 14 + index * 20).toFixed(1)}" font-family="${fontFamily}" font-size="14" fill="${textColor}" fill-opacity="0.6">${escapeHtml(line)}</text>`,
    )
    .join("");
  const endedPill =
    vote.voting_finished === true
      ? (() => {
          const label = UI.postExtensions.voteEnded;
          const fontSize = 11;
          const width = Math.ceil(measureTextWidth(label, fontSize) + 14);
          const x = viewWidth - width;
          return `<rect x="${x}" y="2" width="${width}" height="20" rx="10" fill="${textColor}" fill-opacity="0.1"/><text x="${x + width / 2}" y="16" text-anchor="middle" font-family="${fontFamily}" font-size="${fontSize}" fill="${textColor}" fill-opacity="0.6">${escapeHtml(label)}</text>`;
        })()
      : "";
  const alt = joinMeta([
    headerLabel,
    title || undefined,
    voteTypeLabel(vote),
    showResults
      ? options
          .map((option) => {
            const count =
              isFiniteNumber(option.vote_count) && option.vote_count > 0
                ? option.vote_count
                : 0;
            const percent =
              totalVotes > 0 ? Math.round((count / totalVotes) * 100) : 0;
            return `${trimmed(option.text)} ${UI.postExtensions.voteOption(count, percent)}`;
          })
          .join("; ")
      : undefined,
    footerText,
  ]);
  const intrinsicWidth = 4096;
  const intrinsicHeight = Math.round((intrinsicWidth * cardHeight) / viewWidth);
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="${intrinsicWidth}" height="${intrinsicHeight}" viewBox="0 0 ${viewWidth} ${cardHeight}">
    <text x="0" y="19" font-family="${fontFamily}" font-size="${headerFontSize}" font-weight="500" fill="${textColor}" fill-opacity="0.55">${escapeHtml(headerLabel)}</text>
    <line x1="${dividerX}" y1="14" x2="${viewWidth}" y2="14" stroke="${textColor}" stroke-opacity="${isDark ? 0.12 : 0.1}" stroke-width="1"/>
    ${endedPill}
    ${titleMarkup}
    ${rowMarkup}
    <text x="0" y="${footerBaseline.toFixed(1)}" font-family="${fontFamily}" font-size="12" fill="${textColor}" fill-opacity="0.55"${showResults ? "" : ` font-style="italic"`}>${escapeHtml(footerText)}</text>
  </svg>`;
  const source = `data:image/svg+xml;base64,${Buffer.from(svg).toString("base64")}`;
  return `<img src="${source}" alt="${escapeHtml(alt)}" title="${escapeHtml(alt)}" />`;
}

function buildVoteBlock(vote: PostVote | null | undefined): string {
  if (!vote || vote.is_deleted === true) return "";
  return renderVoteCard(vote);
}

function betStatusPill(
  bet: PostBet,
): { label: string; tone: PillTone } | undefined {
  const status = trimmed(bet.status).toUpperCase();
  const invalidated = Boolean(
    trimmed(bet.invalidated_at) || trimmed(bet.invalidation_reason),
  );
  if (invalidated || status === "INVALIDATED" || status === "CANCELLED") {
    return { label: UI.postExtensions.betInvalidated, tone: "red" };
  }
  if (status === "SETTLED" || Boolean(trimmed(bet.settled_at))) {
    return { label: UI.postExtensions.betSettled, tone: "neutral" };
  }
  if (status === "BETTING" || status === "OPEN" || status === "ACTIVE") {
    return { label: UI.postExtensions.betOpen, tone: "green" };
  }
  return status ? { label: status, tone: "neutral" } : undefined;
}

function renderBetCard(bet: PostBet): string {
  const title = trimmed(bet.title);
  const options = orderByIndex<BetOption>(bet.options).filter((option) =>
    Boolean(trimmed(option.text)),
  );
  if (!title && options.length === 0) return "";

  const isDark = environment.appearance === "dark";
  const textColor = isDark ? "#FFFFFF" : "#000000";
  const accentColor = isDark ? "#E879F9" : "#6366F1";
  const successColor = isDark ? "#4ADE80" : "#15803D";
  const viewWidth = 720;
  const fontFamily =
    "-apple-system,BlinkMacSystemFont,'PingFang SC','Microsoft YaHei',sans-serif";
  const headerLabel = UI.postExtensions.bet;
  const headerFontSize = 15;
  const dividerX = Math.ceil(
    measureTextWidth(headerLabel, headerFontSize) + 12,
  );
  const status = betStatusPill(bet);
  const statusMarkup = status
    ? (() => {
        const colors = PILL_COLORS[status.tone][isDark ? "dark" : "light"];
        const fontSize = 11;
        const width = Math.ceil(measureTextWidth(status.label, fontSize) + 14);
        const x = viewWidth - width;
        return `<rect x="${x}" y="2" width="${width}" height="20" rx="10" fill="${colors.background}"/><text x="${x + width / 2}" y="16" text-anchor="middle" font-family="${fontFamily}" font-size="${fontSize}" font-weight="600" fill="${colors.text}">${escapeHtml(status.label)}</text>`;
      })()
    : "";
  const titleLines = title ? wrapSvgText(title, 14, viewWidth) : [];
  const contentTop = 34;
  const titleHeight = titleLines.length * 20;
  const rowsTop = contentTop + (titleLines.length > 0 ? titleHeight + 8 : 0);
  const formattedOptions = options.map((option) => {
    const text = trimmed(option.text);
    const totalCoins = nonNegativeNumber(option.total_coins);
    const isWinner = Boolean(
      bet.settled_option_id && option.id === bet.settled_option_id,
    );
    const rightLabel = isWinner
      ? UI.postExtensions.betWinner
      : totalCoins !== undefined && totalCoins > 0
        ? UI.postExtensions.betOptionAmount(
            new Intl.NumberFormat(UI.locale).format(totalCoins),
          )
        : undefined;
    return { text, isWinner, rightLabel };
  });
  const rightReserve = Math.min(
    180,
    Math.max(
      0,
      ...formattedOptions.map((option) =>
        option.rightLabel
          ? Math.ceil(measureTextWidth(option.rightLabel, 12)) + 16
          : 0,
      ),
    ),
  );
  const optionMaxWidth =
    viewWidth - 24 - rightReserve - (rightReserve > 0 ? 8 : 0);
  const rows = formattedOptions.map((option) => {
    const lines = wrapSvgText(option.text, 14, optionMaxWidth);
    return {
      ...option,
      lines,
      height: Math.max(36, lines.length * 18 + 16),
    };
  });
  let rowY = rowsTop;
  const rowMarkup = rows
    .map((row) => {
      const top = rowY;
      rowY += row.height + 8;
      const textTop = top + (row.height - row.lines.length * 18) / 2 + 14;
      const optionTexts = row.lines
        .map(
          (line, lineIndex) =>
            `<text x="12" y="${(textTop + lineIndex * 18).toFixed(1)}" font-family="${fontFamily}" font-size="14" fill="${textColor}" fill-opacity="0.8">${escapeHtml(line)}</text>`,
        )
        .join("");
      const rightText = row.rightLabel
        ? `<text x="${viewWidth - 12}" y="${(top + row.height / 2 + 4).toFixed(1)}" text-anchor="end" font-family="${fontFamily}" font-size="12" fill="${successColor}">${escapeHtml(row.rightLabel)}</text>`
        : "";
      return `<rect x="0" y="${top}" width="${viewWidth}" height="${row.height}" rx="16" fill="${accentColor}" fill-opacity="${row.isWinner ? 0.1 : 0.05}"/>
    ${optionTexts}${rightText}`;
    })
    .join("\n    ");
  const rowsBottom = rows.length > 0 ? rowY - 8 : rowsTop;
  const invalidated = Boolean(
    trimmed(bet.invalidated_at) || trimmed(bet.invalidation_reason),
  );
  const deadline = trimmed(bet.participate_deadline);
  const deadlinePassed =
    Boolean(deadline) && new Date(deadline).getTime() < Date.now();
  const footerParts: Array<{ text: string; error?: boolean }> = [];
  if (invalidated) {
    const reason = trimmed(bet.invalidation_reason);
    if (reason) {
      footerParts.push({
        text: UI.postExtensions.betInvalidReason(reason),
        error: true,
      });
    }
  } else if (deadline) {
    const deadlineLabel = UI.postExtensions.betDeadline(
      formatDateTime(deadline),
    );
    footerParts.push({
      text: deadlinePassed
        ? `${deadlineLabel} (${UI.postExtensions.betClosed})`
        : deadlineLabel,
    });
  }
  const settledAt = trimmed(bet.settled_at);
  if (settledAt) {
    footerParts.push({
      text: UI.postExtensions.betSettledAt(formatDateTime(settledAt)),
    });
  }
  let footerY = rowsBottom + 12;
  const footerMarkup = footerParts
    .flatMap((part) =>
      wrapSvgText(part.text, 12, viewWidth).map((line) => ({
        line,
        error: part.error,
      })),
    )
    .map((part) => {
      const y = footerY + 12;
      footerY += 18;
      return `<text x="0" y="${y.toFixed(1)}" font-family="${fontFamily}" font-size="12" fill="${part.error ? (isDark ? "#F87171" : "#B42318") : textColor}" fill-opacity="${part.error ? 1 : 0.55}">${escapeHtml(part.line)}</text>`;
    })
    .join("");
  const cardHeight = footerParts.length > 0 ? footerY + 4 : rowsBottom + 4;
  const titleMarkup = titleLines
    .map(
      (line, index) =>
        `<text x="0" y="${(contentTop + 14 + index * 20).toFixed(1)}" font-family="${fontFamily}" font-size="14" fill="${textColor}" fill-opacity="0.6">${escapeHtml(line)}</text>`,
    )
    .join("");
  const alt = joinMeta([
    headerLabel,
    title || undefined,
    status?.label,
    ...formattedOptions.map((option) =>
      [option.text, option.rightLabel].filter(Boolean).join(" "),
    ),
    ...footerParts.map((part) => part.text),
  ]);
  const intrinsicWidth = 4096;
  const intrinsicHeight = Math.round((intrinsicWidth * cardHeight) / viewWidth);
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="${intrinsicWidth}" height="${intrinsicHeight}" viewBox="0 0 ${viewWidth} ${cardHeight}">
    <text x="0" y="19" font-family="${fontFamily}" font-size="${headerFontSize}" font-weight="500" fill="${textColor}" fill-opacity="0.55">${escapeHtml(headerLabel)}</text>
    <line x1="${dividerX}" y1="14" x2="${viewWidth}" y2="14" stroke="${textColor}" stroke-opacity="${isDark ? 0.12 : 0.1}" stroke-width="1"/>
    ${statusMarkup}
    ${titleMarkup}
    ${rowMarkup}
    ${footerMarkup}
  </svg>`;
  const source = `data:image/svg+xml;base64,${Buffer.from(svg).toString("base64")}`;
  return `<img src="${source}" alt="${escapeHtml(alt)}" title="${escapeHtml(alt)}" />`;
}

function buildBetBlock(bet: PostBet | null | undefined): string {
  if (!bet) return "";
  return renderBetCard(bet);
}

function buildRewardPoolBlock(
  rewardPool: PostRewardPool | null | undefined,
): string {
  if (!rewardPool) return "";

  const currentCoins = nonNegativeNumber(rewardPool.current_coins);
  const finished = rewardPool.finished === true;
  const expired = rewardPool.is_expired === true;
  if (!finished && !expired && currentCoins === undefined) return "";

  return renderRewardPoolCard(rewardPool, currentCoins ?? 0);
}

function renderRewardPoolCard(
  rewardPool: PostRewardPool,
  currentCoins: number,
): string {
  const finished = rewardPool.finished === true;
  const expired = rewardPool.is_expired === true;
  const isDark = environment.appearance === "dark";
  const amount = new Intl.NumberFormat(UI.locale).format(currentCoins);
  const title = UI.postExtensions.rewardPoolAmount(amount);
  const description = finished
    ? UI.postExtensions.rewardPoolFinishedDescription
    : expired
      ? UI.postExtensions.rewardPoolExpiredDescription
      : UI.postExtensions.rewardPoolDescription;
  const headerLabel = UI.postExtensions.rewardPool;
  const textColor = isDark ? "#FFFFFF" : "#000000";
  const textOpacity = 0.55;
  const titleColor = isDark ? "#FFD166" : "#B77900";
  const viewWidth = 720;
  const viewHeight = 114;
  const intrinsicWidth = 4096;
  const intrinsicHeight = Math.round((intrinsicWidth * viewHeight) / viewWidth);
  const headerFontSize = 15;
  const dividerX = Math.ceil(
    measureTextWidth(headerLabel, headerFontSize) + 12,
  );
  const cardY = 36;
  const cardHeight = 68;
  const alt = `${headerLabel} · ${title} · ${description}`;
  const fontFamily =
    "-apple-system,BlinkMacSystemFont,'PingFang SC','Microsoft YaHei',sans-serif";
  const emojiFontFamily =
    "'Apple Color Emoji','Segoe UI Emoji','Noto Color Emoji',sans-serif";
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="${intrinsicWidth}" height="${intrinsicHeight}" viewBox="0 0 ${viewWidth} ${viewHeight}">
    <text x="0" y="19" font-family="${fontFamily}" font-size="${headerFontSize}" font-weight="500" fill="${textColor}" fill-opacity="${textOpacity}">${escapeHtml(headerLabel)}</text>
    <line x1="${dividerX}" y1="14" x2="${viewWidth}" y2="14" stroke="${textColor}" stroke-opacity="${isDark ? 0.12 : 0.1}" stroke-width="1"/>
    <rect x="0" y="${cardY}" width="${viewWidth}" height="${cardHeight}" rx="12" fill="${textColor}" fill-opacity="${isDark ? 0.07 : 0.045}"/>
    <text x="18" y="${cardY + 32}" font-family="${emojiFontFamily}" font-size="20" fill="${titleColor}">💰</text>
    <text x="48" y="${cardY + 30}" font-family="${fontFamily}" font-size="18" font-weight="600" fill="${titleColor}">${escapeHtml(title)}</text>
    <text x="18" y="${cardY + 56}" font-family="${fontFamily}" font-size="13" fill="${textColor}" fill-opacity="${textOpacity}">${escapeHtml(description)}</text>
  </svg>`;
  const source = `data:image/svg+xml;base64,${Buffer.from(svg).toString("base64")}`;
  return `<img src="${source}" alt="${escapeHtml(alt)}" title="${escapeHtml(alt)}" />`;
}

function renderRedeemCodesCard(extra: PostExtra): string {
  const description = trimmed(extra.code_description);
  const codes = (
    Array.isArray(extra.redeem_codes) ? extra.redeem_codes : []
  ).filter(
    (code): code is RedeemCode => Boolean(code) && Boolean(trimmed(code.code)),
  );
  const maxPerUser = nonNegativeNumber(extra.max_redeem_per_user);
  const enableRedPacket = extra.enable_red_packet === true;
  if (
    !description &&
    codes.length === 0 &&
    !enableRedPacket &&
    maxPerUser === undefined
  ) {
    return "";
  }

  const isDark = environment.appearance === "dark";
  const textColor = isDark ? "#FFFFFF" : "#000000";
  const accentColor = isDark ? "#E879F9" : "#6366F1";
  const warningColor = isDark ? "#FFD166" : "#B77900";
  const viewWidth = 720;
  const headerFontSize = 12;
  const headerLabel = truncateSvgText(
    description || UI.postExtensions.redeemCodes,
    headerFontSize,
    viewWidth - 48,
  );
  const dividerX = Math.min(
    viewWidth - 20,
    Math.ceil(measureTextWidth(headerLabel, headerFontSize) + 12),
  );
  const contentTop = 30;
  const codeFontSize = 12;
  const metaFontSize = 11;
  const chipHeight = 28;
  const chipPaddingX = 9;
  const chipGapX = 6;
  const chipGapY = 6;
  const separatorWidth = 1;
  const separatorMargin = 6;
  const avatarSize = 14;
  const fontFamily =
    "-apple-system,BlinkMacSystemFont,'PingFang SC','Microsoft YaHei','Apple Color Emoji','Segoe UI Emoji','Noto Color Emoji',sans-serif";
  const emojiFontFamily =
    "'Apple Color Emoji','Segoe UI Emoji','Noto Color Emoji',sans-serif";
  const orderedCodes = [...codes].sort(
    (left, right) =>
      Number(left.is_redeemed === true) - Number(right.is_redeemed === true),
  );
  const shownCodes = orderedCodes.slice(0, MAX_REDEEM_CODES);

  const chipData = shownCodes.map((code) => {
    const codeValue = trimmed(code.code);
    const redeemed = code.is_redeemed === true;
    const username = trimmed(code.redeemed_by?.username);
    const timeText =
      redeemed && trimmed(code.redeemed_at)
        ? formatRelativeTime(code.redeemed_at ?? undefined)
        : "";
    const metaParts: Array<"avatar" | "time" | "redPacket"> = [];
    if (redeemed) {
      metaParts.push("avatar");
      if (timeText) metaParts.push("time");
      if (enableRedPacket) metaParts.push("redPacket");
    }
    const metaWidths = metaParts.map((part) => {
      if (part === "avatar") return avatarSize;
      if (part === "time") return measureTextWidth(timeText, metaFontSize);
      return measureTextWidth("🧧", metaFontSize);
    });
    const extrasWidth = metaParts.reduce(
      (sum, _part, index) =>
        sum + separatorWidth + separatorMargin * 2 + metaWidths[index],
      0,
    );
    const codeText = truncateSvgText(
      codeValue,
      codeFontSize,
      Math.max(48, viewWidth - chipPaddingX * 2 - extrasWidth),
    );
    const codeWidth = measureTextWidth(codeText, codeFontSize);
    return {
      codeText,
      codeWidth,
      redeemed,
      username,
      timeText,
      metaParts,
      metaWidths,
      width: Math.min(
        viewWidth,
        Math.ceil(chipPaddingX * 2 + codeWidth + extrasWidth),
      ),
    };
  });

  const placedChips: Array<
    (typeof chipData)[number] & { x: number; y: number }
  > = [];
  let cursorX = 0;
  let cursorY = contentTop;
  for (const chip of chipData) {
    if (cursorX > 0 && cursorX + chip.width > viewWidth) {
      cursorX = 0;
      cursorY += chipHeight + chipGapY;
    }
    placedChips.push({ ...chip, x: cursorX, y: cursorY });
    cursorX += chip.width + chipGapX;
  }
  if (placedChips.length > 0) {
    cursorY += chipHeight + 10;
  }

  const footerParts: Array<{
    text: string;
    color: string;
    opacity: number;
  }> = [];
  if (codes.length === 0) {
    footerParts.push({
      text: UI.postExtensions.redeemEmpty,
      color: textColor,
      opacity: 0.55,
    });
  }
  if (maxPerUser && maxPerUser > 0) {
    footerParts.push({
      text: UI.postExtensions.redeemPerUser(maxPerUser),
      color: textColor,
      opacity: 0.55,
    });
  }
  if (enableRedPacket) {
    footerParts.push({
      text: UI.postExtensions.redeemRedPacket,
      color: warningColor,
      opacity: 0.9,
    });
  }

  const footerFontSize = 11;
  const footerLineHeight = 18;
  const footerGap = 6;
  const footerRows: Array<typeof footerParts> = [];
  if (footerParts.length > 0) {
    const totalWidth =
      footerParts.reduce(
        (sum, part) => sum + measureTextWidth(part.text, footerFontSize),
        0,
      ) +
      footerGap * (footerParts.length - 1);
    if (totalWidth <= viewWidth) {
      footerRows.push(footerParts);
    } else {
      for (const part of footerParts) footerRows.push([part]);
    }
  }

  const footerMarkup = footerRows
    .map((row) => {
      let partX = 0;
      const parts = row
        .map((part) => {
          const text = truncateSvgText(part.text, footerFontSize, viewWidth);
          const textWidth = measureTextWidth(text, footerFontSize);
          const markup = `<text x="${partX.toFixed(1)}" y="${(cursorY + 13).toFixed(1)}" font-family="${fontFamily}" font-size="${footerFontSize}" fill="${part.color}" fill-opacity="${part.opacity}">${escapeHtml(text)}</text>`;
          partX += textWidth + footerGap;
          return markup;
        })
        .join("");
      cursorY += footerLineHeight;
      return parts;
    })
    .join("");

  const moreText =
    codes.length > shownCodes.length
      ? UI.postExtensions.redeemMore(codes.length - shownCodes.length)
      : "";
  const moreMarkup = moreText
    ? `<text x="0" y="${(cursorY + 13).toFixed(1)}" font-family="${fontFamily}" font-size="${footerFontSize}" font-style="italic" fill="${textColor}" fill-opacity="0.5">${escapeHtml(truncateSvgText(moreText, footerFontSize, viewWidth))}</text>`
    : "";
  if (moreText) cursorY += footerLineHeight;

  const chipMarkup = placedChips
    .map((chip) => {
      const centerY = chip.y + chipHeight / 2;
      const baseline = chip.y + chipHeight / 2 + 4;
      let markup = `<rect x="${chip.x + 0.5}" y="${chip.y + 0.5}" width="${chip.width - 1}" height="${chipHeight - 1}" rx="8" fill="none" stroke="${textColor}" stroke-opacity="${isDark ? 0.16 : 0.14}" stroke-width="1"/>`;
      markup += `<text x="${chip.x + chipPaddingX}" y="${baseline.toFixed(1)}" font-family="${fontFamily}" font-size="${codeFontSize}" fill="${chip.redeemed ? textColor : accentColor}" fill-opacity="${chip.redeemed ? 0.58 : 0.75}">${escapeHtml(chip.codeText)}</text>`;

      let metaX = chip.x + chipPaddingX + chip.codeWidth;
      chip.metaParts.forEach((part, index) => {
        metaX += separatorMargin;
        markup += `<line x1="${(metaX + 0.5).toFixed(1)}" y1="${(chip.y + 8).toFixed(1)}" x2="${(metaX + 0.5).toFixed(1)}" y2="${(chip.y + chipHeight - 8).toFixed(1)}" stroke="${textColor}" stroke-opacity="${isDark ? 0.18 : 0.16}" stroke-width="1"/>`;
        metaX += separatorWidth + separatorMargin;

        if (part === "avatar") {
          const username = chip.username;
          const initial = Array.from(username || "?")[0]?.toUpperCase() ?? "?";
          markup += `<circle cx="${(metaX + avatarSize / 2).toFixed(1)}" cy="${centerY.toFixed(1)}" r="${avatarSize / 2}" fill="${redeemAvatarColor(username)}"/>`;
          markup += `<text x="${(metaX + avatarSize / 2).toFixed(1)}" y="${(centerY + 3.2).toFixed(1)}" text-anchor="middle" font-family="${fontFamily}" font-size="9" font-weight="600" fill="#FFFFFF">${escapeHtml(initial)}</text>`;
        } else if (part === "time") {
          markup += `<text x="${metaX.toFixed(1)}" y="${baseline.toFixed(1)}" font-family="${fontFamily}" font-size="${metaFontSize}" fill="${textColor}" fill-opacity="0.55">${escapeHtml(chip.timeText)}</text>`;
        } else {
          markup += `<text x="${metaX.toFixed(1)}" y="${(baseline + 1).toFixed(1)}" font-family="${emojiFontFamily}" font-size="${metaFontSize + 2}" fill="${warningColor}">🧧</text>`;
        }
        metaX += chip.metaWidths[index];
      });
      return markup;
    })
    .join("");

  const cardHeight = Math.max(48, Math.ceil(cursorY + 4));
  const intrinsicWidth = 4096;
  const intrinsicHeight = Math.round((intrinsicWidth * cardHeight) / viewWidth);
  const alt = joinMeta([
    description || UI.postExtensions.redeemCodes,
    ...shownCodes.map((code) => {
      const username = trimmed(code.redeemed_by?.username);
      return code.is_redeemed === true
        ? joinMeta([
            trimmed(code.code),
            username
              ? UI.postExtensions.redeemClaimedBy(username)
              : UI.postExtensions.redeemClaimed,
            trimmed(code.redeemed_at)
              ? formatRelativeTime(code.redeemed_at ?? undefined)
              : undefined,
          ])
        : joinMeta([trimmed(code.code), UI.postExtensions.redeemUnclaimed]);
    }),
    ...footerParts.map((part) => part.text),
    moreText || undefined,
  ]);
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="${intrinsicWidth}" height="${intrinsicHeight}" viewBox="0 0 ${viewWidth} ${cardHeight}">
    <text x="0" y="16" font-family="${fontFamily}" font-size="${headerFontSize}" font-weight="500" fill="${textColor}" fill-opacity="0.6">${escapeHtml(headerLabel)}</text>
    <line x1="${dividerX}" y1="12" x2="${viewWidth}" y2="12" stroke="${textColor}" stroke-opacity="${isDark ? 0.12 : 0.1}" stroke-width="1"/>
    ${chipMarkup}
    ${footerMarkup}
    ${moreMarkup}
  </svg>`;
  const source = `data:image/svg+xml;base64,${Buffer.from(svg).toString("base64")}`;
  return `<img src="${source}" alt="${escapeHtml(alt)}" title="${escapeHtml(alt)}" />`;
}

function buildRedeemCodesBlock(extra: PostExtra | null | undefined): string {
  if (!extra) return "";
  return renderRedeemCodesCard(extra);
}

function buildLotteryBlock(extra: PostExtra | null | undefined): string {
  const lottery = extra?.lottery;
  if (!lottery) return "";

  const finishedAt = trimmed(lottery.finished_at);
  const openingFloor =
    nonNegativeNumber(lottery.comment?.located_floor) ??
    nonNegativeNumber(lottery.comment?.flat_floor);
  const winners = (
    Array.isArray(lottery.winners) ? lottery.winners : []
  ).filter(
    (winner): winner is LotteryWinner =>
      Boolean(winner) &&
      (Boolean(trimmed(winner.username)) ||
        isFiniteNumber(winner.floor) ||
        isFiniteNumber(winner.flat_floor)),
  );
  if (!finishedAt && openingFloor === undefined && winners.length === 0) {
    return "";
  }

  const winnerLines = winners.slice(0, MAX_LOTTERY_WINNERS).map((winner) => {
    const floor = isFiniteNumber(winner.floor)
      ? winner.floor
      : isFiniteNumber(winner.flat_floor)
        ? winner.flat_floor
        : undefined;
    const username = trimmed(winner.username) || UI.common.anonymous;
    return `- ${joinMeta([
      floor !== undefined ? UI.postExtensions.floor(floor) : undefined,
      `@${username}`,
    ])}`;
  });

  return joinSections([
    renderBlockHeader(UI.postExtensions.lottery),
    finishedAt
      ? UI.postExtensions.lotteryDrawnAt(formatDateTime(finishedAt))
      : undefined,
    openingFloor !== undefined
      ? UI.postExtensions.lotteryOpeningComment(
          UI.postExtensions.floor(openingFloor),
        )
      : undefined,
    winners.length > 0
      ? `**${UI.postExtensions.lotteryWinners}**\n\n${winnerLines.join("\n")}`
      : `_${UI.postExtensions.lotteryNoWinners}_`,
    winners.length > MAX_LOTTERY_WINNERS
      ? `_${UI.postExtensions.lotteryMoreWinners(
          winners.length - MAX_LOTTERY_WINNERS,
        )}_`
      : undefined,
  ]);
}

function restrictedAttributeLabel(attribute: string): string {
  switch (attribute.trim().toLowerCase()) {
    case "karma":
      return UI.profile.attributeWealth;
    case "experience":
      return UI.profile.attributeExperience;
    case "charm":
      return UI.profile.attributeCharm;
    case "luck":
      return UI.profile.attributeLuck;
    case "diligence":
      return UI.profile.attributeDiligence;
    case "craft":
      return UI.profile.attributeCraft;
    default:
      return attribute.trim();
  }
}

function buildRestrictedBlock(extra: PostExtra | null | undefined): string {
  if (!extra) return "";

  const accessType = trimmed(extra.restricted_access_type).toLowerCase();
  const hasHiddenBody = extra.has_restricted_hidden_body === true;
  if (!accessType && !hasHiddenBody) return "";

  const lines: string[] = [];
  if (accessType === "pro") {
    lines.push(UI.postExtensions.restrictedPro);
  } else if (accessType === "reward") {
    lines.push(UI.postExtensions.restrictedReward);
  } else if (accessType === "d20") {
    const attribute = trimmed(extra.restricted_d20_attr);
    const threshold = nonNegativeNumber(extra.restricted_d20_threshold);
    const attributeName = attribute ? restrictedAttributeLabel(attribute) : "";
    if (attributeName && threshold !== undefined) {
      lines.push(UI.postExtensions.restrictedD20(attributeName, threshold));
    } else if (attributeName) {
      lines.push(UI.postExtensions.restrictedD20Attribute(attributeName));
    } else {
      lines.push(UI.postExtensions.restrictedD20Generic);
    }
    const duration = nonNegativeNumber(extra.restricted_duration_months);
    if (duration !== undefined && duration > 0) {
      lines.push(UI.postExtensions.restrictedDuration(duration));
    }
  } else if (accessType === "auction") {
    const top = nonNegativeNumber(extra.restricted_auction_top_n);
    lines.push(
      top !== undefined && top > 0
        ? UI.postExtensions.restrictedAuction(top)
        : UI.postExtensions.restrictedAuctionGeneric,
    );
    const deadline = trimmed(extra.restricted_auction_deadline);
    if (deadline) {
      lines.push(
        UI.postExtensions.restrictedAuctionDeadline(formatDateTime(deadline)),
      );
    }
    if (trimmed(extra.restricted_auction_settled_at)) {
      lines.push(UI.postExtensions.restrictedAuctionSettled);
    }
  } else if (hasHiddenBody) {
    lines.push(UI.postExtensions.restrictedHidden);
  }

  if (lines.length === 0) return "";
  return joinSections([
    renderBlockHeader(UI.postExtensions.restricted),
    lines.join("\n\n"),
  ]);
}

function escapeMarkdownLinkText(value: string): string {
  return collapseWhitespace(value).replace(/([\\[\]])/g, "\\$1");
}

function collectionLink(
  link: PostCollectionLink | null | undefined,
): string | undefined {
  if (!link) return undefined;
  const shortId = trimmed(link.short_id);
  const nodeSlug = trimmed(link.node_slug);
  const title = trimmed(link.title) || shortId;
  if (!shortId || !nodeSlug || !title) return undefined;
  const url = `https://2libra.com/post/${encodeURIComponent(nodeSlug)}/${encodeURIComponent(shortId)}`;
  return `[${escapeMarkdownLinkText(title)}](${url})`;
}

function buildCollectionBlock(
  collection: PostCollection | null | undefined,
): string {
  if (!collection) return "";

  const name = trimmed(collection.name);
  const previous = collectionLink(collection.prev);
  const next = collectionLink(collection.next);
  if (!name && !previous && !next) return "";

  const postCount = nonNegativeNumber(collection.post_count);
  return joinSections([
    renderBlockHeader(UI.postExtensions.collection, name || undefined),
    postCount !== undefined && postCount > 0
      ? UI.postExtensions.collectionCount(postCount)
      : undefined,
    previous ? UI.postExtensions.collectionPrev(previous) : undefined,
    next ? UI.postExtensions.collectionNext(next) : undefined,
  ]);
}

function buildPostscriptsBlock(post: PostDetail, emojis: Emoji[]): string {
  const scripts = (
    Array.isArray(post.postscripts) ? post.postscripts : []
  ).filter(
    (script): script is PostScript =>
      Boolean(script) &&
      script.is_deleted !== true &&
      Boolean(trimmed(script.content)),
  );
  if (scripts.length === 0) return "";

  const shown = scripts.slice(0, MAX_POSTSCRIPTS);
  const blocks = shown.map((script, index) => {
    const time = trimmed(script.created_at)
      ? formatRelativeTime(script.created_at)
      : "";
    const header = `**${UI.postExtensions.postscript(index + 1)}${time ? `${META_SEPARATOR}${time}` : ""}**`;
    return `${header}\n\n${renderMarkdown(trimmed(script.content), emojis)}`;
  });
  if (scripts.length > shown.length) {
    blocks.push(
      `_${UI.postExtensions.postscriptsMore(scripts.length - shown.length)}_`,
    );
  }
  return blocks.join("\n\n");
}

export function buildPostExtensionMarkdown(
  post: PostDetail,
  emojis: Emoji[],
): string {
  return [
    buildVoteBlock(post.vote),
    buildBetBlock(post.bet),
    buildRewardPoolBlock(post.reward_pool),
    buildRedeemCodesBlock(post.extra),
    buildLotteryBlock(post.extra),
    buildRestrictedBlock(post.extra),
    buildCollectionBlock(post.post_collection),
    buildPostscriptsBlock(post, emojis),
  ]
    .filter((block): block is string => Boolean(block))
    .join("\n\n");
}
