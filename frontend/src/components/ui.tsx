import {
  BatteryCharging,
  ChevronRight,
  Headphones,
  Keyboard,
  Mouse,
  Package,
  ShoppingBag,
  Webcam,
  CircleHelp,
  Cctv,
  Cloud,
  Construction,
  FileText,
  Fingerprint,
  Loader2,
  Lock,
  Mail,
  Monitor,
  Network,
  Paperclip,
  Phone,
  Send,
  ShieldCheck,
  Siren,
  Smartphone,
  X,
  type LucideIcon,
} from "lucide-react";
import { useCallback, useEffect, useRef, useState, type ButtonHTMLAttributes, type ReactNode } from "react";
import { api, ApiError, type FileInfo, type PayStatus, type WorkStatus } from "../api";
import { useApp } from "../app";
import { haptic } from "../tg";
import { FileViewer } from "./FileViewer";

// ---- data loading ----------------------------------------------------------------

export function useLoad<T>(path: string | null) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const load = useCallback(async () => {
    if (!path) return;
    setLoading(true);
    try {
      setData(await api.get<T>(path));
      setError(null);
    } catch (e) {
      setError(e instanceof ApiError ? e.code : "error.generic");
    } finally {
      setLoading(false);
    }
  }, [path]);
  useEffect(() => {
    load();
  }, [load]);
  return { data, error, loading, reload: load, setData };
}

/** Wraps an async action: shows errors as a toast, haptic feedback, busy flag. */
export function useAction() {
  const { t, toast } = useApp();
  const [busy, setBusy] = useState(false);
  const run = useCallback(
    async <R,>(fn: () => Promise<R>, okText?: string): Promise<R | undefined> => {
      setBusy(true);
      try {
        const r = await fn();
        haptic("success");
        if (okText) toast(okText);
        return r;
      } catch (e) {
        haptic("error");
        toast(t(e instanceof ApiError ? e.code : "error.generic"), "error");
        return undefined;
      } finally {
        setBusy(false);
      }
    },
    [t, toast],
  );
  return { busy, run };
}

// ---- icons --------------------------------------------------------------------------

const ICONS: Record<string, LucideIcon> = {
  smartphone: Smartphone,
  monitor: Monitor,
  send: Send,
  network: Network,
  cloud: Cloud,
  phone: Phone,
  mail: Mail,
  lock: Lock,
  cctv: Cctv,
  siren: Siren,
  "shield-check": ShieldCheck,
  fingerprint: Fingerprint,
  construction: Construction,
  "circle-help": CircleHelp,
  keyboard: Keyboard,
  mouse: Mouse,
  webcam: Webcam,
  headphones: Headphones,
  "battery-charging": BatteryCharging,
  "shopping-bag": ShoppingBag,
  package: Package,
};

export function ServiceIcon({ name, size = 22 }: { name: string; size?: number }) {
  const Icon = ICONS[name] || CircleHelp;
  return <Icon size={size} strokeWidth={1.75} />;
}

// ---- layout bits ------------------------------------------------------------------

export function Card({ children, className = "", onClick }: { children: ReactNode; className?: string; onClick?: () => void }) {
  return (
    <div className={`card ${onClick ? "card-click" : ""} ${className}`} onClick={onClick} role={onClick ? "button" : undefined}>
      {children}
    </div>
  );
}

export function Section({ title, icon, action, children }: { title: ReactNode; icon?: ReactNode; action?: ReactNode; children: ReactNode }) {
  return (
    <section className="section">
      <div className="section-head">
        <h2>
          {icon}
          {title}
        </h2>
        {action}
      </div>
      {children}
    </section>
  );
}

export function Row({ children, onClick, className = "" }: { children: ReactNode; onClick?: () => void; className?: string }) {
  return (
    <div className={`row ${onClick ? "row-click" : ""} ${className}`} onClick={onClick} role={onClick ? "button" : undefined}>
      {children}
      {onClick && <ChevronRight size={18} className="row-chevron" />}
    </div>
  );
}

type Variant = "primary" | "secondary" | "danger" | "ghost" | "success";

export function Button({
  variant = "primary",
  loading,
  block,
  icon,
  children,
  className = "",
  ...rest
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant; loading?: boolean; block?: boolean; icon?: ReactNode }) {
  return (
    <button
      className={`btn btn-${variant} ${block ? "btn-block" : ""} ${className}`}
      disabled={loading || rest.disabled}
      {...rest}
    >
      {loading ? <Loader2 size={18} className="spin" /> : icon}
      {children && <span>{children}</span>}
    </button>
  );
}

