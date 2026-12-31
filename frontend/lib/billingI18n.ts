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
  receipts: string;
  invoiceNote: string;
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
  changePlanTitle: string;
  currentBadge: string;
  upgrade: string;
  downgrade: string;
  confirmUpgrade: string;
  confirmDowngrade: string;
  confirmYes: string;
  confirmNo: string;
  changing: string;
  upgraded: string;
  scheduled: string;
  pendingChange: string;
  changeFailed: string;
  trialOfferTitle: string;
  trialOfferBody: string;
  trialStart: string;
  payNow: string;
  firstCharge: string;
  confirmTrialSwitch: string;
  confirmPayNow: string;
  keepPlan: string;
  couponLabel: string;
  couponCheck: string;
  couponOnce: string;
  couponMonths: string;
  couponForever: string;
  couponInvalid: string;
  couponTooMany: string;
  couponUnchecked: string;
  plan: Record<BillingPlan, { name: string; features: string[] }>;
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
  receipts: "Receipts and invoices",
  invoiceNote:
    "Receipts and invoices are issued by Polar, our payment provider. Buying as a business? Tick \"I'm purchasing as a business\" on the payment page and enter your tax ID: it cannot be added after you pay.",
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
  changePlanTitle: "Change plan",
  currentBadge: "Current plan",
  upgrade: "Upgrade",
  downgrade: "Downgrade",
  confirmUpgrade: "Switch to {{plan}} ({{interval}}) now? You are charged the prorated difference immediately.",
  confirmDowngrade:
    "Switch to {{plan}} ({{interval}})? You keep your current plan until {{date}}. After that, existing items stay, but you cannot add more than the new plan allows.",
  confirmYes: "Confirm",
  confirmNo: "Cancel",
  changing: "Updating…",
  upgraded: "Done. Your new plan is being activated.",
  scheduled: "Done. The change takes effect on {{date}}.",
  pendingChange: "Scheduled: {{plan}} ({{interval}}) starts on {{date}}.",
  changeFailed: "Could not change the plan. Please try again or use Manage subscription.",
  trialOfferTitle: "Add a card and pay nothing until {{date}}",
  trialOfferBody:
    "You get {{days}} more days free, with at least Classic features whichever plan you pick. The first charge is on {{date}}, and you can cancel before then.",
  trialStart: "Start free, pay on {{date}}",
  payNow: "Pay now",
  firstCharge: "First charge on {{date}}",
  confirmTrialSwitch: "Switch to {{plan}} ({{interval}})? Nothing is charged now. You will be charged for it on {{date}}.",
  confirmPayNow: "Pay for {{plan}} ({{interval}}) now? The trial ends and your card is charged immediately.",
  keepPlan: "Keep this plan",
  couponLabel: "Coupon code",
  couponCheck: "Check",
  couponOnce: "Coupon is valid: the discount applies to your first payment.",
  couponMonths: "Coupon is valid: the discount applies for {{months}} months.",
  couponForever: "Coupon is valid: the discount applies to every payment.",
  couponInvalid: "This code is not valid or has expired.",
  couponTooMany: "Too many codes tried. Try again in an hour.",
  couponUnchecked: "Could not check the code. You can enter it on the payment page and see the price before paying.",
  plan: {
    starter: {
      name: "Starter",
      features: [
        "Branded mobile menu",
        "One menu in 2 languages",
        "AI menu scanning",
        "Upsell rules that raise the check",
      ],
    },
    pro: {
      name: "Classic",
      features: [
        "Everything in Starter",
        "Ordering from the menu, kitchen orders screen and waiter call",
        "Waiter interface, up to 10 waiters",
        "Table map, bill and table closing",
        "Up to 3 menus, switching by time of day",
        "Unlimited languages with AI translation",
      ],
    },
    enterprise: {
      name: "Studio",
      features: [
        "Everything in Classic",
        "Unlimited waiters",
        "Up to 10 menus",
        "More dishes, categories and menu scans",
      ],
    },
  },
  state: {
    unavailable: "Online payment is not available yet. Contact us to upgrade.",
    trial: "You are on the free trial.",
    trial_ended: "Your trial has ended. Choose a plan to restore full editing.",
    card_trial: "Your card is saved. Until the first charge you have at least Classic features.",
    card_trial_canceling: "Your subscription is canceled. You will not be charged.",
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
  receipts: "קבלות וחשבוניות",
  invoiceNote:
    "הקבלות והחשבוניות מונפקות על ידי Polar, ספק תשלומים זר, ואינן חשבונית מס ישראלית. עוסק מורשה? העבירו אותן לרואה החשבון. לחשבונית על שם העסק, סמנו בעמוד התשלום \"I'm purchasing as a business\" ומלאו מספר עוסק. אי אפשר להוסיף אותו אחרי התשלום.",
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
  changePlanTitle: "שינוי מסלול",
  currentBadge: "המסלול הנוכחי",
  upgrade: "שדרוג",
  downgrade: "הורדת מסלול",
  confirmUpgrade: "לעבור עכשיו ל{{plan}} ({{interval}})? תחויבו מיד בהפרש היחסי.",
  confirmDowngrade:
    "לעבור ל{{plan}} ({{interval}})? המסלול הנוכחי נשאר עד {{date}}. אחר כך הפריטים הקיימים נשארים, אבל אי אפשר להוסיף מעבר למה שהמסלול החדש מאפשר.",
  confirmYes: "אישור",
  confirmNo: "ביטול",
  changing: "מעדכן…",
  upgraded: "בוצע. המסלול החדש מופעל כעת.",
  scheduled: "בוצע. השינוי ייכנס לתוקף ב־{{date}}.",
  pendingChange: "מתוכנן: {{plan}} ({{interval}}) יתחיל ב־{{date}}.",
  changeFailed: "לא הצלחנו לשנות מסלול. נסו שוב או השתמשו בניהול המנוי.",
  trialOfferTitle: "מוסיפים כרטיס ולא משלמים עד {{date}}",
  trialOfferBody:
    "מקבלים עוד {{days}} ימים בחינם, עם יכולות קלאסי לפחות בכל מסלול שתבחרו. החיוב הראשון ב-{{date}}, ואפשר לבטל לפני כן.",
  trialStart: "מתחילים בחינם, משלמים ב-{{date}}",
  payNow: "תשלום עכשיו",
  firstCharge: "חיוב ראשון ב-{{date}}",
  confirmTrialSwitch: "לעבור ל{{plan}} ({{interval}})? לא יחויב כלום עכשיו. החיוב על המסלול יהיה ב-{{date}}.",
  confirmPayNow: "לשלם עכשיו על {{plan}} ({{interval}})? תקופת הניסיון תסתיים והכרטיס יחויב מיד.",
  keepPlan: "להישאר במסלול הזה",
  couponLabel: "קוד קופון",
  couponCheck: "בדיקה",
  couponOnce: "הקופון תקף: ההנחה חלה על התשלום הראשון.",
  couponMonths: "הקופון תקף: ההנחה חלה למשך {{months}} חודשים.",
  couponForever: "הקופון תקף: ההנחה חלה על כל תשלום.",
  couponInvalid: "הקוד לא תקף או שפג תוקפו.",
  couponTooMany: "נוסו יותר מדי קודים. אפשר לנסות שוב בעוד שעה.",
  couponUnchecked: "לא הצלחנו לבדוק את הקוד. אפשר להזין אותו בדף התשלום ולראות את המחיר לפני שמשלמים.",
  plan: {
    starter: {
      name: "סטארטר",
      features: [
        "תפריט נייד ממותג",
        "תפריט אחד ב־2 שפות",
        "סריקת תפריט ב־AI",
        "חוקי Upsell להעלאת המכירות",
      ],
    },
    pro: {
      name: "קלאסיק",
      features: [
        "כל מה שיש בסטארטר",
        "הזמנות מהתפריט, מסך הזמנות במטבח וקריאה למלצר",
        "ממשק למלצרים, עד 10 מלצרים",
        "מפת שולחנות, חשבון וסגירת שולחן",
        "עד 3 תפריטים, עם החלפה לפי שעות היום",
        "שפות ללא הגבלה עם תרגום ב־AI",
      ],
    },
    enterprise: {
      name: "סטודיו",
      features: [
        "כל מה שיש בקלאסיק",
        "מלצרים ללא הגבלה",
        "עד 10 תפריטים",
        "יותר מנות, קטגוריות וסריקות תפריט",
      ],
    },
  },
  state: {
    unavailable: "תשלום אונליין עדיין לא זמין. צרו קשר כדי לשדרג.",
    trial: "אתם בתקופת הניסיון.",
    trial_ended: "תקופת הניסיון הסתיימה. בחרו מסלול כדי לחזור לעריכה מלאה.",
    card_trial: "הכרטיס נשמר. עד החיוב הראשון יש לכם לפחות את יכולות קלאסי.",
    card_trial_canceling: "המנוי בוטל. לא תחויבו.",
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
