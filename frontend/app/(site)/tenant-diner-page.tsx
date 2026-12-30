"use client";

import { useCallback, useEffect, useMemo, useRef, useState, useSyncExternalStore } from "react";
import { useShallow } from "zustand/react/shallow";
import { CircleUser, Loader2, LogOut } from "lucide-react";
import CartSummarySheet from "../../components/CartSummarySheet";
import { CategorySectionHeader } from "../../components/CategorySectionHeader";
import LanguageMenu from "../../components/LanguageMenu";
import OwnerDrawer from "../../components/diner/OwnerDrawer";
import OwnerMenuButton from "../../components/diner/OwnerMenuButton";
import ItemBottomSheet from "../../components/ItemBottomSheet";
import MenuItemCard from "../../components/MenuItemCard";
import { useStaffMenu } from "@/hooks/useStaffMenu";
import MenuSwitcher from "../../components/diner/MenuSwitcher";
import CallStaffBar from "../../components/diner/CallStaffBar";
import OrderCheckout from "../../components/diner/OrderCheckout";
import StaffCheckout from "../../components/diner/StaffCheckout";
import { useStaffMode } from "@/hooks/useStaffMode";
import { fill, ordersMessages } from "@/lib/ordersI18n";
import { staffQuery, waiterPath } from "@/lib/staffMode";
import { addedTax } from "../../lib/tax";
import OrderStatusBanner from "../../components/diner/OrderStatusBanner";
import SocialLinksFooter from "../../components/SocialLinksFooter";
import { parseSocialLinksForDisplay } from "../../lib/socialLinks";
import { useDinerBeacon } from "@/hooks/useDinerBeacon";
import { useAuthUser } from "../../hooks/useAuthUser";
import { useTenantLocale } from "../../context/TenantLocaleContext";
import { useMenuData } from "../../hooks/useMenuData";
import { useOwnerDrawerQueryParam } from "../../hooks/useOwnerDrawerQueryParam";
import { useStaffMember } from "../../hooks/useStaffMember";
import { useOwnerRestaurants } from "../../hooks/useOwnerRestaurants";
import { mergeRestaurantSettingsIntoPayload } from "../../lib/mergeRestaurantSettings";
import { tenantHref } from "../../lib/tenantLocale";
import { useCartStore } from "../../store/cartStore";
import { createClient as createSupabaseBrowserClient } from "../../utils/supabase/client";
import { cartKey, type SelectedModifier } from "../../lib/cart";
import { resolveVariantPrice, sizeName } from "../../lib/itemPricing";
import type { MenuCategory, MenuItem, SlimMenuPayload, UpsellRule } from "../../types/menu";
import { formatCurrency } from "../../utils/currency";
import { getClientOrigin } from "@/lib/siteUrl";
import {
  getLocalizedText,
  getUiMessage,
  getUiTemplate,
  isRtlLocale,
} from "../../utils/i18n";
import { menuPath } from "@/lib/menuPath";
import { dinerChannel, parseTableNumber, tableQuery } from "@/lib/ordering";
import { rememberOrder, rememberedOrders, type PlacedOrder, forgetOrder } from "@/lib/ordersApi";

type DinerPageProps = {
  restaurantSlug?: string;
  /** Menu segment from the URL; replaced in place when the menu's real slug differs. */
  menuSlug?: string;
  initialUserId?: string | null;
};

