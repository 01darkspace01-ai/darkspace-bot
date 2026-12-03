import { Check, CheckCircle2, CircleDollarSign, Flame, Handshake, MessageSquare, MessageSquareWarning, PackageCheck, Truck, Upload, X } from "lucide-react";
import { useMemo, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { api, type Company, type Order, type Payment } from "../api";
import { useApp } from "../app";
import { Layout } from "../components/Layout";
import { OrderRow } from "../components/OrderRow";
import {
  Async,
  Button,
  Card,
  Empty,
  Field,
  FilePicker,
  Files,
  ReceiptBadge,
  Section,
  ServiceIcon,
  Sheet,
  WorkBadge,
  PayBadge,
  Money,
  useAction,
  useLoad,
} from "../components/ui";
import { fmtDateTime, groupDigits, money, parseAmount } from "../format";
import { confirmDialog } from "../tg";

type Filter = "all" | "active" | "review" | "done" | "debt";

export function OrdersPage() {
  const { t, me } = useApp();
  const admin = me?.role === "main_admin";
  const [filter, setFilter] = useState<Filter>(admin ? "active" : "all");
  const [companyId, setCompanyId] = useState<string>("");
  const companies = useLoad<Company[]>(admin ? "/api/companies" : null);

  const query = useMemo(() => {
    const p = new URLSearchParams();
    if (filter === "active") p.set("status", "review,priced,in_progress,awaiting_confirmation");
    if (filter === "review") p.set("status", "review");
    if (filter === "done") p.set("status", "done");
    if (filter === "debt") p.set("payment", "unpaid,partial,checking");
    if (companyId) p.set("company_id", companyId);
    return `/api/orders?${p}`;
  }, [filter, companyId]);
  const state = useLoad<Order[]>(query);

  const filters: Filter[] = ["all", "active", "review", "done", "debt"];
  return (
    <Layout title={admin ? t("orders.title") : t("orders.my")}>
      <div className="toolbar">
        <div className="chips">
          {filters.map((f) => (
            <button key={f} className={`chip ${filter === f ? "active" : ""}`} onClick={() => setFilter(f)}>
              {f === "all" ? t("common.all") : t(`orders.f.${f}`)}
            </button>
          ))}
        </div>
        {admin && companies.data && (
          <select className="input select" value={companyId} onChange={(e) => setCompanyId(e.target.value)}>
            <option value="">{t("cal.all_companies")}</option>
            {companies.data.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>
        )}
      </div>
      <Async state={state}>
        {(orders) =>
          orders.length ? (
            <Card className="list">
              {orders.map((o) => (
                <OrderRow key={o.id} order={o} showCompany={admin} />
              ))}
            </Card>
          ) : (
            <Empty text={t("orders.empty")} />
          )
        }
      </Async>
    </Layout>
  );
}

export function OrderDetail() {
  const { id } = useParams();
  const { t, me, orderTitle, orderIcon, lang } = useApp();
  const nav = useNavigate();
  const admin = me?.role === "main_admin";
  const state = useLoad<Order>(`/api/orders/${id}`);
  const { busy, run } = useAction();
  const [sheet, setSheet] = useState<null | "price" | "pay" | "notdone" | "counter" | "cancel">(null);

  const act = async (fn: () => Promise<Order>, ok?: string) => {
    const o = await run(fn, ok);
    if (o) {
      state.setData(o);
      setSheet(null);
    }
  };
  const saved = (x: Order) => {
    state.setData(x);
    setSheet(null);
  };

  return (
    <Layout title={t("order.number", { n: id || "" })}>
      <Async state={state}>
        {(o) => {
          const product = o.kind === "product";
          const remaining = Math.max((o.price || 0) - o.paid, 0);
          const billable = ["in_progress", "awaiting_confirmation", "done"].includes(o.work_status);
          const canAdminCancel = admin && (product ? ["review", "in_progress"] : ["review", "priced", "negotiation"]).includes(o.work_status);
          const canClientCancel = !admin && product && o.work_status === "review";
          return (
            <div className="grid-2">
              <div className="stack">
                <Card>
                  <div className="order-head">
                    <span className="service-icon">
                      <ServiceIcon name={orderIcon(o)} size={24} />
                    </span>
                    <div className="grow min0">
                      <div className="strong">{product ? t("shop.order") : orderTitle(o)}</div>
                      <div className="small muted">
                        {t("order.number", { n: o.id })} · {fmtDateTime(o.created_at)}
                        {admin && o.company && (
                          <>
                            {" · "}
                            <a className="link" onClick={() => nav(`/companies/${o.company_id}`)}>
                              {o.company}
                            </a>
                          </>
                        )}
                      </div>
                    </div>
                  </div>
                  <div className="badges">
                    <WorkBadge status={o.work_status} kind={o.kind} />
                    <PayBadge status={o.payment_status} />
                    {o.urgency === "urgent" && !product && (
                      <span className="badge badge-danger">
                        <Flame size={12} /> {t("urgency.urgent")}
                      </span>
                    )}
                  </div>

                  {product && (
                    <div className="items">
                      {o.items.map((i, n) => (
                        <div className="item-line" key={n}>
                          <span className="item-icon">
                            <ServiceIcon name={i.icon} size={18} />
                          </span>
                          <span className="grow min0">
                            <span className="strong">{i.name[lang]}</span>
                            <span className="small muted">
                              {" "}
                              × {i.qty} · <Money value={i.price} />
                            </span>
                          </span>
                          <Money value={i.price * i.qty} className="strong" />
                        </div>
                      ))}
                    </div>
                  )}

                  <div className="price-line">
                    <span className="muted">{product ? t("cart.total") : t("order.price")}</span>
                    {o.price ? (
                      <strong className="price">
                        <Money value={o.price} />
                      </strong>
                    ) : (
                      <span className="muted">{t("order.no_price")}</span>
                    )}
                  </div>
                  {o.work_status === "negotiation" && o.client_offer ? (
                    <div className="offer-line">
                      <span>{admin ? t("nego.client_offers") : t("nego.your_offer")}</span>
                      <strong>
                        <Money value={o.client_offer} />
                      </strong>
                    </div>
                  ) : null}
                  {billable && o.price ? (
                    <>
                      <div className="progress">
                        <div style={{ width: `${Math.min(100, (o.paid / o.price) * 100)}%` }} />
                      </div>
                      <div className="kv small">
                        <span className="muted">{t("order.paid_of", { paid: money(o.paid, t), price: money(o.price, t) })}</span>
                        {remaining > 0 && <strong className="text-danger">{money(remaining, t)}</strong>}
                      </div>
                    </>
                  ) : null}
                  {o.admin_comment && !product && (
                    <div className="note">
                      <div className="small muted">{t("order.admin_comment")}</div>
                      {o.admin_comment}
                    </div>
                  )}
                  {o.decline_comment && o.work_status === "in_progress" && (
                    <div className="note note-warning">
                      <div className="small">
                        <MessageSquareWarning size={14} /> {t("order.decline_comment")}
                      </div>
                      {o.decline_comment}
                    </div>
                  )}
                </Card>

                {/* --- client actions --- */}
                {!admin && o.work_status === "review" && (
                  <Card className="notice">{product ? t("shop.waiting_confirm") : t("order.waiting_price")}</Card>
                )}
                {!admin && o.work_status === "priced" && (
                  <Card className="notice notice-plain">
                    <strong>{t("nego.question")}</strong>
                    <div className="actions actions-col">
                      <Button variant="success" icon={<Check size={18} />} loading={busy} onClick={() => act(() => api.post(`/api/orders/${o.id}/accept`))}>
                        {t("order.accept")} · {money(o.price, t)}
                      </Button>
                      <div className="actions-row">
                        <Button variant="secondary" icon={<MessageSquare size={18} />} disabled={busy} onClick={() => setSheet("counter")}>
                          {t("nego.counter")}
                        </Button>
                        <Button
                          variant="ghost"
                          icon={<X size={18} />}
                          disabled={busy}
                          onClick={async () => {
                            if (await confirmDialog(t("order.decline_confirm"))) act(() => api.post(`/api/orders/${o.id}/decline`));
                          }}
                        >
                          {t("order.decline")}
                        </Button>
                      </div>
                    </div>
                  </Card>
                )}
                {!admin && o.work_status === "negotiation" && <Card className="notice notice-warning">{t("nego.waiting_admin")}</Card>}
                {!admin && o.work_status === "awaiting_confirmation" && (
                  <Card className="notice notice-purple">
                    <strong>{product ? t("shop.received_question") : t("order.done_question")}</strong>
                    <div className="actions">
                      <Button variant="success" loading={busy} icon={<Check size={18} />} onClick={() => act(() => api.post(`/api/orders/${o.id}/confirm`, { ok: true }))}>
                        {product ? t("shop.received_yes") : t("order.done_yes")}
                      </Button>
                      <Button variant="secondary" disabled={busy} onClick={() => setSheet("notdone")}>
                        {t("order.done_no")}
                      </Button>
                    </div>
                  </Card>
                )}
                {!admin && billable && remaining > 0 && (
                  <Button block icon={<Upload size={18} />} onClick={() => setSheet("pay")}>
                    {t("order.pay")}
                  </Button>
                )}
                {canClientCancel && (
                  <Button block variant="ghost" icon={<X size={18} />} onClick={() => setSheet("cancel")}>
                    {t("order.cancel")}
                  </Button>
                )}

                {/* --- admin actions --- */}
                {admin && !product && o.work_status === "review" && (
                  <Button block icon={<CircleDollarSign size={18} />} onClick={() => setSheet("price")}>
                    {t("order.set_price")}
                  </Button>
                )}
                {admin && !product && o.work_status === "priced" && (
                  <>
                    <Card className="notice">{t("nego.waiting_client")}</Card>
                    <Button block variant="secondary" icon={<CircleDollarSign size={18} />} onClick={() => setSheet("price")}>
                      {t("order.change_price")}
                    </Button>
                  </>
                )}
                {admin && o.work_status === "negotiation" && o.client_offer && (
                  <Card className="notice notice-warning">
                    <strong>{t("nego.admin_question", { offer: money(o.client_offer, t), price: money(o.price, t) })}</strong>
                    <div className="actions actions-col">
                      <Button variant="success" icon={<Check size={18} />} loading={busy} onClick={() => act(() => api.post(`/api/orders/${o.id}/accept-counter`))}>
                        {t("nego.accept_client")} · {money(o.client_offer, t)}
                      </Button>
                      <Button variant="secondary" icon={<MessageSquare size={18} />} disabled={busy} onClick={() => setSheet("price")}>
                        {t("nego.admin_counter")}
                      </Button>
                    </div>
                  </Card>
                )}
                {admin && product && o.work_status === "review" && (
                  <Button block variant="success" icon={<PackageCheck size={18} />} loading={busy} onClick={() => act(() => api.post(`/api/orders/${o.id}/approve`), t("shop.confirmed"))}>
                    {t("shop.confirm")}
                  </Button>
                )}
                {admin && o.work_status === "in_progress" && (
                  <Button
                    block
                    variant="success"
                    icon={product ? <Truck size={18} /> : <CheckCircle2 size={18} />}
                    loading={busy}
                    onClick={async () => {
                      if (await confirmDialog(product ? t("shop.delivered_confirm") : t("order.mark_done_confirm")))
                        act(() => api.post(`/api/orders/${o.id}/complete`));
                    }}
                  >
                    {product ? t("shop.delivered") : t("order.mark_done")}
                  </Button>
                )}
                {admin && o.work_status === "awaiting_confirmation" && <Card className="notice notice-purple">{t("order.awaiting_client")}</Card>}
                {canAdminCancel && (
                  <Button block variant="ghost" icon={<X size={18} />} onClick={() => setSheet("cancel")}>
                    {t("order.cancel")}
                  </Button>
                )}
                {o.work_status === "cancelled" && (
                  <Card className="notice notice-neutral">
                    {o.cancelled_by === "admin" ? t("order.cancelled_admin") : product ? t("order.cancelled_client") : t("order.cancelled_note")}
                    {o.cancel_reason ? ` ${t("order.reject_reason")}: ${o.cancel_reason}` : ""}
                  </Card>
                )}

                {(o.description || !!o.files?.length) && (
                  <Section title={product ? t("cart.comment") : t("order.description_label")}>
                    <Card>
                      {o.description && <p className="pre">{o.description}</p>}
                      {!!o.files?.length && (
                        <>
                          <div className="small muted mt">{t("order.attachments")}</div>
                          <Files files={o.files} />
                        </>
                      )}
                    </Card>
                  </Section>
                )}
              </div>

              <div className="stack">
                {!product && !!o.offers?.length && (
                  <Section title={t("nego.title")} icon={<Handshake size={18} className="text-primary" />}>
                    <Card>
                      <Negotiation order={o} />
                    </Card>
                  </Section>
                )}
                <Section title={t("order.receipts")}>
                  {o.payments?.length ? (
                    <Card className="list">
                      {o.payments.map((p) => (
                        <ReceiptRow key={p.id} payment={p} onChanged={state.reload} />
                      ))}
                    </Card>
                  ) : (
                    <Empty text={t("order.no_receipts")} />
                  )}
                </Section>
                <Section title={t("order.history")}>
                  <Card>
                    <Timeline order={o} />
                  </Card>
                </Section>
              </div>

              {sheet === "price" && <PriceSheet order={o} onClose={() => setSheet(null)} onSaved={saved} />}
              {sheet === "pay" && <PaySheet order={o} remaining={remaining} onClose={() => setSheet(null)} onSaved={saved} />}
              {sheet === "notdone" && <NotDoneSheet order={o} onClose={() => setSheet(null)} onSaved={saved} />}
              {sheet === "counter" && <CounterSheet order={o} onClose={() => setSheet(null)} onSaved={saved} />}
              {sheet === "cancel" && <CancelSheet order={o} onClose={() => setSheet(null)} onSaved={saved} />}
            </div>
          );
        }}
      </Async>
    </Layout>
  );
}

/** Price negotiation as a short conversation: who offered what, and the agreement. */
function Negotiation({ order: o }: { order: Order }) {
  const { t } = useApp();
  const offers = o.offers || [];
  const agreed = offers.find((x) => x.result === "accepted");
  return (
    <div className="nego">
      {offers.map((x, i) => (
        <div key={i} className={`nego-step nego-${x.by}`}>
          <div className="nego-bubble">
            <div className="nego-who">{x.by === "admin" ? "DarkSpace" : o.company || t("nego.client")}</div>
            <Money value={x.amount} className="nego-amount" />
            {x.comment && <div className="nego-comment">{x.comment}</div>}
            <div className="nego-meta">
              {fmtDateTime(x.at)}
              {x.result && <span className={`nego-result r-${x.result}`}>{t(`nego.r.${x.result}`)}</span>}
            </div>
          </div>
        </div>
      ))}
      {agreed && (
        <div className="nego-agreed">
          <Handshake size={18} />
          <div>
            <strong>
              {t("nego.agreed")}: {money(agreed.amount, t)}
            </strong>
            <div className="small">
              {fmtDateTime(o.accepted_at)} · {o.agreed_by === "admin" ? t("nego.accepted_by_admin") : t("nego.accepted_by_client")}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

function Timeline({ order: o }: { order: Order }) {
  const { t } = useApp();
  const items: [string, string | null | undefined][] = [
    ["order.h.created", o.created_at],
    ["order.h.priced", o.price_set_at],
    ["order.h.accepted", o.accepted_at],
    ["order.h.cancelled", o.cancelled_at],
    ["order.h.completed", o.completed_at],
    ["order.h.confirmed", o.confirmed_at],
  ];
  return (
    <ul className="timeline">
      {items
        .filter(([, at]) => !!at)
        .map(([k, at]) => (
          <li key={k}>
            <span>{t(k)}</span>
            <span className="muted small">{fmtDateTime(at)}</span>
          </li>
        ))}
    </ul>
  );
}

export function ReceiptRow({ payment: p, onChanged, showOrder }: { payment: Payment; onChanged?: () => void; showOrder?: boolean }) {
  const { t, me } = useApp();
  const nav = useNavigate();
  const admin = me?.role === "main_admin";
  const { busy, run } = useAction();
  const [rejecting, setRejecting] = useState(false);
  const [reason, setReason] = useState("");

  return (
    <div className="receipt">
      <div className="receipt-main">
        <Files files={p.files} />
        <div className="grow min0">
          <div className="strong">{money(p.amount, t)}</div>
          <div className="small muted">
            {fmtDateTime(p.uploaded_at)}
            {showOrder && (
              <>
                {" · "}
                <a className="link" onClick={() => nav(`/orders/${p.order_id}`)}>
                  {t("receipts.for_order", { n: p.order_id })}
                </a>
                {p.company ? ` · ${p.company}` : ""}
              </>
            )}
          </div>
          {p.status === "rejected" && p.reject_reason && (
            <div className="small text-danger">
              {t("order.reject_reason")}: {p.reject_reason}
            </div>
          )}
        </div>
        <ReceiptBadge status={p.status} />
      </div>
      {admin && p.status === "pending" && (
        <div className="actions">
          <Button
            variant="success"
            loading={busy}
            icon={<Check size={18} />}
            onClick={async () => {
              if (await run(() => api.post(`/api/payments/${p.id}/approve`), t("receipts.approved"))) onChanged?.();
            }}
          >
            {t("receipts.approve")}
          </Button>
          <Button variant="secondary" disabled={busy} icon={<X size={18} />} onClick={() => setRejecting(true)}>
            {t("receipts.reject")}
          </Button>
        </div>
      )}
      {rejecting && (
        <Sheet title={t("receipts.reject")} onClose={() => setRejecting(false)}>
          <div className="stack">
            <textarea className="input" rows={3} placeholder={t("receipts.reason_ph")} value={reason} onChange={(e) => setReason(e.target.value)} />
            <Button
              variant="danger"
              block
              loading={busy}
              disabled={!reason.trim()}
              onClick={async () => {
                if (await run(() => api.post(`/api/payments/${p.id}/reject`, { reason }), t("receipts.rejected"))) {
                  setRejecting(false);
                  onChanged?.();
                }
              }}
            >
              {t("receipts.reject")}
            </Button>
          </div>
        </Sheet>
      )}
    </div>
  );
}

function PriceSheet({ order, onClose, onSaved }: { order: Order; onClose(): void; onSaved(o: Order): void }) {
  const { t } = useApp();
  const { busy, run } = useAction();
  const [price, setPrice] = useState(order.price ? groupDigits(String(order.price)) : "");
  const negotiating = order.work_status === "negotiation";
  const [comment, setComment] = useState(order.admin_comment || "");
  const value = parseAmount(price);
  return (
    <Sheet title={order.work_status === "negotiation" ? t("nego.admin_counter") : t("order.set_price")} onClose={onClose}>
      <div className="stack">
        <Field label={t("order.price")} required>
          <input className="input input-lg" inputMode="numeric" placeholder={t("order.price_ph")} value={price} onChange={(e) => setPrice(groupDigits(e.target.value))} autoFocus />
        </Field>
        <textarea className="input" rows={3} placeholder={t("order.price_comment_ph")} value={comment} onChange={(e) => setComment(e.target.value)} />
        <Button
          block
          loading={busy}
          disabled={value <= 0}
          onClick={async () => {
            const o = await run(() => api.post<Order>(`/api/orders/${order.id}/price`, { price: value, comment }));
            if (o) onSaved(o);
          }}
        >
          {negotiating ? t("nego.send") : t("order.set_price")} · {money(value, t)}
        </Button>
      </div>
    </Sheet>
  );
}

function PaySheet({ order, remaining, onClose, onSaved }: { order: Order; remaining: number; onClose(): void; onSaved(o: Order): void }) {
  const { t } = useApp();
  const { busy, run } = useAction();
  const [amount, setAmount] = useState(groupDigits(String(remaining)));
  const [files, setFiles] = useState<File[]>([]);
  const value = parseAmount(amount);
  return (
    <Sheet title={t("order.pay")} onClose={onClose}>
      <div className="stack">
        <p className="muted small">{t("order.pay_hint")}</p>
        <Field label={t("order.amount")} required>
          <input className="input input-lg" inputMode="numeric" value={amount} onChange={(e) => setAmount(groupDigits(e.target.value))} />
        </Field>
        <Field label={t("order.receipt_file")} required>
          <FilePicker files={files} onChange={setFiles} multiple={false} />
        </Field>
        <Button
          block
          loading={busy}
          disabled={value <= 0 || !files.length}
          onClick={async () => {
            const form = new FormData();
            form.append("amount", String(value));
            form.append("receipt", files[0]);
            const o = await run(() => api.form<Order>(`/api/orders/${order.id}/payments`, form), t("order.receipt_sent"));
            if (o) onSaved(o);
          }}
        >
          {t("order.send_receipt")}
        </Button>
      </div>
    </Sheet>
  );
}

function NotDoneSheet({ order, onClose, onSaved }: { order: Order; onClose(): void; onSaved(o: Order): void }) {
  const { t } = useApp();
  const { busy, run } = useAction();
  const [comment, setComment] = useState("");
  return (
    <Sheet title={t("order.done_question")} onClose={onClose}>
      <div className="stack">
        <textarea className="input" rows={4} placeholder={t("order.not_done_ph")} value={comment} onChange={(e) => setComment(e.target.value)} autoFocus />
        <Button
          block
          variant="secondary"
          loading={busy}
          disabled={!comment.trim()}
          onClick={async () => {
            const o = await run(() => api.post<Order>(`/api/orders/${order.id}/confirm`, { ok: false, comment }));
            if (o) onSaved(o);
          }}
        >
          {t("common.send")}
        </Button>
      </div>
    </Sheet>
  );
}

function CounterSheet({ order, onClose, onSaved }: { order: Order; onClose(): void; onSaved(o: Order): void }) {
  const { t } = useApp();
  const { busy, run } = useAction();
  const [amount, setAmount] = useState("");
  const [comment, setComment] = useState("");
  const value = parseAmount(amount);
  return (
    <Sheet title={t("nego.counter")} onClose={onClose}>
      <div className="stack">
        <p className="muted small">{t("nego.counter_hint", { price: money(order.price, t) })}</p>
        <Field label={t("nego.your_price")} required>
          <input className="input input-lg" inputMode="numeric" placeholder={t("order.price_ph")} value={amount} onChange={(e) => setAmount(groupDigits(e.target.value))} autoFocus />
        </Field>
        <textarea className="input" rows={3} placeholder={t("nego.comment_ph")} value={comment} onChange={(e) => setComment(e.target.value)} />
        <Button
          block
          loading={busy}
          disabled={value <= 0 || value === order.price}
          onClick={async () => {
            const o = await run(() => api.post<Order>(`/api/orders/${order.id}/counter`, { amount: value, comment }), t("nego.sent"));
            if (o) onSaved(o);
          }}
        >
          {t("nego.send")} · {money(value, t)}
        </Button>
      </div>
    </Sheet>
  );
}

function CancelSheet({ order, onClose, onSaved }: { order: Order; onClose(): void; onSaved(o: Order): void }) {
  const { t } = useApp();
  const { busy, run } = useAction();
  const [reason, setReason] = useState("");
  return (
    <Sheet title={t("order.cancel")} onClose={onClose}>
      <div className="stack">
        <textarea className="input" rows={3} placeholder={t("order.cancel_reason_ph")} value={reason} onChange={(e) => setReason(e.target.value)} />
        <Button
          block
          variant="danger"
          loading={busy}
          onClick={async () => {
            const o = await run(() => api.post<Order>(`/api/orders/${order.id}/cancel`, { reason }));
            if (o) onSaved(o);
          }}
        >
          {t("order.cancel")}
        </Button>
      </div>
    </Sheet>
  );
}
