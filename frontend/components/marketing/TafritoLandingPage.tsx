"use client";

import { useState, useEffect, useLayoutEffect, useRef } from "react";
import { useRouter } from "next/navigation";
import CookieSettingsLink from "../consent/CookieSettingsLink";
import { Languages, Menu, Palette, Play, SlidersHorizontal, Smartphone, TrendingUp, Zap } from "lucide-react";
import type { LandingLocale } from "./landingDictionary";
import { landingCopy } from "./landingDictionary";
import { getUiMessage, localeFlagSrc, otherLocale } from "../../utils/i18n";
import { HeroMagicDemo } from "./HeroMagicDemo";
import { LeadCaptureDialog } from "./LeadCaptureDialog";
import { withUtm } from "@/lib/analytics";
import { track } from "@/lib/posthogClient";
import type { LeadSource } from "@/lib/marketingApi";
import { WhatsAppFloatingButton } from "./WhatsAppFloatingButton";
import { LandingFaq } from "./LandingFaq";
import { useAuthUser } from "../../hooks/useAuthUser";
import { createClient } from "../../utils/supabase/client";

/** Hero phone scene — edit these first when tuning the mockup. */
const HERO_PHONE_SCENE = {
  phoneTiltDeg: -14,
  phoneFloatPx: 14,
  phoneFloatDurationSec: 5.5,
  plateTiltDeg: 10,
  plateOffsetYRem: 1.25,
  heroFlightScaleStart: 1,
  heroFlightScaleEnd: 0.56,
  flightHoldMobileVh: 0.5,
  flightHoldDesktopVh: 0.08,
  flightHoldMobileRevealPaddingPx: 72,
  flightHoldMobileTravelCap: 0.52,
  phoneFlipMaxDeg: 360,
  phoneFlipLeadInVh: 0.28,
  phoneFlipTailOutVh: 0.22,
  phoneSideDepthPx: 11,
} as const;

const HERO_PHONE_SIZE_CLASSES =
  "h-[min(44vh,14.5rem)] w-[38vw] max-w-[150px] sm:max-w-[240px] sm:h-[19rem] sm:w-[180px] lg:h-[21rem] lg:w-[196px]";

function isMobileViewport() {
  return typeof window !== "undefined" && window.matchMedia("(max-width: 767px)").matches;
}

function measureMobileFlightHold(heroAnchor: HTMLElement) {
  const rect = heroAnchor.getBoundingClientRect();
  const viewportHeight = window.visualViewport?.height ?? window.innerHeight;
  const scrollY = window.scrollY;
  const heroTopDoc = rect.top + scrollY;
  const heroBottomDoc = rect.bottom + scrollY;
  const revealBottomScroll =
    heroBottomDoc - viewportHeight + HERO_PHONE_SCENE.flightHoldMobileRevealPaddingPx;
  const revealTopScroll = Math.max(
    0,
    heroTopDoc - 80 - HERO_PHONE_SCENE.flightHoldMobileRevealPaddingPx,
  );
  const viewportHold = viewportHeight * HERO_PHONE_SCENE.flightHoldMobileVh;
  return Math.max(revealBottomScroll, revealTopScroll, viewportHold, 0);
}

function getFlightProgress(scrollY: number, travel: number, mobileHoldPx = 0) {
  const hold = isMobileViewport()
    ? Math.min(
        mobileHoldPx,
        travel * HERO_PHONE_SCENE.flightHoldMobileTravelCap,
      )
    : Math.min(window.innerHeight * HERO_PHONE_SCENE.flightHoldDesktopVh, travel * 0.1);
  const span = Math.max(travel - hold, 1);
  return Math.min(Math.max((scrollY - hold) / span, 0), 1);
}

function flightScale(progress: number) {
  const end = isMobileViewport()
    ? 0.92
    : Math.min(0.98, 0.74 + Math.max(window.innerWidth - 1024, 0) * 0.0003);
  return HERO_PHONE_SCENE.heroFlightScaleStart + (end - HERO_PHONE_SCENE.heroFlightScaleStart) * progress;
}

function getHowItWorksFlipProgress(scrollY: number, sectionElement: HTMLElement) {
  const rect = sectionElement.getBoundingClientRect();
  const viewportHeight = window.visualViewport?.height ?? window.innerHeight;
  const sectionTopDoc = rect.top + scrollY;
  const sectionBottomDoc = sectionTopDoc + Math.max(rect.height, 1);
  const flipStart =
    sectionTopDoc - viewportHeight * HERO_PHONE_SCENE.phoneFlipLeadInVh;
  const flipEnd =
    sectionBottomDoc +
    viewportHeight * (isMobileViewport() ? -0.55 : HERO_PHONE_SCENE.phoneFlipTailOutVh);
  const flipSpan = Math.max(flipEnd - flipStart, 1);

  return Math.min(Math.max((scrollY - flipStart) / flipSpan, 0), 1);
}

function getHowItWorksFlipDegrees(
  scrollY: number,
  sectionElement: HTMLElement,
  isRtl: boolean,
) {
  const progress = getHowItWorksFlipProgress(scrollY, sectionElement);
  if (progress <= 0 || progress >= 1) {
    return 0;
  }

  const magnitude = HERO_PHONE_SCENE.phoneFlipMaxDeg * progress;
  return isRtl ? -magnitude : magnitude;
}

function TafritoBrandMark({
  label,
  className,
  iconClassName,
  textClassName,
}: {
  label: string;
  className?: string;
  iconClassName?: string;
  textClassName?: string;
}) {
  return (
    <div className={`flex items-center gap-2.5 ${className ?? ""}`} aria-label={label} role="img">
      <img
        src="/icon.svg"
        alt=""
        className={iconClassName ?? "h-14 w-14 shrink-0"}
      />
      <span className={textClassName ?? "text-2xl font-bold tracking-tight text-espresso"}>
        {label}
      </span>
    </div>
  );
}

function renderHeroTitle(title: string) {
  const trimmed = title.trimEnd();
  if (trimmed.endsWith(".")) {
    return (
      <>
        {trimmed.slice(0, -1)}
        <span className="text-warm-gold">.</span>
      </>
    );
  }
  return title;
}

const FEATURE_ICONS = [TrendingUp, Smartphone, SlidersHorizontal, Palette, Languages, Zap] as const;

const FEATURE_ORBIT_KEYS = [
  "feature1Short",
  "feature2Short",
  "feature3Short",
  "feature4Short",
  "feature5Short",
  "feature6Short",
] as const;

