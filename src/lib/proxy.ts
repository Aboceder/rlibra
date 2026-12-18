import { execFileSync } from "node:child_process";

import { fetch as undiciFetch, ProxyAgent } from "undici";

const PROXY_DETECT_TIMEOUT_MS = 1_000;
const PROXY_CACHE_TTL_MS = 60_000;
const REQUEST_TIMEOUT_MS = 10_000;

export interface ProxyResponse {
  status: number;
  contentType: string;
  body: string;
}

let cachedProxy:
  | {
      value: string | undefined;
      expiresAt: number;
    }
  | undefined;

const proxyAgents = new Map<string, ProxyAgent>();

function normalizeProxyUrl(value: string | undefined): string | undefined {
  const raw = value?.trim();
  if (!raw) return undefined;

  const candidate = /^[a-z][a-z0-9+.-]*:\/\//i.test(raw)
    ? raw
    : `http://${raw}`;

  try {
    const url = new URL(candidate);
    if (url.protocol !== "http:" && url.protocol !== "https:") {
      return undefined;
    }
    return url.toString();
  } catch {
    return undefined;
  }
}

function readEnvProxy(): string | undefined {
  const keys = [
    "HTTPS_PROXY",
    "https_proxy",
    "HTTP_PROXY",
    "http_proxy",
    "ALL_PROXY",
    "all_proxy",
  ] as const;

  for (const key of keys) {
    const proxy = normalizeProxyUrl(process.env[key]);
    if (proxy) return proxy;
  }

  return undefined;
}

function readMacSystemProxy(): string | undefined {
  try {
    const output = execFileSync("/usr/sbin/scutil", ["--proxy"], {
      encoding: "utf8",
      timeout: PROXY_DETECT_TIMEOUT_MS,
    });

    for (const scheme of ["HTTPS", "HTTP"] as const) {
      const enabled = new RegExp(`${scheme}Enable\\s*:\\s*1`).test(output);
      const host = output.match(
        new RegExp(`${scheme}Proxy\\s*:\\s*(\\S+)`),
      )?.[1];
      const port = output.match(
        new RegExp(`${scheme}Port\\s*:\\s*(\\d+)`),
      )?.[1];

      if (!enabled || !host || !port || host === "0.0.0.0") continue;

      const formattedHost =
        host.includes(":") && !host.startsWith("[") ? `[${host}]` : host;
      return normalizeProxyUrl(`http://${formattedHost}:${port}`);
    }
  } catch {
    // scutil 不可用时退回直连
  }

  return undefined;
}

function readWindowsSystemProxy(): string | undefined {
  try {
    const output = execFileSync(
      "reg",
      [
        "query",
        "HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Internet Settings",
      ],
      {
        encoding: "utf8",
        timeout: PROXY_DETECT_TIMEOUT_MS,
      },
    );

    if (!/ProxyEnable\s+REG_DWORD\s+(?:0x)?1\b/i.test(output)) {
      return undefined;
    }

    const raw = output.match(/ProxyServer\s+REG_SZ\s+(.+)/i)?.[1]?.trim();
    if (!raw) return undefined;
    if (!raw.includes("=")) return normalizeProxyUrl(raw);

    const entries = new Map<string, string>();
    for (const part of raw.split(";")) {
      const [key, value] = part.split("=", 2);
      if (key && value) entries.set(key.trim().toLowerCase(), value.trim());
    }

    return normalizeProxyUrl(entries.get("https") ?? entries.get("http"));
  } catch {
    return undefined;
  }
}

export function detectProxyUrl(): string | undefined {
  if (cachedProxy && Date.now() < cachedProxy.expiresAt) {
    return cachedProxy.value;
  }

  const value =
    readEnvProxy() ??
    (process.platform === "darwin"
      ? readMacSystemProxy()
      : process.platform === "win32"
        ? readWindowsSystemProxy()
        : undefined);

  cachedProxy = {
    value,
    expiresAt: Date.now() + PROXY_CACHE_TTL_MS,
  };
  return value;
}

function getProxyAgent(proxyUrl: string): ProxyAgent {
  let agent = proxyAgents.get(proxyUrl);
  if (!agent) {
    agent = new ProxyAgent(proxyUrl);
    proxyAgents.set(proxyUrl, agent);
  }
  return agent;
}

export async function requestViaProxy(
  url: string,
  proxyUrl: string,
  signal?: AbortSignal,
): Promise<ProxyResponse> {
  const controller = new AbortController();
  let timedOut = false;

  const timeout = setTimeout(() => {
    timedOut = true;
    controller.abort();
  }, REQUEST_TIMEOUT_MS);

  const onAbort = () => controller.abort();
  if (signal) {
    if (signal.aborted) controller.abort();
    else signal.addEventListener("abort", onAbort, { once: true });
  }

  try {
    const response = await undiciFetch(url, {
      method: "GET",
      headers: {
        Accept: "application/json",
        "User-Agent": "ThreadReader/1.0",
      },
      dispatcher: getProxyAgent(proxyUrl),
      signal: controller.signal,
    });
    const body = await response.text();

    return {
      status: response.status,
      contentType: response.headers.get("content-type") ?? "",
      body,
    };
  } catch (error) {
    if (signal?.aborted) {
      const abortError = new Error("请求已取消");
      abortError.name = "AbortError";
      throw abortError;
    }
    if (timedOut) {
      const timeoutError = new Error("请求超时");
      timeoutError.name = "TimeoutError";
      throw timeoutError;
    }
    throw error;
  } finally {
    clearTimeout(timeout);
    signal?.removeEventListener("abort", onAbort);
  }
}
