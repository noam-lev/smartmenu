"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import ItemBottomSheet from "@/components/ItemBottomSheet";
import { cartKey, type SelectedModifier } from "@/lib/cart";
import { fill, type OrdersMessages } from "@/lib/ordersI18n";
import { createStaffOrder } from "@/lib/ownerOrdersApi";
import { newUuid, toRequestLines } from "@/lib/ordersApi";
import { fetchDinerMenu } from "@/lib/menuApi";
import { resolveVariantPrice } from "@/lib/itemPricing";
import { useCartStore } from "@/store/cartStore";
import { addedTax } from "@/lib/tax";
import { formatCurrency } from "@/utils/currency";
import { getUiMessage } from "@/utils/i18n";
import type { Locale, MenuItem, SlimMenuPayload } from "@/types/menu";

type Props = { slug: string; t: OrdersMessages; locale: Locale; tableCount: number | null; initialTable?: number | null };

export default function WaiterOrder({ slug, t, locale, tableCount, initialTable }: Props) {
  const [menu, setMenu] = useState<SlimMenuPayload | null>(null);
  const [menuSlug, setMenuSlug] = useState<string | null>(null);
  const [selected, setSelected] = useState<MenuItem | null>(null);
  const [quantity, setQuantity] = useState(1);
  const [table, setTable] = useState(initialTable ? String(initialTable) : "");
  const summary = useRef<HTMLElement>(null);
  const [name, setName] = useState("");
  const [notes, setNotes] = useState("");
  const [message, setMessage] = useState<{ text: string; error: boolean } | null>(null);
  const [sending, setSending] = useState(false);
  const attempt = useRef<{ content: string; key: string } | null>(null);

  useEffect(() => {
    fetchDinerMenu(slug, locale, menuSlug)
      .then(setMenu)
      .catch((e: Error) => setMessage({ text: e.message, error: true }));
  }, [slug, locale, menuSlug]);

  // One draft per restaurant for the waiter, apart from any diner cart on this device.
  const scope = `staff:${cartKey(slug, "draft")}`;
  const lines = useCartStore((s) => s.cartsByRestaurant[scope]?.lines ?? null) ?? [];
  const total = useCartStore((s) => s.cartsByRestaurant[scope]?.totalPrice ?? 0);
  const { addOrMergeLine, setLineQuantity, clearCart } = useCartStore.getState();
  const currency = String(menu?.restaurant.settings?.currency ?? menu?.restaurant.currency ?? "ILS");
  const due = addedTax(total, menu?.restaurant.settings?.tax, currency, "")?.total ?? total;
  const closeSheet = useCallback(() => setSelected(null), []);

  function add(selections: SelectedModifier[]) {
    if (!selected) return;
    addOrMergeLine({
      restaurantSlug: scope,
      menuItemId: selected.id,
      variantId: selected.variants[0]?.id ?? "",
      quantity,
      name: selected.name,
      translations: selected.translations,
      variantPrice: resolveVariantPrice(selected),
      selections,
    });
    setMessage(null);
    closeSheet();
  }

  async function send() {
    const request = {
      lines: toRequestLines(lines),
      ...(table ? { table_number: Number(table) } : {}),
      name: name.trim(),
      notes: notes.trim(),
    };
    const content = JSON.stringify(request);
    if (attempt.current?.content !== content) attempt.current = { content, key: newUuid() };
    setSending(true);
    setMessage(null);
    try {
      const placed = await createStaffOrder(slug, { ...request, idempotency_key: attempt.current.key });
      attempt.current = null;
      clearCart(scope);
      setTable("");
      setName("");
      setNotes("");
      setMessage({ text: fill(t.sentNumber, placed.display_number), error: false });
    } catch (e) {
      setMessage({ text: (e as Error).message, error: true });
    } finally {
      setSending(false);
    }
  }

  const input = "w-full rounded-xl border border-zinc-200 bg-white px-3 py-2 text-base text-zinc-900";
  const chips = menu?.parallel_menus ?? [];

  return (
    <div className="grid gap-4 md:grid-cols-[1fr_22rem]">
      <div>
        {chips.length || menuSlug ? (
          <div className="mb-3 flex flex-wrap gap-2">
            {menuSlug ? (
              <button type="button" onClick={() => setMenuSlug(null)} className="rounded-full border border-zinc-200 bg-white px-4 py-2 text-sm font-semibold">
                {menu?.scheduled_menu?.name ?? "←"}
              </button>
            ) : null}
            {chips.map((chip) => (
              <button key={chip.id} type="button" onClick={() => setMenuSlug(chip.slug)} className="rounded-full border border-zinc-200 bg-white px-4 py-2 text-sm font-semibold">
                {chip.name}
              </button>
            ))}
          </div>
        ) : null}
        {menu?.menu.categories.map((category) => (
          <section key={category.id} className="mb-4">
            <h2 className="mb-2 text-sm font-bold text-zinc-700">{category.name}</h2>
            <div className="grid grid-cols-2 gap-2 lg:grid-cols-3">
              {category.items.filter((item) => item.is_available !== false).map((item) => (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => {
                    setQuantity(1);
                    setSelected(item as MenuItem);
                  }}
                  className="min-h-[64px] rounded-2xl border border-zinc-200 bg-white p-3 text-start shadow-sm active:scale-[0.99]"
                >
                  <span className="block text-sm font-semibold text-zinc-900">{item.name}</span>
                  <span className="text-sm text-zinc-500">{formatCurrency(resolveVariantPrice(item as MenuItem), currency, locale)}</span>
                </button>
              ))}
            </div>
          </section>
        ))}
      </div>

      <aside ref={summary} className="h-fit space-y-2 rounded-2xl border border-zinc-200 bg-white p-3 shadow-sm md:sticky md:top-3">
        <h2 className="text-base font-semibold text-zinc-900">{t.newOrder}</h2>
        {lines.length === 0 ? <p className="text-sm text-zinc-400">{t.emptyOrder}</p> : null}
        {lines.map((line) => (
          <div key={line.lineId} className="flex items-center justify-between gap-2 text-sm">
            <div className="min-w-0">
              <p className="truncate font-semibold text-zinc-900">{line.name}</p>
              {line.selections.length ? <p className="truncate text-xs text-zinc-500">{line.selections.map((s) => s.optionName).join(", ")}</p> : null}
            </div>
            <div className="flex shrink-0 items-center gap-2">
              <button type="button" aria-label="-" onClick={() => setLineQuantity(scope, line.lineId, line.quantity - 1)} className="h-9 w-9 rounded-full border border-zinc-200">−</button>
              <span className="w-5 text-center tabular-nums">{line.quantity}</span>
              <button type="button" aria-label="+" onClick={() => setLineQuantity(scope, line.lineId, line.quantity + 1)} className="h-9 w-9 rounded-full border border-zinc-200">+</button>
            </div>
          </div>
        ))}
        <input type="number" min={1} max={tableCount ?? 9999} inputMode="numeric" className={input} placeholder={t.tableField} aria-label={t.tableField} value={table} onChange={(e) => setTable(e.target.value)} />
        <input className={input} maxLength={40} placeholder={t.nameField} aria-label={t.nameField} value={name} onChange={(e) => setName(e.target.value)} />
        <input className={input} maxLength={300} placeholder={t.notes} aria-label={t.notes} value={notes} onChange={(e) => setNotes(e.target.value)} />
        {message ? <p role="status" className={`text-sm font-semibold ${message.error ? "text-red-600" : "text-emerald-700"}`}>{message.text}</p> : null}
        <button type="button" disabled={!lines.length || sending} onClick={() => void send()} className="flex min-h-[48px] w-full items-center justify-center gap-2 rounded-2xl bg-zinc-900 font-semibold text-white disabled:bg-zinc-300">
          <span>{t.sendKitchen}</span>
          {lines.length ? <span className="tabular-nums">{formatCurrency(due, currency, locale)}</span> : null}
        </button>
      </aside>

      {lines.length ? (
        <button type="button" onClick={() => summary.current?.scrollIntoView({ behavior: "smooth" })}
          className="fixed inset-x-4 bottom-[68px] z-20 flex min-h-[48px] items-center justify-between rounded-2xl bg-zinc-900 px-4 font-semibold text-white shadow-lg md:hidden">
          <span>{t.viewOrder}</span>
          <span className="tabular-nums">{formatCurrency(due, currency, locale)}</span>
        </button>
      ) : null}

      <ItemBottomSheet
        key={selected?.id ?? "closed"}
        selectedItem={selected}
        isUpsellStep={false}
        quantity={quantity}
        locale={locale}
        currency={currency}
        labels={{
          quantity: getUiMessage("quantity", locale),
          addToOrder: getUiMessage("addToOrder", locale),
          suggestedAddon: getUiMessage("suggestedAddon", locale),
          noThanks: getUiMessage("noThanks", locale),
          add: getUiMessage("add", locale),
        }}
        onClose={closeSheet}
        onQuantityChange={setQuantity}
        onPrimaryAdd={add}
        onUpsellDecision={closeSheet}
      />
    </div>
  );
}
