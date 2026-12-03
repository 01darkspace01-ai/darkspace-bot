import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { api, type Lang, type Me, type OrderRef, type Service, type Theme } from "./api";
import en from "./locales/en.json";
import ru from "./locales/ru.json";
import uz from "./locales/uz.json";
import { setTelegramColors, tg } from "./tg";

const DICTS: Record<Lang, Record<string, string>> = { uz, ru, en };
const THEME_KEY = "ds-theme";
const CART_KEY = "ds-cart";

export type Cart = Record<number, number>; // product id -> quantity

function readCart(): Cart {
  try {
    const raw = JSON.parse(localStorage.getItem(CART_KEY) || "{}");
    return raw && typeof raw === "object" ? raw : {};
  } catch {
    return {};
  }
}

export type T = (key: string, vars?: Record<string, string | number>) => string;

interface AppState {
  me: Me | null;
  lang: Lang;
  theme: Theme;
  services: Service[];
  t: T;
  setLang(lang: Lang): void;
  setTheme(theme: Theme): void;
  reload(): Promise<void>;
  serviceName(id: number | null | undefined): string;
  orderTitle(ref: OrderRef): string;
  orderIcon(ref: OrderRef): string;
  cart: Cart;
  setCartQty(productId: number, qty: number): void;
  clearCart(): void;
  toast(text: string, kind?: "ok" | "error"): void;
}

const Ctx = createContext<AppState | null>(null);

export function useApp(): AppState {
  const ctx = useContext(Ctx);
  if (!ctx) throw new Error("no app context");
  return ctx;
}

function readStoredTheme(): Theme | null {
  try {
    const v = localStorage.getItem(THEME_KEY);
    return v === "light" || v === "dark" || v === "auto" ? v : null;
  } catch {
    return null;
  }
}

function effectiveTheme(theme: Theme): "light" | "dark" {
  if (theme !== "auto") return theme;
  if (tg) return tg.colorScheme === "dark" ? "dark" : "light";
  return window.matchMedia?.("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}

export function applyTheme(theme: Theme) {
  const eff = effectiveTheme(theme);
  document.documentElement.dataset.theme = eff;
  setTelegramColors(eff === "dark" ? "#181A20" : "#FFFFFF", eff === "dark" ? "#0F1115" : "#F2F3F5");
}

function guessLang(): Lang {
  const code = (tg?.initDataUnsafe.user?.language_code || navigator.language || "ru").toLowerCase();
  if (code.startsWith("uz")) return "uz";
  if (code.startsWith("en")) return "en";
  return "ru";
}

export function AppProvider({ children, fallback }: { children: ReactNode; fallback: (state: { error: string | null; retry(): void }) => ReactNode }) {
  const [me, setMe] = useState<Me | null>(null);
  const [lang, setLangState] = useState<Lang>(guessLang());
  const [theme, setThemeState] = useState<Theme>(readStoredTheme() || "auto");
  const [services, setServices] = useState<Service[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [toastMsg, setToastMsg] = useState<{ text: string; kind: string } | null>(null);
  const [cart, setCart] = useState<Cart>(readCart);

  useEffect(() => {
    try {
      localStorage.setItem(CART_KEY, JSON.stringify(cart));
    } catch {
      /* storage blocked: the cart just lives in memory */
    }
  }, [cart]);

  const setCartQty = useCallback((productId: number, qty: number) => {
    setCart((c) => {
      const next = { ...c };
      if (qty > 0) next[productId] = qty;
      else delete next[productId];
      return next;
    });
  }, []);
  const clearCart = useCallback(() => setCart({}), []);

  const t: T = useCallback(
    (key, vars) => {
      let s = DICTS[lang][key] ?? DICTS.ru[key] ?? key;
      if (vars) for (const [k, v] of Object.entries(vars)) s = s.split(`{${k}}`).join(String(v));
      return s;
    },
    [lang],
  );

  const reload = useCallback(async () => {
    try {
      setError(null);
      const m = await api.get<Me>("/api/me");
      setMe(m);
      setLangState(m.language);
      if (!readStoredTheme()) setThemeState(m.theme);
      if (m.role === "main_admin" || m.role === "company_admin") {
        setServices(await api.get<Service[]>("/api/services"));
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "error.generic");
    }
  }, []);

  useEffect(() => {
    reload();
  }, [reload]);

  useEffect(() => {
    applyTheme(theme);
    if (theme !== "auto" || !tg) return;
    const h = () => applyTheme("auto");
    tg.onEvent("themeChanged", h);
    return () => tg!.offEvent("themeChanged", h);
  }, [theme]);

  useEffect(() => {
    document.documentElement.lang = lang;
  }, [lang]);

  const setLang = useCallback((l: Lang) => {
    setLangState(l);
    api.patch("/api/me/settings", { language: l }).catch(() => undefined);
  }, []);

  const setTheme = useCallback((th: Theme) => {
    setThemeState(th);
    try {
      localStorage.setItem(THEME_KEY, th);
    } catch {
      /* storage blocked */
    }
    api.patch("/api/me/settings", { theme: th }).catch(() => undefined);
  }, []);

  const toast = useCallback((text: string, kind: "ok" | "error" = "ok") => {
    setToastMsg({ text, kind });
    window.setTimeout(() => setToastMsg(null), 2800);
  }, []);

  const value = useMemo<AppState>(
    () => ({
      me,
      lang,
      theme,
      services,
      t,
      setLang,
      setTheme,
      reload,
      toast,
      serviceName: (id) => services.find((s) => s.id === id)?.name[lang] || "—",
      orderTitle: (ref) => {
        if (ref.kind === "product" || (!ref.service_id && ref.items?.length)) {
          const items = ref.items || [];
          const head = items.slice(0, 2).map((i) => `${i.name[lang]} ×${i.qty}`).join(", ");
          return items.length > 2 ? `${head} +${items.length - 2}` : head || t("shop.order");
        }
        return services.find((s) => s.id === ref.service_id)?.name[lang] || "—";
      },
      orderIcon: (ref) =>
        ref.kind === "product" ? "shopping-bag" : services.find((s) => s.id === ref.service_id)?.icon || "circle-help",
      cart,
      setCartQty,
      clearCart,
    }),
    [me, lang, theme, services, t, setLang, setTheme, reload, toast, cart, setCartQty, clearCart],
  );

  return (
    <Ctx.Provider value={value}>
      {me ? children : fallback({ error, retry: reload })}
      {toastMsg && <div className={`toast toast-${toastMsg.kind}`}>{toastMsg.text}</div>}
    </Ctx.Provider>
  );
}