export function TenantDinerPage({
  restaurantSlug = "yossis-hummus",
  menuSlug,
  initialUserId = null,
}: DinerPageProps) {
  const [activeCategoryId, setActiveCategoryId] = useState("");
  const { locale, setLocale, isRtl, supportedLocales } = useTenantLocale();
  const handleMenuLoaded = useCallback((data: SlimMenuPayload) => {
    const sortedCategories = [...data.menu.categories].sort(
      (a, b) => a.sort_order - b.sort_order,
    );
    setActiveCategoryId(sortedCategories[0]?.id ?? "");
  }, []);
  const { userId, isLoading: isAuthLoading } = useAuthUser(initialUserId);
  const {
    menuPayload: publicPayload,
    isMenuLoading,
    menuError,
    requestedLang,
  } = useMenuData(
    restaurantSlug,
    { onMenuLoaded: handleMenuLoaded },
    menuSlug,
  );
  // Team members also get the hidden dishes, shown pale and not orderable.
  const menuPayload = useStaffMenu(publicPayload, restaurantSlug, userId ?? null, requestedLang, menuSlug);
  const actualMenuSlug = menuPayload?.menu.slug;
  // The address bar keeps the URL the diner arrived on. Old links, QR codes and "current"
  // follow the schedule, so rewriting them to the menu shown now would pin it for later visits.
  const categories = useMemo(
    () =>
      menuPayload
        ? [...menuPayload.menu.categories].sort((a, b) => a.sort_order - b.sort_order)
        : [],
    [menuPayload],
  );
  const itemAvailabilityById = useMemo(() => {
    const map = new Map<string, boolean>();
    for (const category of categories) {
      for (const item of category.items) {
        map.set(item.id, item.is_available && item.is_visible !== false);
      }
    }
    return map;
  }, [categories]);

  const sectionRefs = useRef<Record<string, HTMLElement | null>>({});
  const [selectedItem, setSelectedItem] = useState<MenuItem | null>(null);
  const [quantity, setQuantity] = useState(1);
  const [isUpsellStep, setIsUpsellStep] = useState(false);
  const [activeUpsellRule, setActiveUpsellRule] = useState<UpsellRule | null>(null);
  const [isCartSheetOpen, setIsCartSheetOpen] = useState(false);
  const [cartSheetSession, setCartSheetSession] = useState(0);
  const [sentNumber, setSentNumber] = useState<number | null>(null);
  const [isOwnerDrawerOpen, setIsOwnerDrawerOpen] = useState(false);
  const [menuPayloadState, setMenuPayloadState] = useState(menuPayload);

  useEffect(() => {
    setMenuPayloadState(menuPayload);
  }, [menuPayload]);

  const { restaurants, isLoading: isOwnerLoading } = useOwnerRestaurants(userId, restaurantSlug);
  const hasRestaurants = restaurants.length > 0;
  const member = useStaffMember(restaurantSlug, hasRestaurants ? null : userId ?? null);
  useOwnerDrawerQueryParam(setIsOwnerDrawerOpen, Boolean(userId && (hasRestaurants || member)));
  // Signed-in people are owners and staff: their own visits are not counted.
  const record = useDinerBeacon(restaurantSlug, menuPayload?.menu.id, locale, !isAuthLoading && !userId);

  const hasMounted = useSyncExternalStore(
    () => () => {},
    () => true,
    () => false,
  );

  const tableNumber = useSyncExternalStore(
    () => () => {},
    () => parseTableNumber(window.location.search),
    () => null,
  );
  // Waiter mode: ordering is open to staff even where diners only read the menu.
  const staff = useStaffMode(restaurantSlug, userId ?? null);
  const staffT = ordersMessages(locale);
  // Null = view-only menu: no add buttons and no cart.
  const orderChannel = staff.requested ? null : dinerChannel(menuPayload?.ordering, tableNumber);
  const canOrder = staff.context !== null || orderChannel !== null;

  // The orders being followed; undefined = not read from this phone's storage yet.
  const [placedTokens, setPlacedTokens] = useState<string[] | undefined>(undefined);
  const trackedOrders = placedTokens ?? (hasMounted ? rememberedOrders(restaurantSlug) : []);
  const dismissOrder = useCallback(
    (token: string) => setPlacedTokens(forgetOrder(restaurantSlug, token)),
    [restaurantSlug],
  );

  // One cart per menu: a diner who moves to another menu keeps each cart apart.
  const dinerScope = menuPayload ? cartKey(restaurantSlug, menuPayload.menu.id) : restaurantSlug;
  // A waiter's draft never mixes with a diner cart on the same device.
  const cartScope = staff.requested ? `staff:${dinerScope}` : dinerScope;
  const { addOrMergeLine, addSelection, cartBucket, setLineQuantity, removeLine, clearCart, syncCartLifecycle } =
    useCartStore(
      useShallow((state) => ({
        addOrMergeLine: state.addOrMergeLine,
        addSelection: state.addSelection,
        cartBucket: state.cartsByRestaurant[cartScope],
        setLineQuantity: state.setLineQuantity,
        removeLine: state.removeLine,
        clearCart: state.clearCart,
        syncCartLifecycle: state.syncCartLifecycle,
      })),
    );
  const menuLastUpdated = menuPayload?.menu.last_updated;
  const cartLines = cartBucket?.lines ?? [];
  const totalItems = cartBucket?.totalItems ?? 0;
  const totalPrice = cartBucket?.totalPrice ?? 0;

  useEffect(() => {
    syncCartLifecycle(cartScope, menuLastUpdated);
  }, [cartScope, menuLastUpdated, syncCartLifecycle, totalItems]);

  useEffect(() => {
    const handleVisibilityChange = () => {
      if (document.visibilityState !== "visible") {
        return;
      }
      syncCartLifecycle(cartScope, menuLastUpdated);
    };

    document.addEventListener("visibilitychange", handleVisibilityChange);
    return () => document.removeEventListener("visibilitychange", handleVisibilityChange);
  }, [cartScope, menuLastUpdated, syncCartLifecycle, totalItems]);
  const cartItems = useMemo(() => cartLines, [cartLines]);
  const socialLinks = useMemo(
    () => parseSocialLinksForDisplay(menuPayload?.restaurant.settings),
    [menuPayload?.restaurant.settings],
  );
  const hasSocialFooter = socialLinks.length > 0 && !staff.requested;
  const mainBottomPaddingClass =
    hasSocialFooter && canOrder && totalItems > 0
      ? "pb-40"
      : hasSocialFooter
        ? "pb-20"
        : canOrder && totalItems > 0
          ? "pb-24"
          : "pb-4";
  const cartBottomClass = hasSocialFooter
    ? "bottom-[calc(3.5rem+0.75rem+env(safe-area-inset-bottom,0px))]"
    : "bottom-4";

  const [isLoggingIn, setIsLoggingIn] = useState(false);

  const handleOwnerLogin = async () => {
    if (isLoggingIn) return;
    setIsLoggingIn(true);
    const supabase = createSupabaseBrowserClient();
    const redirectUrl = new URL("/auth/callback", getClientOrigin());
    redirectUrl.searchParams.set(
      "next",
      tenantHref(menuPath(restaurantSlug, actualMenuSlug), locale),
    );
    // On success the browser navigates to Google; keep the spinner until then.
    const { error } = await supabase.auth.signInWithOAuth({
      provider: "google",
      options: { redirectTo: redirectUrl.toString() },
    });
    if (error) setIsLoggingIn(false);
  };

  const handleSignOut = async () => {
    const supabase = createSupabaseBrowserClient();
    await supabase.auth.signOut();
    setIsOwnerDrawerOpen(false);
    window.location.reload();
  };

  const handleOwnerSettingsSaved = (settings: Record<string, unknown>) => {
    setMenuPayloadState((prev) =>
      prev ? mergeRestaurantSettingsIntoPayload(prev, settings) : prev,
    );
  };

  const upsellRule = isUpsellStep ? activeUpsellRule ?? undefined : undefined;
  const currency = menuPayload?.restaurant?.currency || "USD";
  const tax = addedTax(totalPrice, menuPayload?.restaurant.settings?.tax, currency, getUiMessage("taxLabel", locale));
  const restaurantName = menuPayload
    ? getLocalizedText(menuPayload.restaurant, "name", locale)
    : "";
  const menuName = menuPayload
    ? getLocalizedText(menuPayload.menu, "name", locale)
    : "";

  const closeSheet = () => {
    setSelectedItem(null);
    setIsUpsellStep(false);
    setActiveUpsellRule(null);
    setQuantity(1);
  };

  const openItemSheet = (item: MenuItem) => {
    if (!item.is_available || item.is_visible === false) {
      return;
    }

    record("item_opened", { item_id: item.id });
    setSelectedItem(item);
    setIsUpsellStep(false);
    setActiveUpsellRule(null);
    setQuantity(1);
  };

  useEffect(() => {
    const sections = categories
      .map((category) => sectionRefs.current[category.id])
      .filter((element): element is HTMLElement => Boolean(element));

    if (!sections.length) {
      return;
    }

    const observer = new IntersectionObserver(
      (entries) => {
        const activeEntry = entries
          .filter((entry) => entry.isIntersecting)
          .sort((a, b) => b.intersectionRatio - a.intersectionRatio)[0];

        if (!activeEntry) {
          return;
        }

        const nextCategoryId =
          activeEntry.target.getAttribute("data-category-id") ?? "";
        if (nextCategoryId) {
          setActiveCategoryId(nextCategoryId);
          record("category_viewed", { category_id: nextCategoryId });
        }
      },
      {
        root: null,
        rootMargin: "-30% 0px -55% 0px",
        threshold: [0.1, 0.25, 0.5, 0.75],
      },
    );

    sections.forEach((section) => observer.observe(section));

    return () => observer.disconnect();
  }, [categories, record]);

  const handlePrimaryAdd = (selections: SelectedModifier[], variantId: string) => {
    if (!selectedItem) {
      return;
    }

    record("cart_item_added", { item_id: selectedItem.id });
    addOrMergeLine({
      restaurantSlug: cartScope,
      menuItemId: selectedItem.id,
      variantId,
      variantName: sizeName(selectedItem, variantId, locale),
      quantity,
      name: selectedItem.name,
      translations: selectedItem.translations,
      variantPrice: resolveVariantPrice(selectedItem, variantId),
      selections,
    });

    const rules = selectedItem.upsell_rules ?? [];
    if (!rules.length) {
      closeSheet();
      return;
    }

    const { hasItemInCart } = useCartStore.getState();
    const nextRule = rules.find(
      (rule) =>
        itemAvailabilityById.get(rule.offer_item_snapshot.id) === true &&
        !hasItemInCart(cartScope, rule.offer_item_snapshot.id),
    );

    if (nextRule) {
      setActiveUpsellRule(nextRule);
      setIsUpsellStep(true);
      return;
    }

    closeSheet();
  };

  const handleUpsellDecision = (accept: boolean) => {
    if (accept && activeUpsellRule) {
      const offerItemId = activeUpsellRule.offer_item_snapshot.id;
      if (itemAvailabilityById.get(offerItemId) === true) {
        // An offered dish with sizes is added in its smallest one.
        const offered = categories.flatMap((c) => c.items).find((i) => i.id === offerItemId);
        const variantId = offered?.variants[0]?.id ?? "";
        addSelection({
          restaurantSlug: cartScope,
          itemId: offerItemId,
          quantity: 1,
          name: activeUpsellRule.offer_item_snapshot.name,
          translations: activeUpsellRule.offer_item_snapshot.translations,
          displayUnitPrice:
            activeUpsellRule.discount_price ?? activeUpsellRule.offer_item_snapshot.price,
          variantId,
          variantName: offered ? sizeName(offered, variantId, locale) : undefined,
          upsell: true,
        });
      }
    }

    closeSheet();
  };

  const scrollToCategory = (category: MenuCategory) => {
    setActiveCategoryId(category.id);
    const sectionElement = sectionRefs.current[category.id];
    if (!sectionElement) {
      return;
    }

    const stickyNavOffset = staff.requested ? 104 : 56;
    const targetTop =
      sectionElement.getBoundingClientRect().top + window.scrollY - stickyNavOffset;

    window.scrollTo({
      top: targetTop,
      behavior: "smooth",
    });
  };

  const openCartSheet = () => {
    setSentNumber(null);
    setCartSheetSession((prev) => prev + 1);
    setIsCartSheetOpen(true);
  };

  const closeCartSheet = () => {
    setIsCartSheetOpen(false);
  };

  const handlePlaced = (order: PlacedOrder) => {
    setPlacedTokens(rememberOrder(restaurantSlug, order.order_token));
    clearCart(cartScope);
    closeCartSheet();
    window.scrollTo({ top: 0, behavior: "smooth" });
  };

  const handleStartOver = () => {
    clearCart(cartScope);
    closeCartSheet();
  };

  if (isMenuLoading) {
    return (
      <div className="flex min-h-[100dvh] items-center justify-center bg-zinc-50 px-6">
        <div className="w-full max-w-xs rounded-3xl bg-white p-6 text-center shadow-sm">
          <div className="mx-auto mb-4 h-10 w-10 animate-spin rounded-full border-4 border-zinc-200 border-t-zinc-900" />
          <p className="text-sm font-semibold text-zinc-900">
            {getUiMessage("loadingMenu", locale)}
          </p>
        </div>
      </div>
    );
  }

  if (menuError || !menuPayload) {
    return (
      <div className="flex min-h-[100dvh] items-center justify-center bg-zinc-50 px-6">
        <div className="w-full max-w-sm rounded-3xl bg-white p-6 text-center shadow-sm">
          <h1 className="text-lg font-bold text-zinc-900">
            {getUiMessage("menuUnavailable", locale)}
          </h1>
          <p className="mt-2 text-sm text-zinc-500">
            {menuError ?? getUiMessage("menuLoadFallback", locale)}
          </p>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-[100dvh] bg-zinc-50">
      <main className={`mx-auto max-w-md bg-white ${mainBottomPaddingClass}`}>
        <header className="border-b border-zinc-200">
          <div className={`w-full overflow-hidden bg-zinc-100 ${staff.requested ? "hidden" : "h-44"}`}>
            {menuPayload.restaurant.banner_url && !staff.requested ? (
              <img
                src={menuPayload.restaurant.banner_url}
                alt={`${restaurantName} banner`}
                className="h-full w-full object-cover"
              />
            ) : null}
          </div>
          <div className="px-4 pb-3 pt-4">
            <div className="flex items-center justify-between gap-3">
              <h1 className="min-w-0 flex-1 text-2xl font-bold text-zinc-900">
                {restaurantName}
              </h1>
              <div className="flex shrink-0 items-center gap-2">
              <LanguageMenu
                locale={locale}
                supportedLocales={supportedLocales}
                onLocaleChange={setLocale}
              />
              {hasMounted && (!staff.requested || hasRestaurants || member) ? (
                userId ? (
                  hasRestaurants || member ? (
                    <OwnerMenuButton
                      locale={locale}
                      onClick={() => setIsOwnerDrawerOpen(true)}
                    />
                  ) : (
                    <button
                      type="button"
                      onClick={() => void handleSignOut()}
                      className="inline-flex items-center justify-center rounded-full border border-zinc-300 bg-white p-2 text-zinc-700 shadow-sm transition-colors hover:border-red-200 hover:bg-red-50 hover:text-red-600"
                    >
                      <LogOut className="h-5 w-5" aria-hidden />
                    </button>
                  )
                ) : (
                  <button
                    type="button"
                    onClick={() => void handleOwnerLogin()}
                    disabled={isLoggingIn}
                    aria-busy={isLoggingIn}
                    className="inline-flex items-center justify-center rounded-full border border-zinc-300 bg-white p-2 text-zinc-700 shadow-sm disabled:opacity-70"
                  >
                    {isLoggingIn ? (
                      <Loader2 className="h-5 w-5 animate-spin" aria-hidden />
                    ) : (
                      <CircleUser className="h-5 w-5" aria-hidden />
                    )}
                  </button>
                )
              ) : null}
              </div>
            </div>
            <p className="mt-1 text-sm text-zinc-500">{menuName}</p>
          </div>
          <MenuSwitcher
            restaurantSlug={restaurantSlug}
            locale={locale}
            current={{ slug: menuPayload.menu.slug ?? "", name: menuName }}
            scheduled={menuPayload.scheduled_menu ?? null}
            parallel={menuPayload.parallel_menus ?? []}
            servedNow={menuPayload.served_now !== false}
            query={staff.requested ? staffQuery(tableNumber) : tableQuery(tableNumber)}
          />
        </header>

        {!staff.requested && tableNumber && menuPayload.ordering?.waiter_call ? (
          <CallStaffBar slug={restaurantSlug} tableNumber={tableNumber} locale={locale} />
        ) : null}

        {(staff.requested ? [] : trackedOrders).map((token) => (
          <OrderStatusBanner key={token} token={token} locale={locale} onClose={dismissOrder} />
        ))}

        <nav className="sticky top-0 z-20 border-b border-zinc-200 bg-white/95 px-3 py-2 backdrop-blur">
          {staff.requested ? (
            <div className="mb-2 flex items-center justify-between gap-2 rounded-xl bg-amber-100 px-3 py-2 text-sm text-amber-900">
              <span className="font-bold">
                {!hasMounted || (!staff.context && !staff.refused && userId)
                  ? staffT.staffMode
                  : staff.context
                    ? `${staffT.staffMode}${tableNumber ? ` · ${fill(staffT.table, tableNumber)}` : ""}`
                    : staffT.staffModeSignIn}
              </span>
              <a href={tenantHref(waiterPath(restaurantSlug, tableNumber), locale)} className="shrink-0 font-semibold underline">
                {staffT.waiterBack}
              </a>
            </div>
          ) : null}
          {staff.requested && sentNumber ? (
            <p role="status" className="mb-2 rounded-xl bg-emerald-50 px-3 py-2 text-sm font-semibold text-emerald-800">
              {fill(staffT.sentNumber, sentNumber)}
            </p>
          ) : null}
          <div className="flex gap-2 overflow-x-auto pb-1">
            {categories.map((category) => {
              const isActive = activeCategoryId === category.id;
              return (
                <button
                  key={category.id}
                  type="button"
                  onClick={() => scrollToCategory(category)}
                  className={`shrink-0 rounded-full px-3 py-1.5 text-sm font-medium transition ${
                    isActive
                      ? "bg-zinc-900 text-white"
                      : "bg-zinc-100 text-zinc-700 active:scale-[0.98]"
                  }`}
                >
                  {getLocalizedText(category, "name", locale)}
                </button>
              );
            })}
          </div>
        </nav>

        <section>
          {categories.map((category) => (
            <div
              key={category.id}
              ref={(el) => {
                sectionRefs.current[category.id] = el;
              }}
              data-category-id={category.id}
            >
              <CategorySectionHeader headerColor={category.header_color}>
                {getLocalizedText(category, "name", locale)}
              </CategorySectionHeader>
              {category.items.map((item) => (
                <MenuItemCard
                  key={item.id}
                  item={item}
                  locale={locale}
                  currency={currency}
                  unavailableLabel={getUiMessage("unavailable", locale)}
                  onClick={() => openItemSheet(item)}
                />
              ))}
            </div>
          ))}
        </section>
      </main>

      <ItemBottomSheet
        key={
          selectedItem
            ? `${selectedItem.id}-${isUpsellStep ? `upsell-${activeUpsellRule?.offer_item_snapshot.id ?? "x"}` : "item"}`
            : "closed"
        }
        selectedItem={selectedItem}
        isUpsellStep={isUpsellStep}
        quantity={quantity}
        locale={locale}
        currency={currency}
        upsellRule={upsellRule}
        labels={{
          quantity: getUiMessage("quantity", locale),
          addToOrder: getUiMessage("addToOrder", locale),
          suggestedAddon: getUiMessage("suggestedAddon", locale),
          noThanks: getUiMessage("noThanks", locale),
          add: getUiMessage("add", locale),
        }}
        onClose={closeSheet}
        onQuantityChange={setQuantity}
        canOrder={canOrder}
        onPrimaryAdd={handlePrimaryAdd}
        onUpsellDecision={handleUpsellDecision}
      />

      <CartSummarySheet
        key={`cart-sheet-${cartSheetSession}`}
        isOpen={canOrder && isCartSheetOpen}
        locale={locale}
        currency={currency}
        items={cartItems}
        subtotal={totalPrice}
        tax={tax}
        labels={{
          yourOrder: getUiMessage("yourOrder", locale),
          close: getUiMessage("close", locale),
          emptyCart: getUiMessage("emptyCart", locale),
          each: getUiMessage("each", locale),
          remove: getUiMessage("remove", locale),
          subtotal: getUiMessage("subtotal", locale),
          startOver: getUiMessage("startOver", locale),
          total: getUiMessage("totalLabel", locale),
        }}
        footer={
          staff.context ? (
            <StaffCheckout
              slug={restaurantSlug}
              lines={cartLines}
              currency={currency}
              locale={locale}
              total={tax?.total ?? totalPrice}
              initialTable={tableNumber}
              tables={staff.context.tables ? { count: staff.context.table_count } : null}
              onSent={(number) => {
                clearCart(cartScope);
                closeCartSheet();
                setSentNumber(number);
              }}
            />
          ) : orderChannel ? (
            <OrderCheckout
              slug={restaurantSlug}
              menuId={menuPayload.menu.id}
              channel={orderChannel}
              tableNumber={tableNumber}
              lines={cartLines}
              currency={currency}
              locale={locale}
              total={tax?.total ?? totalPrice}
              onPlaced={handlePlaced}
            />
          ) : null
        }
        onClose={closeCartSheet}
        onStartOver={handleStartOver}
        onIncrease={(lineId) => {
          const line = cartLines.find((entry) => entry.lineId === lineId);
          if (!line) {
            return;
          }
          setLineQuantity(cartScope, lineId, line.quantity + 1);
        }}
        onDecrease={(lineId) => {
          const line = cartLines.find((entry) => entry.lineId === lineId);
          if (!line) {
            return;
          }
          setLineQuantity(cartScope, lineId, line.quantity - 1);
        }}
        onRemove={(lineId) => removeLine(cartScope, lineId)}
      />

      {hasSocialFooter ? <SocialLinksFooter locale={locale} links={socialLinks} /> : null}

      {hasMounted && canOrder && totalItems > 0 ? (
        <button
          type="button"
          onClick={openCartSheet}
          className={`fixed left-1/2 z-50 w-[calc(100%-2rem)] max-w-md -translate-x-1/2 rounded-2xl bg-zinc-900 px-4 py-3 text-start text-white shadow-lg active:scale-[0.995] ${cartBottomClass}`}
        >
          {orderChannel === "table" && tableNumber ? (
            <p className="text-xs font-medium text-zinc-300">
              {getUiTemplate("tableLabel", locale, { n: String(tableNumber) })}
            </p>
          ) : null}
          <p className="text-sm font-semibold">
            {getUiMessage("viewOrder", locale)} ({totalItems}{" "}
            {totalItems === 1
              ? getUiMessage("itemSingular", locale)
              : getUiMessage("itemPlural", locale)}) -{" "}
            {formatCurrency(tax?.total ?? totalPrice, currency, locale)}
          </p>
        </button>
      ) : null}

      {hasRestaurants || member ? (
        <OwnerDrawer
          locale={locale}
          open={isOwnerDrawerOpen}
          onClose={() => setIsOwnerDrawerOpen(false)}
          staff={!hasRestaurants && member ? { canOrder: member.can_order } : undefined}
          restaurants={restaurants}
          currentSlug={restaurantSlug}
          menuPayload={menuPayloadState ?? menuPayload}
          onSettingsSaved={handleOwnerSettingsSaved}
          onSignOut={() => void handleSignOut()}
        />
      ) : null}
    </div>
  );
}

