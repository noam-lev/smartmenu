import type { BillingPlan, BillingState } from "./billingApi";

type Messages = {
  nav: string;
  title: string;
  subtitle: string;
  loading: string;
  loadError: string;
  monthly: string;
  yearly: string;
  yearlyNote: string;
  currentPlan: string;
  choose: string;
  redirecting: string;
  manage: string;
  pastDueBanner: string;
  pastDueAction: string;
  processing: string;
  processingSlow: string;
  checkoutFailed: string;
  ownerOnly: string;
  renews: string;
  endsOn: string;
  priceAtCheckout: string;
  perMonth: string;
  perYear: string;
  plan: Record<BillingPlan, { name: string; blurb: string }>;
  state: Record<BillingState, string>;
};

const en: Messages = {
  nav: "Billing",
  title: "Plan and billing",
  subtitle: "Pick a plan to keep your menu live and unlock more features.",
  loading: "Loading…",
  loadError: "Could not load billing details.",
  monthly: "Monthly",
  yearly: "Yearly",
  yearlyNote: "2 months free",
  currentPlan: "Current plan",
  choose: "Choose plan",
  redirecting: "Opening checkout…",
  manage: "Manage subscription",
  pastDueBanner: "Your last payment failed. Update your payment details to keep your plan.",
  pastDueAction: "Update payment",
  processing: "Payment received. Activating your plan…",
  processingSlow: "Still activating. This can take a minute: refresh the page shortly.",
  checkoutFailed: "Could not open checkout. Please try again.",
  ownerOnly: "Only the restaurant owner can manage billing.",
  renews: "Renews on {{date}}",
  endsOn: "Ends on {{date}}",
  priceAtCheckout: "Price shown at checkout",
  perMonth: "/ month",
  perYear: "/ year",
  plan: {
    starter: { name: "Starter", blurb: "One menu, 2 languages, AI menu scanning." },
    pro: { name: "Classic", blurb: "Unlimited languages, AI translation and up to 10 menus." },
    enterprise: { name: "Studio", blurb: "Highest limits for larger or multi-menu venues." },
  },
  state: {
    unavailable: "Online payment is not available yet. Contact us to upgrade.",
    trial: "You are on the free trial.",
    trial_ended: "Your trial has ended. Choose a plan to restore full editing.",
    paid: "Your subscription is active.",
    paid_canceling: "Your subscription is canceled and stays active until the end of the period.",
    past_due: "Your last payment failed. Update your payment method to keep your plan.",
    manual: "Your plan was set by our team.",
  },
};

const he: Messages = {
  nav: "חיוב ותשלום",
  title: "מסלול וחיוב",
  subtitle: "בחרו מסלול כדי להשאיר את התפריט באוויר ולפתוח עוד אפשרויות.",
  loading: "טוען…",
  loadError: "לא הצלחנו לטעון את פרטי החיוב.",
  monthly: "חודשי",
  yearly: "שנתי",
  yearlyNote: "חודשיים במתנה",
  currentPlan: "המסלול הנוכחי",
  choose: "בחירת מסלול",
  redirecting: "פותח את דף התשלום…",
  manage: "ניהול המנוי",
  pastDueBanner: "החיוב האחרון נכשל. עדכנו את פרטי התשלום כדי לשמור על המסלול.",
  pastDueAction: "עדכון תשלום",
  processing: "התשלום התקבל. מפעיל את המסלול…",
  processingSlow: "ההפעלה עדיין מתבצעת. זה יכול לקחת דקה: רעננו את הדף בעוד רגע.",
  checkoutFailed: "לא הצלחנו לפתוח את דף התשלום. נסו שוב.",
  ownerOnly: "רק בעל המסעדה יכול לנהל חיוב.",
  renews: "מתחדש ב־{{date}}",
  endsOn: "מסתיים ב־{{date}}",
  priceAtCheckout: "המחיר מוצג בדף התשלום",
  perMonth: "/ חודש",
  perYear: "/ שנה",
  plan: {
    starter: { name: "סטארטר", blurb: "תפריט אחד, 2 שפות, סריקת תפריט ב־AI." },
    pro: { name: "קלאסיק", blurb: "שפות ללא הגבלה, תרגום ב־AI ועד 10 תפריטים." },
    enterprise: { name: "סטודיו", blurb: "המגבלות הגבוהות ביותר למקומות גדולים או עם כמה תפריטים." },
  },
  state: {
    unavailable: "תשלום אונליין עדיין לא זמין. צרו קשר כדי לשדרג.",
    trial: "אתם בתקופת הניסיון.",
    trial_ended: "תקופת הניסיון הסתיימה. בחרו מסלול כדי לחזור לעריכה מלאה.",
    paid: "המנוי שלכם פעיל.",
    paid_canceling: "המנוי בוטל ויישאר פעיל עד סוף התקופה.",
    past_due: "החיוב האחרון נכשל. עדכנו אמצעי תשלום כדי לשמור על המסלול.",
    manual: "המסלול שלכם הוגדר על ידי הצוות שלנו.",
  },
};

export function billingMessages(locale: string): Messages {
  return locale === "he" ? he : en;
}

export function formatBillingDate(iso: string | null, locale: string): string {
  if (!iso) return "";
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? "" : d.toLocaleDateString(locale === "he" ? "he-IL" : "en-GB");
}