const FEATURE_ORBIT_BADGE_THEMES = [
  {
    surface: "bg-fresh-green",
    border: "border-fresh-green/80",
    text: "text-kraft",
    shadow: "shadow-[0_16px_44px_rgba(46,125,50,0.42)]",
  },
  {
    surface: "bg-warm-gold",
    border: "border-warm-gold/80",
    text: "text-espresso",
    shadow: "shadow-[0_16px_44px_rgba(245,127,23,0.38)]",
  },
  {
    surface: "bg-terracotta",
    border: "border-terracotta/80",
    text: "text-kraft",
    shadow: "shadow-[0_16px_44px_rgba(198,40,40,0.38)]",
  },
  {
    surface: "bg-espresso",
    border: "border-espresso/80",
    text: "text-kraft",
    shadow: "shadow-[0_16px_44px_rgba(62,39,35,0.42)]",
  },
  {
    surface: "bg-parchment",
    border: "border-espresso/25",
    text: "text-espresso",
    shadow: "shadow-[0_16px_44px_rgba(62,39,35,0.22)]",
  },
  {
    surface: "bg-warm-brown",
    border: "border-warm-brown/80",
    text: "text-kraft",
    shadow: "shadow-[0_16px_44px_rgba(93,64,55,0.38)]",
  },
] as const;

const FEATURE_ORBIT = FEATURE_ORBIT_KEYS.map((key, index) => ({
  key,
  angleDeg: -90 + index * (360 / FEATURE_ORBIT_KEYS.length),
  theme: FEATURE_ORBIT_BADGE_THEMES[index],
  floatDelaySec: index * 0.45,
}));

function measureDocCenter(element: HTMLElement) {
  const rect = element.getBoundingClientRect();
  return {
    x: rect.left + rect.width / 2,
    y: rect.top + rect.height / 2 + window.scrollY,
  };
}

function measureFlightTravel(
  heroAnchor: HTMLElement,
  featuresAnchor: HTMLElement,
  travelRef: { current: number },
) {
  const heroDoc = measureDocCenter(heroAnchor);
  const featuresDoc = measureDocCenter(featuresAnchor);
  travelRef.current = Math.max(featuresDoc.y - heroDoc.y, 1);
}

function positionPhoneLayer(phoneLayer: HTMLElement, x: number, y: number, scale: number) {
  phoneLayer.style.transform = `translate3d(${x}px, ${y}px, 0) translate(-50%, -50%) scale(${scale})`;
  phoneLayer.classList.add("is-ready");
}

/** Yearly price = 10 months of the monthly price (2 months free). */
function yearlyPrice(monthly: string) {
  const amount = Number(monthly.replace(/[^0-9.]/g, ""));
  const symbol = monthly.replace(/[0-9.,\s]/g, "");
  return `${symbol}${Math.round(amount * 10)}`;
}

/** Original 12-month price (monthly x 12), shown struck through next to the yearly price. */
function yearlyOriginalPrice(monthly: string) {
  const amount = Number(monthly.replace(/[^0-9.]/g, ""));
  const symbol = monthly.replace(/[0-9.,\s]/g, "");
  return `${symbol}${Math.round(amount * 12)}`;
}

const PLANS = [
  { key: "starter", nameKey: "planStarterName" as const, priceKey: "planStarterPrice" as const, periodKey: "planStarterPeriod" as const, noteKey: "planStarterNote" as const, featuresKey: "planStarterFeatures" as const, popular: false },
  { key: "pro", nameKey: "planProName" as const, priceKey: "planProPrice" as const, periodKey: "planProPeriod" as const, noteKey: "planProNote" as const, featuresKey: "planProFeatures" as const, popular: true },
  { key: "studio", nameKey: "planStudioName" as const, priceKey: "planStudioPrice" as const, periodKey: "planStudioPeriod" as const, noteKey: "planStudioNote" as const, featuresKey: "planStudioFeatures" as const, popular: false },
];


const RECEIPT_DIVIDER =
  "- - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - -";

function buildReceiptSerratedClipPath(teeth = 40): string {
  const points: string[] = [];
  for (let i = 0; i <= teeth; i++) {
    const x = (i / teeth) * 100;
    const y = i % 2 === 0 ? 0 : 1.4;
    points.push(`${x.toFixed(2)}% ${y.toFixed(2)}%`);
  }
  for (let i = teeth; i >= 0; i--) {
    const x = (i / teeth) * 100;
    const y = i % 2 === 0 ? 100 : 98.6;
    points.push(`${x.toFixed(2)}% ${y.toFixed(2)}%`);
  }
  return `polygon(${points.join(", ")})`;
}

function buildCode128BarcodeGradient(): string {
  const widths = [
    2, 1, 3, 2, 1, 4, 1, 2, 5, 1, 3, 2, 1, 4, 3, 1, 2, 6, 1, 3, 4, 2, 1, 5, 2, 3, 1, 7, 2, 1, 4, 3, 2, 1,
    5, 1, 4, 2, 3, 6, 1, 2, 4, 1, 3, 5, 2, 1, 8, 1, 3, 2, 4, 6, 1, 2, 3, 5, 1, 4, 2, 1, 7, 3, 2, 4, 1, 5, 2,
    3, 1, 6, 4, 2, 1, 3, 5, 2, 4, 1, 7, 2, 3, 1, 5, 4, 2, 6, 1, 3, 2, 8, 1, 4, 2, 5, 3, 1, 6, 2, 4, 1, 3, 7,
  ];
  const stops: string[] = [];
  let pos = 0;
  let isBar = true;
  for (const width of widths) {
    const end = pos + width;
    const color = isBar ? "#3E2723" : "transparent";
    stops.push(`${color} ${pos}px`, `${color} ${end}px`);
    pos = end;
    isBar = !isBar;
  }
  return `linear-gradient(to right, ${stops.join(", ")})`;
}

const RECEIPT_SERRATED_CLIP = buildReceiptSerratedClipPath();
const RECEIPT_CODE128_BARCODE = buildCode128BarcodeGradient();

const TESTIMONIAL_TICKETS = [
  {
    quoteKey: "testimonial1Quote" as const,
    customerKey: "testimonial1Customer" as const,
    restaurantKey: "testimonial1Restaurant" as const,
    rotationClass: "rotate-1",
    table: "14",
    check: "4092",
    date: "12/05/26",
    time: "19:30",
    warpTransform: "perspective(900px) rotateX(1.6deg) rotateZ(0.35deg) skewX(-0.4deg)",
  },
  {
    quoteKey: "testimonial2Quote" as const,
    customerKey: "testimonial2Customer" as const,
    restaurantKey: "testimonial2Restaurant" as const,
    rotationClass: "-rotate-2",
    table: "07",
    check: "3184",
    date: "03/06/26",
    time: "21:15",
    warpTransform: "perspective(900px) rotateX(-1.2deg) rotateZ(-0.5deg) skewX(0.45deg)",
  },
  {
    quoteKey: "testimonial3Quote" as const,
    customerKey: "testimonial3Customer" as const,
    restaurantKey: "testimonial3Restaurant" as const,
    rotationClass: "rotate-2",
    table: "22",
    check: "5521",
    date: "28/04/26",
    time: "13:45",
    warpTransform: "perspective(900px) rotateX(0.8deg) rotateY(-0.6deg) skewX(-0.25deg)",
  },
] as const;

