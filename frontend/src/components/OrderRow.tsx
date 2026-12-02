import { CornerDownLeft, Flame } from "lucide-react";
import { useNavigate } from "react-router-dom";
import type { Order, Service } from "../api";
import { useApp } from "../app";
import { fmtDate } from "../format";
import { Money, PayBadge, Row, ServiceIcon, WorkBadge } from "./ui";

export function OrderRow({ order, showCompany }: { order: Order; showCompany?: boolean }) {
  const { t, services, lang } = useApp();
  const nav = useNavigate();
  const service: Service | undefined = services.find((s) => s.id === order.service_id);
  return (
    <Row onClick={() => nav(`/orders/${order.id}`)} className="order-row">
      <span className="row-icon">
        <ServiceIcon name={service?.icon || "circle-help"} />
      </span>
      <div className="grow min0">
        <div className="strong ellipsis">
          {service?.name[lang] || "—"}
          {order.urgency === "urgent" && <Flame size={14} className="text-danger inline-icon" />}
          {order.has_return && <CornerDownLeft size={14} className="text-warning inline-icon" />}
        </div>
        <div className="small muted ellipsis">
          {t("order.number", { n: order.id })} · {t("order.from", { date: fmtDate(order.created_at) })}
          {showCompany && order.company ? ` · ${order.company}` : ""}
        </div>
        <div className="or-bottom">
          <div className="badges">
            <WorkBadge status={order.work_status} />
            <PayBadge status={order.payment_status} />
          </div>
          {order.price ? (
            <div className="row-amount">
              <Money value={order.price} />
            </div>
          ) : null}
        </div>
      </div>
    </Row>
  );
}
