import { ExternalLink, Loader2, X, ZoomIn, ZoomOut } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { api, type FileInfo } from "../api";
import { useApp } from "../app";
import { tg } from "../tg";

/** Opens a private file outside the Mini App: Telegram's in-app browser blocks downloads,
 *  so the server gives a short-lived link and Telegram opens it in the browser / system viewer. */
export async function openExternally(file: FileInfo) {
  const { url } = await api.fileLink(file.id);
  if (tg?.openLink) tg.openLink(url);
  else window.open(url, "_blank", "noopener");
}

/** Full-screen viewer for receipts and documents: photos and PDFs render inside the app. */
export function FileViewer({ file, onClose }: { file: FileInfo; onClose(): void }) {
  const { t, toast } = useApp();
  const isPdf = file.mime === "application/pdf";
  const isImage = file.mime.startsWith("image/");
  const [imgUrl, setImgUrl] = useState<string | null>(null);
  const [state, setState] = useState<"loading" | "ready" | "error">("loading");
  const [zoom, setZoom] = useState(false);
  const pagesRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const prev = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.body.style.overflow = prev;
    };
  }, []);

  useEffect(() => {
    let cancelled = false;
    let objectUrl: string | null = null;
    (async () => {
      try {
        const blob = await api.blob(file.id);
        if (cancelled) return;
        if (isPdf) {
          await renderPdf(await blob.arrayBuffer(), pagesRef.current!, () => cancelled);
        } else if (isImage) {
          objectUrl = URL.createObjectURL(blob);
          setImgUrl(objectUrl);
        }
        if (!cancelled) setState(isPdf || isImage ? "ready" : "error");
      } catch {
        if (!cancelled) setState("error");
      }
    })();
    return () => {
      cancelled = true;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [file.id, isPdf, isImage]);

  const external = async () => {
    try {
      await openExternally(file);
    } catch {
      toast(t("error.generic"), "error");
    }
  };

  return (
    <div className="viewer" role="dialog" aria-modal="true">
      <div className="viewer-bar">
        <button className="viewer-btn" onClick={onClose} aria-label="close">
          <X size={20} />
        </button>
        <span className="viewer-name">{file.name}</span>
        {isImage && state === "ready" && (
          <button className="viewer-btn" onClick={() => setZoom((z) => !z)} aria-label="zoom">
            {zoom ? <ZoomOut size={19} /> : <ZoomIn size={19} />}
          </button>
        )}
        <button className="viewer-open" onClick={external}>
          <ExternalLink size={16} />
          {t("file.open")}
        </button>
      </div>
      <div className={`viewer-body ${zoom ? "zoomed" : ""}`}>
        {state === "loading" && (
          <div className="viewer-center">
            <Loader2 size={28} className="spin" />
          </div>
        )}
        {state === "error" && (
          <div className="viewer-center">
            <p>{t("file.no_preview")}</p>
            <button className="btn btn-primary" onClick={external}>
              <ExternalLink size={18} />
              {t("file.open")}
            </button>
          </div>
        )}
        {imgUrl && <img src={imgUrl} alt={file.name} onClick={() => setZoom((z) => !z)} />}
        <div ref={pagesRef} className="viewer-pages" />
      </div>
    </div>
  );
}

async function renderPdf(data: ArrayBuffer, host: HTMLDivElement, cancelled: () => boolean) {
  const pdfjs = await import("pdfjs-dist");
  const worker = await import("pdfjs-dist/build/pdf.worker.min.mjs?url");
  pdfjs.GlobalWorkerOptions.workerSrc = worker.default;
  const doc = await pdfjs.getDocument({ data }).promise;
  host.innerHTML = "";
  const width = Math.min(host.clientWidth || window.innerWidth, 900);
  const ratio = Math.min(window.devicePixelRatio || 1, 2);
  for (let n = 1; n <= Math.min(doc.numPages, 30); n++) {
    if (cancelled()) return;
    const page = await doc.getPage(n);
    const base = page.getViewport({ scale: 1 });
    const viewport = page.getViewport({ scale: (width / base.width) * ratio });
    const canvas = document.createElement("canvas");
    canvas.width = viewport.width;
    canvas.height = viewport.height;
    canvas.style.width = `${viewport.width / ratio}px`;
    canvas.style.height = `${viewport.height / ratio}px`;
    host.appendChild(canvas);
    await page.render({ canvasContext: canvas.getContext("2d")!, viewport }).promise;
  }
}
