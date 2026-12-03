import { ChevronLeft, ChevronRight, CreditCard, FileText } from "lucide-react";
import { useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import type { CalendarData } from "../api";
import { useApp } from "../app";
import { money } from "../format";
import { Async, Card, Empty, WorkBadge, useLoad } from "./ui";

function todayTashkent() {
  const s = new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Tashkent" }).format(new Date());
  const [y, m, d] = s.split("-").map(Number);
  return { y, m, d };
}

export function CalendarView({ companyId, showCompany }: { companyId?: number | null; showCompany?: boolean }) {
  const { t, orderTitle } = useApp();
  const nav = useNavigate();
  const today = todayTashkent();
  const [ym, setYm] = useState({ y: today.y, m: today.m });
  const [day, setDay] = useState<number>(today.d);
  const q = `/api/calendar?year=${ym.y}&month=${ym.m}${companyId ? `&company_id=${companyId}` : ""}`;
  const state = useLoad<CalendarData>(q);

  const shift = (delta: number) => {
    let m = ym.m + delta;
    let y = ym.y;
    if (m < 1) [m, y] = [12, y - 1];
    if (m > 12) [m, y] = [1, y + 1];
    setYm({ y, m });
    setDay(y === today.y && m === today.m ? today.d : 1);
  };

  const byDay = useMemo(() => {
    const map: Record<number, CalendarData["events"]> = {};
    for (const e of state.data?.events || []) {
      const d = parseInt(e.at.slice(8, 10), 10);
      (map[d] ||= []).push(e);
    }
    return map;
  }, [state.data]);

  const first = new Date(Date.UTC(ym.y, ym.m - 1, 1)).getUTCDay(); // 0=Sun
  const offset = (first + 6) % 7; // Monday first
  const days = new Date(Date.UTC(ym.y, ym.m, 0)).getUTCDate();
  const cells: (number | null)[] = [...Array(offset).fill(null), ...Array.from({ length: days }, (_, i) => i + 1)];
  while (cells.length % 7) cells.push(null);
  const isToday = (d: number) => ym.y === today.y && ym.m === today.m && d === today.d;
  const dayEvents = byDay[day] || [];

  return (
    <div className="calendar-wrap">
      <Card className="calendar">
        <div className="cal-head">
          <button className="icon-btn" onClick={() => shift(-1)} aria-label="prev">
            <ChevronLeft size={20} />
          </button>
          <strong>
            {t("months").split(",")[ym.m - 1]} {ym.y}
          </strong>
          <button className="icon-btn" onClick={() => shift(1)} aria-label="next">
            <ChevronRight size={20} />
          </button>
        </div>
        <div className="cal-grid">
          {t("weekdays").split(",").map((w) => (
            <div key={w} className="cal-wd">
              {w}
            </div>
          ))}
          {cells.map((d, i) =>
            d === null ? (
              <div key={i} />
            ) : (
              <button
                key={i}
                className={`cal-day ${d === day ? "selected" : ""} ${isToday(d) ? "today" : ""}`}
                onClick={() => setDay(d)}
              >
                <span>{d}</span>
                <span className="cal-dots">
                  {byDay[d]?.some((e) => e.type === "order") && <i className="dot-order" />}
                  {byDay[d]?.some((e) => e.type === "payment") && <i className="dot-payment" />}
                </span>
              </button>
            ),
          )}
        </div>
        <div className="cal-legend">
          <span>
            <i className="dot-order" /> {t("cal.order")}
          </span>
          <span>
            <i className="dot-payment" /> {t("cal.payment")}
          </span>
        </div>
      </Card>

      <div className="cal-side">
        <Async state={state}>
          {(data) => (
            <>
              <Card className="totals">
                <div className="muted small">{t("cal.month_totals")}</div>
                <div className="kv">
                  <span>{t("balance.ordered")}</span>
                  <strong>{money(data.totals.ordered, t)}</strong>
                </div>
                <div className="kv">
                  <span>{t("balance.paid")}</span>
                  <strong className="text-success">{money(data.totals.paid, t)}</strong>
                </div>
                <div className="kv">
                  <span>{t("balance.debt")}</span>
                  <strong className={data.totals.debt ? "text-danger" : ""}>{money(data.totals.debt, t)}</strong>
                </div>
              </Card>
              <h3 className="day-title">
                {String(day).padStart(2, "0")}.{String(ym.m).padStart(2, "0")}.{ym.y}
              </h3>
              {dayEvents.length === 0 ? (
                <Empty text={t("cal.no_events")} />
              ) : (
                <Card className="list">
                  {dayEvents.map((e, i) => (
                    <div key={i} className={`event event-${e.type} row row-click`} onClick={() => nav(`/orders/${e.order_id}`)}>
                      <span className={`event-icon event-icon-${e.type}`}>
                        {e.type === "order" ? <FileText size={18} /> : <CreditCard size={18} />}
                      </span>
                      <div className="grow">
                        <div className="strong">
                          {e.type === "order" ? t("cal.order") : t("cal.payment")} · {orderTitle(e)}
                        </div>
                        <div className="small muted">
                          {e.at.slice(11, 16)} · {t("order.number", { n: e.order_id })}
                          {showCompany && ` · ${e.company}`}
                        </div>
                      </div>
                      <div className="right">
                        {e.type === "payment" ? (
                          <strong className="text-success">+{money(e.amount, t)}</strong>
                        ) : (
                          <>
                            {e.price ? <strong>{money(e.price, t)}</strong> : null}
                            {e.work_status && <WorkBadge status={e.work_status} kind={e.kind} />}
                          </>
                        )}
                      </div>
                    </div>
                  ))}
                </Card>
              )}
            </>
          )}
        </Async>
      </div>
    </div>
  );
}