export function TafritoLandingPage({ initialLocale }: { initialLocale: LandingLocale }) {
  const locale = initialLocale;
  const router = useRouter();
  const switchLocale = (next: LandingLocale) => {
    document.cookie = `tf_lang=${next}; path=/; max-age=31536000; samesite=lax`;
    try {
      window.localStorage.setItem("tafrito_lang", next);
    } catch {
      /* storage unavailable */
    }
    router.push(`/${next}`);
  };
  const [leadOpen, setLeadOpen] = useState(false);
  const [yearlyByPlan, setYearlyByPlan] = useState<Record<string, boolean>>({});
  const [leadSource, setLeadSource] = useState<LeadSource>("general");
  const openLead = (source: LeadSource) => {
    setLeadSource(source);
    setLeadOpen(true);
  };
  const [signingOut, setSigningOut] = useState(false);
  const { userId, isLoading: authLoading } = useAuthUser();
  const [headerBlend, setHeaderBlend] = useState(0);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [langMenuOpen, setLangMenuOpen] = useState(false);
  const langMenuRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (!langMenuOpen) {
      return;
    }
    const onDown = (event: MouseEvent) => {
      if (!langMenuRef.current?.contains(event.target as Node)) {
        setLangMenuOpen(false);
      }
    };
    document.addEventListener("mousedown", onDown);
    return () => document.removeEventListener("mousedown", onDown);
  }, [langMenuOpen]);

  const heroPhoneAnchorRef = useRef<HTMLDivElement>(null);
  const howItWorksRef = useRef<HTMLElement>(null);
  const featuresCenterRef = useRef<HTMLDivElement>(null);
  const captionsRef = useRef<HTMLDivElement>(null);
  const [captionsIn, setCaptionsIn] = useState(false);
  const [shootKey, setShootKey] = useState(0);
  const landedRef = useRef(false);
  const featuresOrbitRef = useRef<HTMLDivElement>(null);
  const phoneLayerRef = useRef<HTMLDivElement>(null);
  const phoneShellRef = useRef<HTMLDivElement>(null);
  const flightTravelRef = useRef(1);
  const mobileFlightHoldRef = useRef(0);
  const t = landingCopy[locale];
  const dir = locale === "he" ? "rtl" : "ltr";
  const isLoggedIn = !authLoading && userId !== null;

  // Every link to signup is counted, and keeps the campaign the visitor arrived with.
  useEffect(() => {
    const onClick = (event: MouseEvent) => {
      const link = (event.target as Element | null)?.closest?.<HTMLAnchorElement>('a[href^="/start"]');
      if (!link) return;
      const { cta, plan, interval } = link.dataset;
      if (plan && interval) track("plan_selected", { plan, interval });
      else track("cta_clicked", { location: cta ?? "other" });
      link.setAttribute("href", withUtm(link.getAttribute("href") ?? "/start", window.location.search));
    };
    document.addEventListener("click", onClick, true);
    document.addEventListener("auxclick", onClick, true);
    return () => {
      document.removeEventListener("click", onClick, true);
      document.removeEventListener("auxclick", onClick, true);
    };
  }, []);

  const pricingRef = useRef<HTMLElement>(null);
  useEffect(() => {
    const section = pricingRef.current;
    if (!section) return;
    const observer = new IntersectionObserver(([entry]) => {
      if (!entry.isIntersecting) return;
      observer.disconnect();
      track("pricing_viewed");
    }, { rootMargin: "0px 0px -30% 0px" });
    observer.observe(section);
    return () => observer.disconnect();
  }, []);

  async function handleAuthNavClick() {
    if (isLoggedIn) {
      if (signingOut) {
        return;
      }
      setSigningOut(true);
      try {
        const supabase = createClient();
        await supabase.auth.signOut();
      } finally {
        setSigningOut(false);
        setMobileOpen(false);
      }
      return;
    }
    window.location.assign(withUtm(`/start?mode=login&lang=${locale}`, window.location.search));
  }

  const authNavLabel = isLoggedIn ? t.navLogout : t.navLogin;
  const authNavButtonClass =
    "cursor-pointer rounded-sm border border-espresso/20 bg-transparent px-3 py-2 text-xs font-bold tracking-tight text-espresso transition hover:bg-espresso/5 active:translate-y-px disabled:cursor-not-allowed disabled:opacity-60 md:py-2.5 md:text-sm";

  useLayoutEffect(() => {
    document.documentElement.lang = locale;
    document.documentElement.dir = dir;
  }, [locale, dir]);

  useEffect(() => {
    let frame = 0;

    const measureAnchors = () => {
      const heroAnchor = heroPhoneAnchorRef.current;
      const featuresAnchor = featuresCenterRef.current;
      if (!heroAnchor || !featuresAnchor) {
        return;
      }

      measureFlightTravel(heroAnchor, featuresAnchor, flightTravelRef);
      if (isMobileViewport()) {
        mobileFlightHoldRef.current = measureMobileFlightHold(heroAnchor);
      } else {
        mobileFlightHoldRef.current = 0;
      }
    };

    const updateScrollEffects = () => {
      const scrollY = window.scrollY;
      const headerProgress = Math.min(scrollY / 140, 1);
      setHeaderBlend(1 - (1 - headerProgress) ** 3);

      const heroAnchor = heroPhoneAnchorRef.current;
      const featuresAnchor = featuresCenterRef.current;
      const howItWorksSection = howItWorksRef.current;
      const phoneLayer = phoneLayerRef.current;
      const phoneShell = phoneShellRef.current;
      const featuresOrbit = featuresOrbitRef.current;

      if (!heroAnchor || !featuresAnchor || !phoneLayer || !phoneShell) {
        return;
      }

      measureAnchors();

      const heroRect = heroAnchor.getBoundingClientRect();
      const featuresRect = featuresAnchor.getBoundingClientRect();
      const heroX = heroRect.left + heroRect.width / 2;
      const heroY = heroRect.top + heroRect.height / 2;
      const featuresX = featuresRect.left + featuresRect.width / 2;
      const featuresY = featuresRect.top + featuresRect.height / 2;
      const progress = getFlightProgress(
        scrollY,
        flightTravelRef.current,
        mobileFlightHoldRef.current,
      );
      const x = heroX + (featuresX - heroX) * progress;
      const y = heroY + (featuresY - heroY) * progress;
      const scale = flightScale(progress);

      positionPhoneLayer(phoneLayer, x, y, scale);

      const landed = landedRef.current ? progress >= 0.77 : progress >= 0.82;
      if (landed !== landedRef.current) {
        landedRef.current = landed;
        setCaptionsIn(landed);
      }
      featuresOrbit?.style.setProperty("--phone-flight-progress", String(progress));

      const tiltDeg = HERO_PHONE_SCENE.phoneTiltDeg * (1 - progress);
      const flipDeg = howItWorksSection
        ? getHowItWorksFlipDegrees(scrollY, howItWorksSection, dir === "rtl")
        : 0;

      if (progress < 0.02) {
        phoneShell.classList.add("hero-phone-float");
        phoneShell.style.removeProperty("transform");
        phoneShell.style.setProperty("--hero-phone-tilt", `${HERO_PHONE_SCENE.phoneTiltDeg}deg`);
        phoneShell.style.setProperty("--hero-phone-float-y", `-${HERO_PHONE_SCENE.phoneFloatPx}px`);
        phoneShell.style.setProperty(
          "--hero-phone-float-duration",
          `${HERO_PHONE_SCENE.phoneFloatDurationSec}s`,
        );
      } else {
        phoneShell.classList.remove("hero-phone-float");
        phoneShell.style.transform = `rotate(${tiltDeg}deg) rotateY(${flipDeg}deg)`;
      }
    };

    const onScroll = () => {
      if (frame) {
        return;
      }
      frame = window.requestAnimationFrame(() => {
        frame = 0;
        updateScrollEffects();
      });
    };

    const onResize = () => {
      updateScrollEffects();
    };

    measureAnchors();
    updateScrollEffects();
    window.addEventListener("scroll", onScroll, { passive: true });
    window.addEventListener("resize", onResize);
    window.visualViewport?.addEventListener("resize", onResize);
    window.visualViewport?.addEventListener("scroll", onResize);

    const resizeObserver =
      typeof ResizeObserver !== "undefined"
        ? new ResizeObserver(() => {
            measureAnchors();
            updateScrollEffects();
          })
        : null;

    if (resizeObserver) {
      const heroAnchor = heroPhoneAnchorRef.current;
      const featuresAnchor = featuresCenterRef.current;
      const howItWorksSection = howItWorksRef.current;
      const featuresOrbit = featuresOrbitRef.current;
      if (heroAnchor) {
        resizeObserver.observe(heroAnchor);
      }
      if (howItWorksSection) {
        resizeObserver.observe(howItWorksSection);
      }
      if (featuresAnchor) {
        resizeObserver.observe(featuresAnchor);
      }
      if (featuresOrbit) {
        resizeObserver.observe(featuresOrbit);
      }
    }

    return () => {
      window.removeEventListener("scroll", onScroll);
      window.removeEventListener("resize", onResize);
      window.visualViewport?.removeEventListener("resize", onResize);
      window.visualViewport?.removeEventListener("scroll", onResize);
      resizeObserver?.disconnect();
      if (frame) {
        window.cancelAnimationFrame(frame);
      }
    };
  }, [locale]);

  useLayoutEffect(() => {
    const heroAnchor = heroPhoneAnchorRef.current;
    const featuresAnchor = featuresCenterRef.current;
    const phoneLayer = phoneLayerRef.current;
    if (!heroAnchor || !featuresAnchor || !phoneLayer) {
      return;
    }

    measureFlightTravel(heroAnchor, featuresAnchor, flightTravelRef);
    mobileFlightHoldRef.current = isMobileViewport() ? measureMobileFlightHold(heroAnchor) : 0;

    const heroRect = heroAnchor.getBoundingClientRect();
    const x = heroRect.left + heroRect.width / 2;
    const y = heroRect.top + heroRect.height / 2;
    positionPhoneLayer(phoneLayer, x, y, 1);
    featuresOrbitRef.current?.style.setProperty("--phone-flight-progress", "0");
  }, [locale]);

  useEffect(() => {
    if (!mobileOpen) {
      return;
    }
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setMobileOpen(false);
      }
    };
    document.addEventListener("keydown", onKeyDown);
    return () => document.removeEventListener("keydown", onKeyDown);
  }, [mobileOpen]);

  return (
    <div dir={dir} lang={locale} className="min-h-screen bg-kraft font-sans tracking-tight leading-snug text-warm-brown selection:bg-fresh-green/10">
      <LeadCaptureDialog open={leadOpen} onClose={() => setLeadOpen(false)} locale={locale} source={leadSource} />
      <WhatsAppFloatingButton locale={locale} />

      <header
        className="fixed inset-x-0 top-0 z-50 border-b border-transparent transition-[background-color,border-color,box-shadow,backdrop-filter] duration-700 ease-out"
        style={{
          height: 80 - 28 * headerBlend,
          backgroundColor: `rgba(245, 242, 235, ${headerBlend * 0.94})`,
          borderBottomColor: `rgba(62, 39, 35, ${headerBlend * 0.12})`,
          boxShadow: `0 10px 30px rgba(62, 39, 35, ${headerBlend * 0.06})`,
          backdropFilter: headerBlend > 0.02 ? `blur(${headerBlend * 14}px)` : "none",
          WebkitBackdropFilter: headerBlend > 0.02 ? `blur(${headerBlend * 14}px)` : "none",
        }}
      >
        <div className="mx-auto flex h-full max-w-[1400px] items-center justify-between gap-4 ps-6 pe-6 md:ps-10 md:pe-10">
          <TafritoBrandMark label={t.brand} className="shrink-0" />
          <div className="flex items-center gap-2 md:gap-3">
            <button
              type="button"
              onClick={() => void handleAuthNavClick()}
              disabled={signingOut}
              className={`hidden sm:inline-block ${authNavButtonClass}`}
            >
              {authNavLabel}
            </button>
            <a data-cta="header" href={`/start?lang=${locale}`} className="cursor-pointer rounded-sm bg-fresh-green py-2.5 ps-5 pe-5 text-sm font-bold tracking-tight text-kraft transition hover:bg-fresh-green/90 active:translate-y-px md:py-3 md:ps-6 md:pe-6 inline-block text-center">
              {t.navCta}
            </a>
            <div className="relative hidden md:block" ref={langMenuRef}>
              <button
                type="button"
                onClick={() => setLangMenuOpen((open) => !open)}
                aria-haspopup="menu"
                aria-expanded={langMenuOpen}
                aria-label={getUiMessage("selectLanguage", locale)}
                className="inline-flex cursor-pointer items-center gap-1 rounded-sm border border-espresso/15 bg-kraft/80 px-2 py-1.5"
              >
                <img
                  src={localeFlagSrc[locale]}
                  alt=""
                  className="h-4 w-[1.375rem] rounded-[2px] object-cover"
                  aria-hidden
                />
                <span className="text-[10px] text-warm-brown/70" aria-hidden>
                  ▾
                </span>
              </button>
              {/* Both flags are fetched with the page so the menu opens instantly. */}
              <span className="sr-only" aria-hidden>
                <img src={localeFlagSrc.he} alt="" width={22} height={16} loading="eager" />
                <img src={localeFlagSrc.en} alt="" width={22} height={16} loading="eager" />
              </span>
              {langMenuOpen ? (
                <div
                  role="menu"
                  className="absolute end-0 z-30 mt-2 rounded-sm border border-espresso/15 bg-kraft p-1 shadow-lg"
                >
                  <button
                    type="button"
                    role="menuitem"
                    aria-label={getUiMessage(
                      otherLocale(locale) === "he" ? "languageHebrew" : "languageEnglish",
                      locale,
                    )}
                    onClick={() => {
                      switchLocale(otherLocale(locale));
                      setLangMenuOpen(false);
                    }}
                    className="flex cursor-pointer justify-center rounded-sm px-3 py-2 hover:bg-espresso/5"
                  >
                    <img
                      src={localeFlagSrc[otherLocale(locale)]}
                      alt=""
                      className="h-4 w-[1.375rem] rounded-[2px] object-cover"
                    />
                  </button>
                </div>
              ) : null}
            </div>
            <button
              type="button"
              className="inline-flex cursor-pointer items-center justify-center rounded-sm border border-espresso/15 p-2 text-espresso md:hidden"
              aria-label={locale === "he" ? "תפריט" : "Menu"}
              aria-expanded={mobileOpen}
              onClick={() => setMobileOpen((open) => !open)}
            >
              <Menu className="h-5 w-5" strokeWidth={1.75} aria-hidden />
            </button>
          </div>
        </div>
        {mobileOpen && (
          <div
            className="flex items-center gap-3 border-t border-espresso/10 ps-6 pe-6 py-4 backdrop-blur-md md:hidden"
            style={{
              backgroundColor: `rgba(245, 242, 235, ${Math.max(headerBlend, 0.9)})`,
            }}
          >
            <button
              type="button"
              onClick={() => void handleAuthNavClick()}
              disabled={signingOut}
              className={authNavButtonClass}
            >
              {authNavLabel}
            </button>
            <button
              type="button"
              aria-label={getUiMessage(
                otherLocale(locale) === "he" ? "languageHebrew" : "languageEnglish",
                locale,
              )}
              onClick={() => {
                switchLocale(otherLocale(locale));
                setMobileOpen(false);
              }}
              className="inline-flex cursor-pointer rounded-sm border border-espresso/15 p-1.5"
            >
              <img
                src={localeFlagSrc[otherLocale(locale)]}
                alt=""
                className="h-4 w-[1.375rem] rounded-[2px] object-cover"
              />
            </button>
          </div>
        )}
      </header>

      <main className="pt-20">
        {/* Clip sideways: the camera glow/beam on the paper menu are wider than the viewport and would add a horizontal scrollbar. */}
        <section className="flex min-h-[calc(100vh-80px)] flex-col items-center overflow-x-clip bg-kraft lg:flex-row">
          <div className="relative z-10 mx-auto flex w-full max-w-[1400px] flex-col items-center justify-between ps-8 pe-8 lg:flex-row lg:ps-12 lg:pe-12">
            <div className="flex w-full flex-col items-start py-16 lg:w-[45%] lg:py-24">
              <h1 className="text-5xl font-extrabold leading-tight text-espresso sm:text-6xl lg:text-7xl">
                {renderHeroTitle(t.heroTitle)}
              </h1>
              <div className="mt-8 max-w-md">
                <p className="text-lg font-normal leading-snug text-warm-brown">{t.heroSubtitle}</p>
              </div>
              <a data-cta="hero" href={`/start?lang=${locale}`} className="mt-12 cursor-pointer rounded-sm bg-fresh-green py-4 ps-10 pe-10 text-sm font-semibold uppercase tracking-tight text-kraft transition hover:bg-fresh-green/90 active:translate-y-px inline-block text-center">
                {t.heroCta}
              </a>
            </div>

            <div className="flex w-full items-center justify-center pb-16 pt-10 sm:pb-20 sm:pt-8 lg:w-[45%] lg:pb-24 lg:pt-16">
              <div className="hero-phone-anchor-scene relative flex w-full max-w-sm items-center justify-center">
                <div className="pointer-events-none absolute inset-0 flex items-center justify-center" aria-hidden>
                  <div className="absolute h-[min(72vw,18rem)] w-[min(72vw,18rem)] rounded-full bg-warm-gold/20 blur-3xl md:h-[min(88vw,26rem)] md:w-[min(88vw,26rem)]" />
                  <div className="absolute h-[min(56vw,14rem)] w-[min(44vw,12rem)] -translate-y-6 rounded-[50%] bg-fresh-green/10 blur-2xl md:h-[min(72vw,20rem)] md:w-[min(56vw,16rem)]" />
                </div>
                <img
                  src="/lp/chef-point.webp"
                  alt=""
                  aria-hidden
                  className="chef-wave pointer-events-none absolute -right-3 bottom-[-0.5rem] z-[1] w-[36vw] max-w-[11rem] select-none drop-shadow-[0_18px_22px_rgba(62,39,35,0.25)] sm:right-[-4rem] sm:w-[11rem] sm:max-w-none lg:right-[-9.5rem] lg:w-[min(15rem,18vw)]"
                />
                <div
                  ref={heroPhoneAnchorRef}
                  className={`relative z-[2] shrink-0 max-sm:-translate-x-[14vw] lg:-translate-x-5 ${HERO_PHONE_SIZE_CLASSES}`}
                  aria-hidden
                >
                  <div className="pointer-events-none absolute left-1/2 top-1/2 -z-10 h-[118%] w-[104%] -translate-x-[66%] -translate-y-[52%] rotate-[-7deg] sm:w-[110%] sm:-translate-x-[70%]">
                    <div className="relative h-full w-full rounded-[6px] bg-[#FBF5E6] px-[12%] py-[9%] shadow-[0_18px_40px_rgba(62,39,35,0.28)]">
                      <div className="mx-auto h-[7%] w-[46%] rounded-sm bg-espresso/70" />
                      <div className="mt-[8%] space-y-[7%]">
                        {[78, 62, 84, 55, 70, 66, 80].map((w, i) => (
                          <div key={i} className="flex items-center justify-between gap-2">
                            <div className="h-[0.42rem] rounded-sm bg-warm-brown/35" style={{ width: `${w}%` }} />
                            <div className="h-[0.42rem] w-[12%] rounded-sm bg-espresso/45" />
                          </div>
                        ))}
                      </div>
                      <div key={`br${shootKey}`} className={`absolute inset-[5%] ${shootKey > 0 ? "shoot-focus" : ""}`}>
                        <span className="absolute left-0 top-0 h-4 w-4 rounded-tl-md border-l-[3px] border-t-[3px] border-fresh-green" />
                        <span className="absolute right-0 top-0 h-4 w-4 rounded-tr-md border-r-[3px] border-t-[3px] border-fresh-green" />
                        <span className="absolute bottom-0 left-0 h-4 w-4 rounded-bl-md border-b-[3px] border-l-[3px] border-fresh-green" />
                        <span className="absolute bottom-0 right-0 h-4 w-4 rounded-br-md border-b-[3px] border-r-[3px] border-fresh-green" />
                      </div>
                      {shootKey > 0 ? (
                        <div key={`fl${shootKey}`} className="shoot-flash absolute inset-0 rounded-[6px] bg-white" />
                      ) : null}
                    </div>
                    {shootKey > 0 ? (
                      <div key={`bm${shootKey}`} className="shoot-beam absolute left-[8%] top-[66%] h-[70%] w-[120%]" />
                    ) : null}
                    {shootKey > 0 ? (
                      <div key={`gl${shootKey}`} className="shoot-glow absolute left-1/2 top-1/2 h-[190%] w-[230%] -translate-x-1/2 -translate-y-1/2 rounded-full" />
                    ) : null}
                  </div>
                </div>
              </div>
            </div>
          </div>
        </section>

        <div
          ref={phoneLayerRef}
          className="hero-phone-flight-layer pointer-events-none fixed left-0 top-0 z-30 will-change-transform"
        >
          <div
            ref={phoneShellRef}
            className={`hero-phone-shell-3d pointer-events-auto relative z-10 rounded-[2.1rem] bg-[#1a1a1a] p-[0.7rem] sm:p-3 shadow-[0_40px_80px_-15px_rgba(0,0,0,0.45)] hero-phone-float ${HERO_PHONE_SIZE_CLASSES}`}
            style={
              {
                "--hero-phone-tilt": `${HERO_PHONE_SCENE.phoneTiltDeg}deg`,
                "--hero-phone-float-y": `-${HERO_PHONE_SCENE.phoneFloatPx}px`,
                "--hero-phone-float-duration": `${HERO_PHONE_SCENE.phoneFloatDurationSec}s`,
                "--hero-phone-side-depth": `${HERO_PHONE_SCENE.phoneSideDepthPx}px`,
              } as React.CSSProperties
            }
          >
            <div className="hero-phone-flip-body">
              <div className="hero-phone-side-edge" aria-hidden />
              <div className="hero-phone-front-face relative h-full w-full overflow-hidden rounded-[1.5rem] bg-kraft shadow-inner">
                <div className="absolute inset-x-0 top-1.5 z-50 mx-auto flex h-[15px] w-[68px] items-center justify-end rounded-full bg-[#101214] pe-[5px] max-sm:top-1 max-sm:h-3 max-sm:w-[52px] max-sm:pe-1">
                  <span className="block h-[8px] w-[8px] rounded-full bg-[radial-gradient(circle_at_35%_30%,#5d6b7d_0%,#232a33_55%,#0a0d11_100%)] ring-1 ring-[#2a2f36] max-sm:h-[6px] max-sm:w-[6px]" />
                </div>
                <HeroMagicDemo locale={locale} onStart={() => setShootKey((k) => k + 1)} />
              </div>
            </div>
          </div>
        </div>

        <section
          ref={howItWorksRef}
          className="bg-kraft py-24 lg:py-32"
        >
          <div className="mx-auto grid max-w-[1400px] gap-12 ps-8 pe-8 lg:grid-cols-2 lg:items-center lg:gap-16 lg:ps-12 lg:pe-12">
            <div className="flex flex-col items-start">
              <h2 className="text-4xl font-black leading-tight tracking-tight text-espresso md:text-5xl">
                {t.howItWorksTitle}
              </h2>
              <p className="mt-6 max-w-xl text-lg font-medium leading-snug tracking-tight text-warm-brown">
                {t.howItWorksBody}
              </p>
              <a
                href="/restaurants/yossis-hummus/menus/main-menu"
                target="_blank"
                rel="noopener noreferrer"
                className="mt-8 inline-flex max-w-full cursor-pointer items-center justify-center self-start rounded-sm border border-espresso/20 bg-transparent px-6 py-3 text-center text-sm font-bold tracking-tight text-espresso transition hover:bg-espresso/5 active:translate-y-px sm:justify-start"
              >
                {t.howItWorksSampleMenu}
              </a>
              <a data-cta="demo" href={`/start?lang=${locale}`} className="mt-6 cursor-pointer rounded-sm border-b-4 border-fresh-green/80 bg-fresh-green py-4 ps-10 pe-10 text-sm font-bold uppercase tracking-tight text-kraft transition hover:bg-fresh-green/90 active:translate-y-1 inline-block text-center">
                {t.howItWorksCta}
              </a>
            </div>

            <div className="relative">
              <div className="relative aspect-[16/10] overflow-hidden rounded-[1.75rem] border border-espresso/10 bg-parchment shadow-[0_24px_60px_rgba(62,39,35,0.12)]">
                <img src="/lp/scan.webp" alt="" aria-hidden className="absolute inset-0 h-full w-full object-cover" />
                <div className="absolute inset-0 bg-espresso/15" aria-hidden />
                <button
                  type="button"
                  className="absolute inset-0 flex cursor-pointer items-center justify-center"
                  aria-label={t.howItWorksVideoLabel}
                >
                  <span className="flex h-16 w-16 items-center justify-center rounded-full border border-espresso/15 bg-kraft/90 text-espresso shadow-[0_12px_30px_rgba(62,39,35,0.14)] transition hover:scale-105">
                    <Play className="ms-0.5 h-7 w-7 fill-espresso text-espresso" strokeWidth={1.5} aria-hidden />
                  </span>
                </button>
              </div>
            </div>
          </div>
        </section>

        <section className="relative overflow-x-clip sm:overflow-hidden bg-[radial-gradient(ellipse_at_50%_45%,#2f5a35_0%,#1c3622_55%,#111d15_100%)] pt-16 pb-8 sm:pt-32 sm:pb-24">
          <img src="/lp/magic.webp" alt="" aria-hidden className="pointer-events-none absolute inset-0 h-full w-full scale-105 object-cover opacity-25 blur-[3px]" />
          <div className="pointer-events-none absolute inset-0 bg-[linear-gradient(180deg,rgba(17,29,21,0.55)_0%,rgba(17,29,21,0.1)_45%,rgba(17,29,21,0.6)_100%)]" aria-hidden />
          <div className="relative mx-auto max-w-[1200px] px-8 text-center">
            <span className="text-sm font-black tracking-tight text-[#FFFDF8] sm:text-lg">{t.featuresTitle}</span>
          </div>

          <div
            ref={featuresOrbitRef}
            className="features-orbit-scene relative mx-auto mt-2 flex min-h-[min(62vh,480px)] w-full max-w-[1400px] items-center justify-center px-4 sm:mt-12 sm:min-h-[min(92vh,760px)] sm:px-6 lg:min-h-[min(95vh,820px)]"
          >
            <div
              ref={featuresCenterRef}
              className="pointer-events-none absolute left-1/2 top-[calc(50%+var(--orbit-center-y-shift))] h-0 w-0 -translate-x-1/2 -translate-y-1/2"
              aria-hidden
            />
            <div
              ref={captionsRef}
              data-in={captionsIn ? "1" : "0"}
              dir="ltr"
              style={{ transform: "translateY(var(--orbit-center-y-shift))" }}
              className="relative z-20 grid w-full max-w-[1000px] grid-cols-[1fr_minmax(8.5rem,11rem)_1fr] items-center gap-x-1 sm:grid-cols-[1fr_17rem_1fr] sm:gap-x-6"
            >
              {[0, 1].map((col) => (
                <div
                  key={col}
                  className={`flex flex-col gap-6 sm:gap-12 ${col === 0 ? "order-1 items-end" : "order-3 items-start"}`}
                >
                  {FEATURE_ORBIT_KEYS.slice(col * 3, col * 3 + 3).map((key, i) => {
                    const idx = col * 3 + i;
                    const Icon = FEATURE_ICONS[idx];
                    const tilt = [-3, 2, -2, 3, -2, 2][idx];
                    return (
                      <div
                        key={key}
                        className={`feature-pop feature-pop-${col === 0 ? "l" : "r"}`}
                        style={{
                          transitionDelay: `${idx * 140 + 100}ms`,
                          marginInline: i === 1 ? (col === 0 ? "0 1.5rem" : "1.5rem 0") : undefined,
                          ["--tilt" as string]: `${tilt}deg`,
                        }}
                      >
                        <div dir={dir} className={`feature-note flex max-w-[9.5rem] flex-col gap-1 sm:max-w-[16rem] sm:gap-1.5 ${col === 0 ? "items-end" : "items-start"}`}>
                          <div className={`flex items-center gap-2 sm:gap-3 ${col === 0 ? "flex-row-reverse" : "flex-row"}`}>
                            <Icon className="h-5 w-5 shrink-0 text-warm-gold sm:h-7 sm:w-7" strokeWidth={1.8} aria-hidden />
                            <span className={`text-[12px] font-extrabold leading-tight text-[#FFFDF8] [text-shadow:0_2px_12px_rgba(0,0,0,0.55)] sm:text-xl ${col === 0 ? "text-end" : "text-start"}`}>
                              {t[key]}
                            </span>
                          </div>
                          <svg viewBox="0 0 80 10" className="feature-squiggle h-2 w-16 text-warm-gold sm:h-2.5 sm:w-24" fill="none" aria-hidden>
                            <path d="M2 6 C10 1, 16 9, 24 5 S38 1, 46 5 S60 9, 78 3" stroke="currentColor" strokeWidth="2.6" strokeLinecap="round" pathLength="1" />
                          </svg>
                        </div>
                      </div>
                    );
                  })}
                </div>
              ))}
              <div className="order-2" aria-hidden />
            </div>
          </div>
        </section>

        <section className="bg-[#EBE6D9] py-24">
          <div className="mx-auto max-w-[1200px] ps-8 pe-8">
            <p className="mb-12 text-center text-xs font-bold uppercase tracking-tight text-warm-brown/70">
              {t.socialProofTrustedBy}
            </p>

            <div className="grid gap-10 md:grid-cols-3 md:gap-8">
              {TESTIMONIAL_TICKETS.map((ticket) => (
                <div
                  key={ticket.quoteKey}
                  className={`mx-auto w-full max-w-[280px] [perspective:1000px] ${ticket.rotationClass}`}
                >
                  <div
                    className={`relative bg-gradient-to-b from-[#FAFAF8] via-[#F6F6F2] to-[#FAFAF8] px-5 py-6 font-miriam`}
                    style={{
                      clipPath: RECEIPT_SERRATED_CLIP,
                      filter: "drop-shadow(0 4px 12px rgba(62,39,35,0.08))",
                      transform: ticket.warpTransform,
                    }}
                  >
                    <div className="relative" dir={dir}>
                      <div className="relative z-10 text-espresso/90">
                        <div className="mb-3 text-center text-[10px] leading-tight">
                          <p>{t.receiptPosHeader}</p>
                          <div className="mt-2 flex justify-between">
                            <span>
                              {t.receiptTable} {ticket.table}
                            </span>
                            <span>
                              {t.receiptCheck} {ticket.check}
                            </span>
                          </div>
                          <div className="flex justify-between">
                            <span>
                              {t.receiptDate} {ticket.date}
                            </span>
                            <span>
                              {t.receiptTime} {ticket.time}
                            </span>
                          </div>
                        </div>

                        <div
                          className="overflow-hidden whitespace-nowrap text-center tracking-[-2px] text-espresso/40 opacity-60 select-none"
                          aria-hidden
                        >
                          {RECEIPT_DIVIDER}
                        </div>

                        <p
                          className="my-3 text-center text-[13px] tracking-[0.35em] text-espresso/75"
                          aria-hidden
                        >
                          ★★★★★
                        </p>

                        <p className="my-5 text-[15px] font-bold leading-relaxed text-espresso">
                          {t[ticket.quoteKey]}
                        </p>

                        <div
                          className="overflow-hidden whitespace-nowrap text-center tracking-[-2px] text-espresso/40 opacity-60 select-none"
                          aria-hidden
                        >
                          {RECEIPT_DIVIDER}
                        </div>

                        <p className="text-xs">
                          {t.receiptCustomer} {t[ticket.customerKey]}
                        </p>
                        <p className="text-xs">
                          {t.receiptRestaurant} {t[ticket.restaurantKey]}
                        </p>

                        <div
                          className="mt-5 h-8 w-full opacity-30"
                          style={{ backgroundImage: RECEIPT_CODE128_BARCODE }}
                          aria-hidden
                        />
                      </div>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </section>

        <div className="landing-faq-pricing-stack">
          <LandingFaq locale={locale} />

          <section ref={pricingRef} className="pricing-below-faq relative overflow-x-clip border-b border-espresso/10 pb-24">
            <div className="mx-auto max-w-[1200px] ps-8 pe-8 text-center">
              <h2 className="mb-6 text-4xl font-black leading-tight text-espresso md:text-5xl">
                {t.pricingTitle}
              </h2>
              <p className="mx-auto mb-16 max-w-2xl text-lg leading-snug text-warm-brown">{t.pricingSub}<br /><span className="text-base">{t.pricingCardTrial}</span></p>

              <div className="relative pt-10 sm:pt-12 md:pt-8">
                <div
                  className="pointer-events-none absolute z-20 flex w-[min(100%,18.5rem)] -translate-x-1/2 -rotate-[4deg] flex-col items-center justify-center rounded-md border border-white/10 bg-[#6B1D1D] px-5 py-3 text-center text-[#FFFDF8] shadow-xl sm:px-6 -top-10 left-1/2 md:-top-6 md:left-1/2 md:w-auto md:max-w-none"
                  aria-hidden
                >
                  <span className="text-xs tracking-wider opacity-90">{t.pricingStickerEyebrow}</span>
                  <span className="my-1 text-xl font-bold leading-tight md:text-2xl">
                    {t.pricingStickerHeadline}
                  </span>
                  <span className="text-sm leading-snug opacity-90">{t.pricingStickerSub}</span>
                </div>

                <div className="grid gap-0 overflow-hidden rounded-sm border border-espresso/15 shadow-sm md:grid-cols-3">
              {PLANS.map((plan) => (
                <div
                  key={plan.key}
                  className={`flex flex-col border-b border-espresso/15 p-10 text-start md:border-b-0 md:border-e last:border-none ${plan.popular ? "bg-parchment/60" : "bg-transparent"}`}
                >
                  {plan.popular ? (
                    <span className="mb-4 text-[10px] font-bold uppercase tracking-tight text-espresso/70">
                      {t.planPopular}
                    </span>
                  ) : (
                    <div className="mb-4 h-[14px]" />
                  )}
                  <h3 className="text-2xl font-bold text-espresso">{t[plan.nameKey]}</h3>
                  <p className="mt-1 mb-8 font-mono text-xs text-warm-brown/70">{t[plan.noteKey]}</p>
                  {(
                    <div className="mb-5 inline-flex self-start rounded-sm border border-espresso/15 bg-kraft/60 p-0.5 text-xs font-semibold" role="group" aria-label={t.billingYearly}>
                      <button type="button" aria-pressed={!yearlyByPlan[plan.key]} onClick={() => setYearlyByPlan((v) => ({ ...v, [plan.key]: false }))} className={`cursor-pointer rounded-sm px-3 py-1 transition ${!yearlyByPlan[plan.key] ? "bg-espresso text-kraft" : "text-warm-brown"}`}>
                        {t.billingMonthly}
                      </button>
                      <button type="button" aria-pressed={!!yearlyByPlan[plan.key]} onClick={() => setYearlyByPlan((v) => ({ ...v, [plan.key]: true }))} className={`cursor-pointer rounded-sm px-3 py-1 transition ${yearlyByPlan[plan.key] ? "bg-espresso text-kraft" : "text-warm-brown"}`}>
                        {t.billingYearly}
                      </button>
                    </div>
                  )}
                  <div className="mb-8 min-h-[4.75rem]">
                    <span dir="ltr" className="inline-flex items-baseline gap-2.5">
                      {yearlyByPlan[plan.key] ? <s className="text-base font-medium text-warm-brown/45">{yearlyOriginalPrice(t[plan.priceKey])}</s> : null}
                      <span className="text-4xl font-black text-espresso">{yearlyByPlan[plan.key] ? yearlyPrice(t[plan.priceKey]) : t[plan.priceKey]}</span>
                    </span>
                    <span className="ms-1 text-sm text-warm-brown/60">{yearlyByPlan[plan.key] ? t.planPeriodYear : t[plan.periodKey]}</span>
                    {yearlyByPlan[plan.key] ? <p className="mt-1 text-xs font-semibold text-fresh-green">{t.billingSave} · {t.planYearlyNote}</p> : null}
                  </div>
                  <ul className="mb-10 flex-1 space-y-4 border-t border-dashed border-espresso/10 pt-8">
                    {t[plan.featuresKey].map((feat) => (
                      <li key={feat} className="flex gap-3 text-sm font-medium leading-snug text-warm-brown">
                        <span className="text-fresh-green">✓</span> {feat}
                      </li>
                    ))}
                  </ul>
                  {plan.key === "studio" ? (
                    <button type="button" onClick={() => openLead("enterprise_plan")} className="w-full cursor-pointer rounded-sm bg-fresh-green py-3 text-xs font-bold uppercase tracking-tight text-kraft transition hover:bg-fresh-green/90 active:translate-y-px inline-block text-center">
                      {t.planTalkCta}
                    </button>
                  ) : (
                    <a data-plan={plan.key} data-interval={yearlyByPlan[plan.key] ? "year" : "month"} href={`/start?lang=${locale}&plan=${plan.key}&interval=${yearlyByPlan[plan.key] ? "year" : "month"}`} className="w-full cursor-pointer rounded-sm bg-fresh-green py-3 text-xs font-bold uppercase tracking-tight text-kraft transition hover:bg-fresh-green/90 active:translate-y-px inline-block text-center">
                      {t.planCta}
                    </a>
                  )}
                </div>
              ))}
                </div>
              </div>
            </div>
          <p className="mt-10 text-center text-sm font-medium text-warm-brown">
            {t.plansCustom}{" "}
            <button type="button" onClick={() => openLead("custom_plan")} className="cursor-pointer underline underline-offset-4 hover:text-espresso">
              {t.plansCustomLink}
            </button>
          </p>
        </section>
        </div>
      </main>

      <footer className="bg-espresso py-12 text-center text-kraft/60">
        <div className="mx-auto flex max-w-[1400px] flex-col items-center justify-between gap-6 ps-10 pe-10 md:flex-row">
          <span className="text-xl font-bold text-kraft">{t.brand}</span>
          <nav className="flex gap-6 text-xs font-medium tracking-tight">
            <a href="/terms" className="hover:text-kraft">{t.footerTerms}</a>
            <a href="/privacy" className="hover:text-kraft">{t.footerPrivacy}</a>
            <CookieSettingsLink className="hover:text-kraft" />
          </nav>
          <p className="text-xs font-medium tracking-tight">
            © {new Date().getFullYear()} — בנוי למסעדנים שאוהבים לארח.
          </p>
        </div>
      </footer>
    </div>
  );
}
