import { EyeOff, ImagePlus, Minus, PackagePlus, Pencil, Plus, ShoppingCart, Trash2 } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, type Lang, type Order, type Product } from "../api";
import { useApp } from "../app";
import { Layout } from "../components/Layout";
import { Async, Badge, Button, Card, Empty, Field, Money, Segmented, ServiceIcon, Sheet, useAction, useLoad } from "../components/ui";
import { groupDigits, money, parseAmount } from "../format";
import { haptic } from "../tg";

/** Product photo from private storage (or the product's icon). */
function ProductImage({ product, size = "md" }: { product: Product; size?: "md" | "sm" }) {
  const [url, setUrl] = useState<string | null>(null);
  useEffect(() => {
    let revoke: string | null = null;
    setUrl(null);
    if (product.photo_id) {
      api
        .blobUrl(product.photo_id)
        .then((u) => {
          revoke = u;
          setUrl(u);
        })
        .catch(() => undefined);
    }
    return () => {
      if (revoke) URL.revokeObjectURL(revoke);
    };
  }, [product.photo_id]);
  return (
    <div className={`product-img product-img-${size}`}>
      {url ? <img src={url} alt="" /> : <ServiceIcon name={product.icon} size={size === "md" ? 40 : 22} />}
    </div>
  );
}

function Stepper({ value, max, onChange }: { value: number; max: number; onChange(v: number): void }) {
  return (
    <div className="stepper" onClick={(e) => e.stopPropagation()}>
      <button type="button" onClick={() => { haptic(); onChange(value - 1); }} aria-label="minus">
        {value === 1 ? <Trash2 size={16} /> : <Minus size={16} />}
      </button>
      <span>{value}</span>
      <button type="button" disabled={value >= max} onClick={() => { haptic(); onChange(value + 1); }} aria-label="plus">
        <Plus size={16} />
      </button>
    </div>
  );
}

// ---- client: shop window ------------------------------------------------------------

export function ShopPage() {
  const { t, lang, cart, setCartQty } = useApp();
  const nav = useNavigate();
  const state = useLoad<Product[]>("/api/products");
  const count = Object.values(cart).reduce((a, b) => a + b, 0);
  const total = (state.data || []).reduce((sum, p) => sum + (cart[p.id] || 0) * p.price, 0);

  return (
    <Layout title={t("nav.shop")}>
      <Async state={state}>
        {(products) =>
          products.length ? (
            <div className="product-grid">
              {products.map((p) => {
                const qty = cart[p.id] || 0;
                const out = p.stock <= 0;
                return (
                  <Card key={p.id} className={`product ${out ? "is-out" : ""}`}>
                    <ProductImage product={p} />
                    <div className="product-body">
                      <div className="product-name">{p.name[lang]}</div>
                      {p.description[lang] && <div className="small muted product-desc">{p.description[lang]}</div>}
                      <div className="product-foot">
                        <div>
                          <Money value={p.price} className="product-price" />
                          <div className={`small ${out ? "text-danger" : "muted"}`}>
                            {out ? t("shop.out") : t("shop.in_stock", { n: p.stock })}
                          </div>
                        </div>
                        {!out &&
                          (qty ? (
                            <Stepper value={qty} max={p.stock} onChange={(v) => setCartQty(p.id, Math.min(v, p.stock))} />
                          ) : (
                            <button className="add-btn" onClick={() => { haptic(); setCartQty(p.id, 1); }} aria-label={t("shop.add")}>
                              <Plus size={20} />
                            </button>
                          ))}
                      </div>
                    </div>
                  </Card>
                );
              })}
            </div>
          ) : (
            <Empty text={t("shop.empty")} />
          )
        }
      </Async>
      {count > 0 && (
        <button className="cart-fab" onClick={() => nav("/cart")}>
          <ShoppingCart size={20} />
          <span>{t("cart.title")} · {count}</span>
          <strong>{money(total, t)}</strong>
        </button>
      )}
    </Layout>
  );
}

// ---- client: cart & checkout ------------------------------------------------------------