export type Tone = "success" | "warning" | "danger" | "info" | "primary" | "purple" | "neutral";

export function Badge({ tone, children }: { tone: Tone; children: ReactNode }) {
  return (
    <span className={`badge badge-${tone}`}>
      <i className="badge-dot" />
      {children}
    </span>
  );
}

const WORK_TONE: Record<WorkStatus, Tone> = {
  review: "warning",
  priced: "info",
  negotiation: "warning",
  in_progress: "primary",
  awaiting_confirmation: "purple",
  done: "success",
  cancelled: "neutral",
};
const PAY_TONE: Record<PayStatus, Tone> = {
  none: "neutral",
  unpaid: "danger",
  checking: "warning",
  partial: "warning",
  paid: "success",
};

export function WorkBadge({ status, kind }: { status: WorkStatus; kind?: string }) {
  const { t } = useApp();
  const key = kind === "product" ? `work.p.${status}` : `work.${status}`;
  return <Badge tone={WORK_TONE[status]}>{t(key)}</Badge>;
}

export function PayBadge({ status }: { status: PayStatus }) {
  const { t } = useApp();
  if (status === "none") return null;
  return <Badge tone={PAY_TONE[status]}>{t(`pay.${status}`)}</Badge>;
}

export function ReceiptBadge({ status }: { status: "pending" | "approved" | "rejected" }) {
  const { t } = useApp();
  const tone: Tone = status === "approved" ? "success" : status === "rejected" ? "neutral" : "warning";
  return <Badge tone={tone}>{t(`receipt.${status}`)}</Badge>;
}

export function Loader() {
  const { t } = useApp();
  return (
    <div className="center-box">
      <Loader2 size={28} className="spin muted" />
      <span className="muted">{t("common.loading")}</span>
    </div>
  );
}

export function ErrorBox({ code, retry }: { code: string; retry?: () => void }) {
  const { t } = useApp();
  return (
    <div className="center-box">
      <p className="muted">{t(code)}</p>
      {retry && (
        <Button variant="secondary" onClick={retry}>
          {t("common.retry")}
        </Button>
      )}
    </div>
  );
}

export function Empty({ text, icon }: { text: string; icon?: ReactNode }) {
  return (
    <div className="empty">
      {icon}
      <span>{text}</span>
    </div>
  );
}

/** Renders loading / error / content for a useLoad result. */
export function Async<T>({ state, children }: { state: { data: T | null; error: string | null; reload(): void }; children: (data: T) => ReactNode }) {
  if (state.error && !state.data) return <ErrorBox code={state.error} retry={state.reload} />;
  if (!state.data) return <Skeleton />;
  return <>{children(state.data)}</>;
}

// ---- forms ----------------------------------------------------------------------------

export function Field({ label, hint, children, required }: { label: string; hint?: string; children: ReactNode; required?: boolean }) {
  return (
    <label className="field">
      <span className="field-label">
        {label}
        {required && <span className="req"> *</span>}
        {hint && <span className="field-hint"> · {hint}</span>}
      </span>
      {children}
    </label>
  );
}

export function Segmented<V extends string>({ value, options, onChange }: { value: V; options: { value: NoInfer<V>; label: ReactNode }[]; onChange(v: NoInfer<V>): void }) {
  return (
    <div className="segmented">
      {options.map((o) => (
        <button
          type="button"
          key={o.value}
          className={o.value === value ? "active" : ""}
          onClick={() => {
            haptic();
            onChange(o.value);
          }}
        >
          {o.label}
        </button>
      ))}
    </div>
  );
}

