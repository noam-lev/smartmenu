"use client";

import { useCallback, useEffect, useState } from "react";

import OrderCard from "./OrderCard";
import OrderTicket from "./OrderTicket";
import type { OrdersMessages } from "@/lib/ordersI18n";
import { fetchOrders, setOrderStatus, type RestaurantOrder } from "@/lib/ownerOrdersApi";
import type { Locale } from "@/types/menu";

export default function OrderHistory({ slug, t, locale, rtl }: { slug: string; t: OrdersMessages; locale: Locale; rtl: boolean }) {
  const [orders, setOrders] = useState<RestaurantOrder[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [printing, setPrinting] = useState<RestaurantOrder | null>(null);
  const donePrinting = useCallback(() => setPrinting(null), []);

  const load = useCallback(
    () =>
      fetchOrders(slug, "history")
        .then((s) => setOrders(s.orders))
        .catch((e: Error) => setError(e.message)),
    [slug],
  );

  useEffect(() => {
    void load();
  }, [load]);

  return (
    <div>
      {error ? <p role="alert" className="mb-3 text-sm text-red-600">{error}</p> : null}
      {orders?.length === 0 ? <p className="text-sm text-zinc-400">{t.none}</p> : null}
      <div className="grid gap-3 md:grid-cols-3">
        {orders?.map((order) => (
          <OrderCard
            key={order.id}
            order={order}
            t={t}
            locale={locale}
            busy={false}
            onPrint={() => setPrinting(order)}
            onBlock={() => {}}
            onMove={(status) =>
              void setOrderStatus(slug, order.id, status).then(load).catch((e: Error) => setError(e.message))
            }
          />
        ))}
      </div>
      {printing ? <OrderTicket order={printing} t={t} rtl={rtl} onDone={donePrinting} /> : null}
    </div>
  );
}
