/* Thin wrapper around Telegram.WebApp (works outside Telegram too, for local development). */

type HapticStyle = "light" | "medium" | "heavy";

interface TgWebApp {
  initData: string;
  initDataUnsafe: { user?: { id: number; language_code?: string; first_name?: string } };
  colorScheme: "light" | "dark";
  platform?: string;
  isFullscreen?: boolean;
  requestFullscreen?(): void;
  ready(): void;
  expand(): void;
  setHeaderColor?(color: string): void;
  setBackgroundColor?(color: string): void;
  disableVerticalSwipes?(): void;
  onEvent(event: string, cb: () => void): void;
  offEvent(event: string, cb: () => void): void;
  BackButton: { show(): void; hide(): void; onClick(cb: () => void): void; offClick(cb: () => void): void };
  HapticFeedback?: {
    impactOccurred(style: HapticStyle): void;
    notificationOccurred(type: "error" | "success" | "warning"): void;
  };
  showConfirm?(message: string, cb: (ok: boolean) => void): void;
  openLink?(url: string, options?: { try_instant_view?: boolean }): void;
  close(): void;
  version: string;
  isVersionAtLeast?(v: string): boolean;
}

declare global {
  interface Window {
    Telegram?: { WebApp: TgWebApp };
  }
}

export const tg: TgWebApp | undefined = window.Telegram?.WebApp?.initData ? window.Telegram.WebApp : undefined;

const DESKTOP_PLATFORMS = ["tdesktop", "macos", "weba", "webk", "web", "unigram"];

export function isDesktopTelegram(): boolean {
  return !!tg && DESKTOP_PLATFORMS.includes(tg.platform || "");
}

export function initTelegram() {
  if (!tg) return;
  tg.ready();
  tg.expand();
  try {
    tg.disableVerticalSwipes?.();
  } catch {
    /* older clients */
  }
  // On a computer the default Mini App window is small: open it full screen (Bot API 8.0+)
  if (isDesktopTelegram() && tg.isVersionAtLeast?.("8.0") && !tg.isFullscreen) {
    try {
      tg.requestFullscreen?.();
    } catch {
      /* not supported by this client */
    }
  }
  if (isDesktopTelegram()) document.documentElement.classList.add("tg-desktop");
}

export function setTelegramColors(header: string, bg: string) {
  if (!tg) return;
  try {
    tg.setHeaderColor?.(header);
    tg.setBackgroundColor?.(bg);
  } catch {
    /* older clients */
  }
}

export function haptic(kind: "success" | "error" | "warning" | "light" = "light") {
  const h = tg?.HapticFeedback;
  if (!h) return;
  if (kind === "light") h.impactOccurred("light");
  else h.notificationOccurred(kind);
}

export function confirmDialog(message: string): Promise<boolean> {
  if (tg?.showConfirm && tg.isVersionAtLeast?.("6.2")) {
    return new Promise((resolve) => tg!.showConfirm!(message, resolve));
  }
  return Promise.resolve(window.confirm(message));
}

/** Initial in-app path: the bot opens the Mini App with ?p=/orders/12 */
export function startPath(): string {
  const p = new URLSearchParams(window.location.search).get("p");
  return p && p.startsWith("/") ? p : "/";
}