export function CartPage() {
  const { t, lang, cart, setCartQty, clearCart } = useApp();
  const nav = useNavigate();
  const state = useLoad<Product[]>("/api/products");
  const { busy, run } = useAction();
  const [comment, setComment] = useState("");

  const lines = useMemo(
    () => (state.data || []).filter((p) => cart[p.id]).map((p) => ({ p, qty: Math.min(cart[p.id], p.stock) })),
    [state.data, cart],
  );
  const total = lines.reduce((s, l) => s + l.qty * l.p.price, 0);

  const checkout = async () => {
    const order = await run(
      () => api.post<Order>("/api/shop/orders", { items: lines.filter((l) => l.qty > 0).map((l) => ({ product_id: l.p.id, qty: l.qty })), comment }),
      t("cart.sent"),
    );
    if (order) {
      clearCart();
      nav(`/orders/${order.id}`, { replace: true });
    }
  };

  return (
    <Layout title={t("cart.title")}>
      <Async state={state}>
        {() =>
          lines.length ? (
            <div className="narrow stack">
              <Card className="list">
                {lines.map(({ p, qty }) => (
                  <div key={p.id} className="row cart-row">
                    <ProductImage product={p} size="sm" />
                    <div className="grow min0">
                      <div className="strong">{p.name[lang]}</div>
                      <div className="small muted">
                        <Money value={p.price} /> × {qty}
                      </div>
                    </div>
                    <div className="cart-right">
                      <Money value={p.price * qty} className="strong" />
                      <Stepper value={qty} max={p.stock} onChange={(v) => setCartQty(p.id, Math.min(v, p.stock))} />
                    </div>
                  </div>
                ))}
              </Card>
              <Field label={t("cart.comment")} hint={t("common.optional")}>
                <textarea className="input" rows={2} maxLength={2000} placeholder={t("cart.comment_ph")} value={comment} onChange={(e) => setComment(e.target.value)} />
              </Field>
              <Card className="cart-total">
                <span>{t("cart.total")}</span>
                <Money value={total} className="price" />
              </Card>
              <p className="small muted">{t("cart.note")}</p>
              <Button block className="big-cta" loading={busy} disabled={total <= 0} onClick={checkout}>
                {t("cart.checkout")}
              </Button>
            </div>
          ) : (
            <div className="narrow stack">
              <Empty text={t("cart.empty")} icon={<ShoppingCart size={24} />} />
              <Button block variant="secondary" onClick={() => nav("/shop")}>
                {t("cart.to_shop")}
              </Button>
            </div>
          )
        }
      </Async>
    </Layout>
  );
}

// ---- admin: products ----------------------------------------------------------------------

export function AdminProductsPage() {
  const { t, lang } = useApp();
  const state = useLoad<Product[]>("/api/products");
  const [editing, setEditing] = useState<Product | "new" | null>(null);

  return (
    <Layout
      title={t("nav.shop")}
      actions={
        <Button className="btn-sm" icon={<PackagePlus size={16} />} onClick={() => setEditing("new")}>
          {t("shop.add_product")}
        </Button>
      }
    >
      <Async state={state}>
        {(products) =>
          products.length ? (
            <Card className="list">
              {products.map((p) => (
                <div key={p.id} className="row row-click" onClick={() => setEditing(p)} role="button">
                  <ProductImage product={p} size="sm" />
                  <div className="grow min0">
                    <div className="strong clamp2">{p.name[lang]}</div>
                    <div className="badges">
                      <Badge tone={p.stock > 0 ? "success" : "danger"}>{t("shop.stock_n", { n: p.stock })}</Badge>
                      {!p.is_active && (
                        <Badge tone="neutral">
                          <EyeOff size={12} /> {t("shop.hidden")}
                        </Badge>
                      )}
                    </div>
                  </div>
                  <Money value={p.price} className="row-amount" />
                  <Pencil size={16} className="row-chevron" />
                </div>
              ))}
            </Card>
          ) : (
            <Empty text={t("shop.empty")} />
          )
        }
      </Async>
      {editing && (
        <ProductSheet
          product={editing === "new" ? null : editing}
          onClose={() => setEditing(null)}
          onSaved={() => {
            setEditing(null);
            state.reload();
          }}
        />
      )}
    </Layout>
  );
}