export function FilePicker({ files, onChange, multiple = true }: { files: File[]; onChange(f: File[]): void; multiple?: boolean }) {
  const { t } = useApp();
  const ref = useRef<HTMLInputElement>(null);
  return (
    <div className="files">
      {files.map((f, i) => (
        <div className="file-chip" key={i}>
          {f.type.startsWith("image/") ? <img src={URL.createObjectURL(f)} alt="" /> : <FileText size={18} />}
          <span className="file-name">{f.name}</span>
          <button type="button" className="icon-btn" onClick={() => onChange(files.filter((_, j) => j !== i))} aria-label="remove">
            <X size={16} />
          </button>
        </div>
      ))}
      {(multiple || files.length === 0) && (
        <button type="button" className="file-add" onClick={() => ref.current?.click()}>
          <Paperclip size={18} />
          {t("common.attach")}
        </button>
      )}
      <input
        ref={ref}
        type="file"
        hidden
        multiple={multiple}
        accept="image/*,application/pdf"
        onChange={(e) => {
          const picked = Array.from(e.target.files || []);
          onChange(multiple ? [...files, ...picked].slice(0, 10) : picked.slice(0, 1));
          e.target.value = "";
        }}
      />
    </div>
  );
}

// ---- modal sheet ----------------------------------------------------------------------

export function Sheet({ title, onClose, children }: { title: string; onClose(): void; children: ReactNode }) {
  useEffect(() => {
    const prev = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.body.style.overflow = prev;
    };
  }, []);
  return (
    <div className="sheet-backdrop" onClick={onClose}>
      <div className="sheet" onClick={(e) => e.stopPropagation()} role="dialog" aria-modal="true">
        <div className="sheet-head">
          <h3>{title}</h3>
          <button className="icon-btn" onClick={onClose} aria-label="close">
            <X size={20} />
          </button>
        </div>
        <div className="sheet-body">{children}</div>
      </div>
    </div>
  );
}

// ---- private files ------------------------------------------------------------------

export function FileThumb({ file }: { file: FileInfo }) {
  const [url, setUrl] = useState<string | null>(null);
  const [open, setOpen] = useState(false);
  const [broken, setBroken] = useState(false);
  const isImage = file.mime.startsWith("image/") && !file.mime.includes("hei");
  const isPdf = file.mime === "application/pdf";
  useEffect(() => {
    let revoke: string | null = null;
    if (isImage) {
      api.blobUrl(file.id).then((u) => {
        revoke = u;
        setUrl(u);
      }).catch(() => undefined);
    }
    return () => {
      if (revoke) URL.revokeObjectURL(revoke);
    };
  }, [file.id, isImage]);

  return (
    <>
      <button type="button" className={`thumb ${isPdf ? "thumb-pdf" : ""}`} onClick={() => setOpen(true)} title={file.name}>
        {isImage && url && !broken ? <img src={url} alt="" onError={() => setBroken(true)} /> : <FileText size={22} />}
        {!isImage && <span className="thumb-name">{isPdf ? "PDF" : file.name}</span>}
      </button>
      {open && <FileViewer file={file} onClose={() => setOpen(false)} />}
    </>
  );
}

export function Files({ files }: { files: FileInfo[] }) {
  if (!files.length) return null;
  return (
    <div className="thumbs">
      {files.map((f) => (
        <FileThumb key={f.id} file={f} />
      ))}
    </div>
  );
}

// ---- money & decoration ------------------------------------------------------------------

/** Amount with a lighter currency label: 5 000 000 сум */
export function Money({ value, className = "" }: { value: number | null | undefined; className?: string }) {
  const { t } = useApp();
  const n = Math.round(value || 0)
    .toString()
    .replace(/\B(?=(\d{3})+(?!\d))/g, " ");
  return (
    <span className={`money ${className}`}>
      {n}
      <span className="cur">{t("currency")}</span>
    </span>
  );
}

/** Orbit line-art from the logo, used on dark brand surfaces. */
export function OrbitArt() {
  return (
    <svg className="orbit-art" viewBox="0 0 400 240" fill="none" aria-hidden="true">
      <circle cx="318" cy="64" r="70" stroke="currentColor" strokeWidth="1.5" />
      <ellipse cx="318" cy="64" rx="150" ry="44" transform="rotate(-24 318 64)" stroke="currentColor" strokeWidth="1.5" />
      <ellipse cx="318" cy="64" rx="215" ry="70" transform="rotate(-24 318 64)" stroke="currentColor" strokeWidth="1" strokeDasharray="2 7" />
      <circle cx="196" cy="128" r="4" fill="currentColor" />
    </svg>
  );
}

export function Skeleton({ rows = 3 }: { rows?: number }) {
  return (
    <div className="skeleton-wrap" aria-busy="true">
      <div className="sk sk-hero" />
      {Array.from({ length: rows }, (_, i) => (
        <div key={i} className="sk sk-row" />
      ))}
    </div>
  );
}