const FORM_LANGS: { value: Lang; label: string }[] = [
  { value: "ru", label: "RU" },
  { value: "uz", label: "UZ" },
  { value: "en", label: "EN" },
];

function ProductSheet({ product, onClose, onSaved }: { product: Product | null; onClose(): void; onSaved(): void }) {
  const { t } = useApp();
  const { busy, run } = useAction();
  const [lang, setLang] = useState<Lang>("ru");
  const [fields, setFields] = useState<Record<string, string>>(product?.raw || {});
  const [price, setPrice] = useState(product ? groupDigits(String(product.price)) : "");
  const [stock, setStock] = useState(product ? String(product.stock) : "");
  const [active, setActive] = useState(product?.is_active ?? true);
  const [photo, setPhoto] = useState<File | null>(null);
  const [removePhoto, setRemovePhoto] = useState(false);
  const set = (k: string, v: string) => setFields({ ...fields, [k]: v });
  const priceValue = parseAmount(price);
  const stockValue = parseInt(stock || "0", 10);
  const valid = !!(fields.name_ru || "").trim() && priceValue > 0 && stockValue >= 0;

  const save = async () => {
    const form = new FormData();
    for (const k of ["name_ru", "name_uz", "name_en", "description_ru", "description_uz", "description_en"]) form.append(k, fields[k] || "");
    form.append("price", String(priceValue));
    form.append("stock", String(stockValue));
    form.append("is_active", String(active));
    form.append("remove_photo", String(removePhoto));
    if (photo) form.append("photo", photo);
    const ok = await run(() => api.form(product ? `/api/products/${product.id}` : "/api/products", form), t("shop.saved"));
    if (ok) onSaved();
  };

  return (
    <Sheet title={product ? t("shop.edit_product") : t("shop.add_product")} onClose={onClose}>
      <div className="stack">
        <label className="photo-pick">
          {photo ? (
            <img src={URL.createObjectURL(photo)} alt="" />
          ) : product && product.photo_id && !removePhoto ? (
            <ProductImage product={product} />
          ) : (
            <span className="photo-empty">
              <ImagePlus size={26} />
              {t("shop.photo")}
            </span>
          )}
          <input type="file" accept="image/*" hidden onChange={(e) => { setPhoto(e.target.files?.[0] || null); setRemovePhoto(false); }} />
        </label>
        {(photo || (product?.photo_id && !removePhoto)) && (
          <button type="button" className="link small" onClick={() => { setPhoto(null); setRemovePhoto(true); }}>
            {t("shop.remove_photo")}
          </button>
        )}

        <Segmented value={lang} onChange={setLang} options={FORM_LANGS} />
        <Field label={t("shop.f.name")} required={lang === "ru"} hint={lang !== "ru" ? t("shop.f.fallback") : undefined}>
          <input className="input" maxLength={255} value={fields[`name_${lang}`] || ""} onChange={(e) => set(`name_${lang}`, e.target.value)} />
        </Field>
        <Field label={t("shop.f.description")} hint={t("common.optional")}>
          <textarea className="input" rows={2} maxLength={2000} value={fields[`description_${lang}`] || ""} onChange={(e) => set(`description_${lang}`, e.target.value)} />
        </Field>

        <div className="two-cols">
          <Field label={t("shop.f.price")} required>
            <input className="input" inputMode="numeric" value={price} onChange={(e) => setPrice(groupDigits(e.target.value))} />
          </Field>
          <Field label={t("shop.f.stock")} required>
            <input className="input" inputMode="numeric" value={stock} onChange={(e) => setStock(e.target.value.replace(/\D/g, "").slice(0, 7))} />
          </Field>
        </div>
        <Segmented
          value={active ? "on" : "off"}
          onChange={(v) => setActive(v === "on")}
          options={[
            { value: "on", label: t("shop.visible") },
            { value: "off", label: t("shop.hidden") },
          ]}
        />
        <Button block loading={busy} disabled={!valid} onClick={save}>
          {t("common.save")}
        </Button>
      </div>
    </Sheet>
  );
}
