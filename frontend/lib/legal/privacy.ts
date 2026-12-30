import { LEGAL as L } from "./config";
import type { Section } from "./terms";

export const PRIVACY_HE: Section[] = [
  { h: "1. כללי", p: [
    `מדיניות זו מסבירה איזה מידע ${L.operator} (״אנחנו״) אוספים במסגרת Tafrito, למה, ומה הזכויות שלכם. היא נכתבה בהתאם לחוק הגנת הפרטיות הישראלי, ל־GDPR האירופי, ולחוקי הפרטיות בארצות הברית, ובהם CCPA/CPRA של קליפורניה.`,
    "אנחנו בעלי המאגר ביחס לחשבונות בעלי המסעדות. ביחס לתוכן התפריט שבעלי מסעדות מעלים, אנחנו מעבדים אותו עבורם.",
  ]},
  { h: "2. איזה מידע אנחנו אוספים", p: [
    "חשבון: כתובת דוא״ל, שם ותמונת פרופיל אם התחברתם עם Google, ואישור התנאים (כולל מועד האישור).",
    "המסעדה: שם, כתובת אינטרנט, שפה, מטבע, תמונות התפריט, התפריט המפוענח, מחירים, תמונות שתעלו.",
    "פעולות בחשבון: סריקה (משך, מספר תמונות ומנות, הצלחה או כישלון), מספר התיקונים לפני הפרסום, פרסום תפריט, הגדרות ההזמנות והוספת מלצרים, הגעה למגבלת תוכנית, שינויים במנוי וקישור הקמפיין שדרכו נרשמתם (אם היה). האירועים נשלחים ל־PostHog עם מזהה חשבון, בלי שם, דוא״ל או תוכן התפריט.",
    "שימוש ואבטחה: כתובת IP, מועדי סריקה, ונתוני טכניים (דפדפן, מכשיר, יומני שרת) לצורך מניעת ניצול לרעה, מכסות ותפעול.",
    "סועדים שצופים בתפריט: איננו מבקשים מהם להתחבר ואיננו יוצרים להם פרופיל. כדי להראות למסעדה סטטיסטיקה אנחנו סופרים צפיות בתפריט, מנות וקטגוריות שנצפו, שפה, מקור ההגעה (קוד QR או קישור) וזמן הטעינה, בלי עוגיות ובלי לשמור כתובת IP: מבקרים מופרדים באמצעות טביעה מוצפנת שמתחלפת בכל יום. הרשומות הגולמיות נמחקות אחרי 30 יום ונשארים רק סיכומים יומיים. נאסף מידע טכני בסיסי (למשל IP ויומני שרת) הנדרש לתפעול ולאבטחה.",
    "הזמנות וקריאות למלצר: כשסועד שולח הזמנה נשמרים פרטי ההזמנה, מספר השולחן, שם וטלפון אם נמסרו והערות, וכן מזהה מכשיר אקראי וטביעה מוצפנת (hash) של כתובת ה־IP לצורך מניעת הטרדה. המידע מוצג לצוות המסעדה, ואנחנו מעבדים אותו עבורה.",
  ]},
  { h: "3. למה אנחנו משתמשים במידע", p: [
    "הפעלת השירות (יצירת התפריט והצגתו), אימות והתחברות, מניעת הונאה וניצול לרעה, שליחת הודעות שירות (ברוך הבא, תזכורות על סיום ניסיון, אבטחה), שיפור השירות, ועמידה בדרישות החוק.",
    "בסיס חוקי לפי ה־GDPR: ביצוע החוזה איתכם, אינטרס לגיטימי (אבטחה ושיפור), הסכמה (כשנדרשת), וחובה חוקית.",
    "איננו מוכרים מידע אישי, איננו משתפים אותו לצורך פרסום ממוקד, ואיננו משתמשים בתוכן שלכם לאימון מודלים שלנו.",
  ]},
  { h: "4. עם מי אנחנו משתפים (ספקי משנה)", p: [
    "Supabase: מסד נתונים והתחברות. Vercel: אירוח האתר. Railway: אירוח השרת. Cloudinary: אחסון ועיבוד תמונות. OpenAI: קריאת תמונות התפריט ותרגומן. Resend: שליחת דוא״ל. Cloudflare: הגנה מפני בוטים (Turnstile). Polar: תשלומים וחיוב (סוחר רשום). Google: התחברות, כשבוחרים בה. PostHog (שרתים באיחוד האירופי): סטטיסטיקת שימוש באתר ואצל בעלי המסעדות, ודיווחי שגיאות.",
    "הספקים מעבדים מידע עבורנו על פי הסכמי עיבוד נתונים ורק לצורך מתן השירות. תוכן התפריט נשלח ל־OpenAI דרך ה־API שלו; לפי תנאיו כיום, מידע שנשלח דרך ה־API אינו משמש לאימון מודלים.",
    "תשלומים: כשאתם רוכשים מנוי, Polar היא הסוחרת הרשומה ובעלת המאגר ביחס לפרטי התשלום שלכם (כרטיס אשראי, כתובת חיוב, מזהה מס). אנחנו לא רואים ולא שומרים את פרטי הכרטיס, ומקבלים מ־Polar רק מזהה לקוח ומנוי, התוכנית, מחזור החיוב וסטטוס התשלום. השימוש של Polar במידע כפוף למדיניות הפרטיות שלה.",
    "נוכל גם למסור מידע אם נידרש לכך בדין, או במסגרת מיזוג או מכירת עסק, בכפוף לאותן הגנות.",
  ]},
  { h: "5. העברה בין־לאומית", p: [
    "הספקים שלנו עשויים לעבד מידע מחוץ לישראל ולאזור הכלכלי האירופי, לרבות בארצות הברית. כשנדרש, ההעברה נשענת על מנגנונים חוקיים כגון סעיפים חוזיים סטנדרטיים (SCC), החלטת הלימות או מסגרת Data Privacy Framework, ועל הכרה של ישראל כמדינה מספקת בידי האיחוד האירופי.",
  ]},
  { h: "6. כמה זמן שומרים", p: [
    "חשבון ומסעדה פעילים: כל עוד הם פעילים. טיוטות הרשמה שלא פורסמו: עד 30 יום.",
    "בסיום ניסיון ללא תשלום: שבוע חסד, אחריו הסרה מהאוויר ומחיקה רכה, ומחיקה סופית כעבור 90 יום.",
    "הזמנות: שם, טלפון, הערות, מזהה המכשיר וטביעת כתובת ה־IP נמחקים אחרי 30 יום. אחרי 90 יום ההזמנה עצמה נמחקת, ונשאר רק סיכום יומי למסעדה (מספר הזמנות, סכומים וכמויות לפי מנה) בלי פרטים מזהים.",
    "יומני אבטחה ונתוני מכסות: תקופה קצרה הנדרשת למטרות אלה. מידע שנדרש לפי דין (למשל חשבוניות) יישמר כנדרש.",
  ]},
  { h: "7. הזכויות שלכם", p: [
    "אתם רשאים לבקש לעיין במידע, לתקן אותו, למחוק אותו, להגביל או להתנגד לעיבוד, לקבל עותק נייד (GDPR), לבטל הסכמה, ולהגיש תלונה לרשות הפיקוח (בישראל: הרשות להגנת הפרטיות; באיחוד: הרשות במדינתכם).",
    "תושבי קליפורניה וארצות אחרות בארה״ב רשאים לדעת, למחוק ולתקן מידע, וכן לבקש לא למכור או לשתף אותו. אנחנו לא מוכרים מידע אישי ולא נפלה בכם בשל מימוש זכויות אלה.",
    `למימוש זכויות פנו אלינו: ${L.email}. נשיב בתוך 30 יום.`,
  ]},
  { h: "8. עוגיות ואחסון מקומי", p: [
    "אנחנו משתמשים בעוגיות ואחסון מקומי הכרחיים, לצורך התחברות, זיכרון העדפת שפה, עגלת הקניות, ההזמנה האחרונה ומזהה מכשיר אקראי לשליחת הזמנות. איננו משתמשים בעוגיות פרסום או מעקב. Cloudflare Turnstile עשוי להציב אותות טכניים לזיהוי בוטים. סטטיסטיקה (PostHog, Vercel Analytics ו-Speed Insights): אם אישרת, אנחנו מודדים ביקורים, מקור ההגעה, שלבי ההרשמה, שגיאות ומהירות טעינה, ושומרים מזהה באחסון המקומי; כשאתם מחוברים, המדידה משויכת לחשבון. אם דחית, PostHog רק סופר את הביקור באופן אנונימי (מזהה יומי שמחושב בשרת), בלי לשמור כלום במכשיר. לפני שבחרתם לא נשלח דבר. בדפי התפריט שהסועדים רואים PostHog לא פועל כלל. ניתן לשנות את הבחירה בכל עת דרך \"הגדרות עוגיות\" בתחתית העמוד.",
  ]},
  { h: "9. אבטחה", p: [
    "אנחנו נוקטים אמצעים סבירים: הצפנה בתעבורה, הרשאות לפי חשבון והפרדה בין מסעדות. אין מערכת חסינה לחלוטין. במקרה של אירוע אבטחה נודיע לפי הדין.",
  ]},
  { h: "10. ילדים", p: ["השירות אינו מיועד לילדים מתחת לגיל 16 ואיננו אוספים מהם מידע ביודעין."] },
  { h: "11. חובת מסירת מידע", p: ["מסירת המידע היא ביוזמתכם. ללא פרטי החשבון והמסעדה לא נוכל להפעיל את השירות."] },
  { h: "12. שינויים ויצירת קשר", p: [
    "נעדכן מדיניות זו מעת לעת ונציין את תאריך העדכון בראש העמוד. שינוי מהותי יימסר באתר או במייל.",
    `${L.operator}, ${L.address}. דוא״ל: ${L.email}`,
  ]},
];

export const PRIVACY_EN: Section[] = [
  { h: "1. General", p: [
    `This policy explains what information ${L.operatorEn} ("we") collect through Tafrito, why, and your rights. It is written to meet Israeli privacy law, the EU GDPR and US privacy laws including California's CCPA/CPRA.`,
    "We are the controller for restaurant-owner accounts. For menu content that owners upload, we process it on their behalf.",
  ]},
  { h: "2. What we collect", p: [
    "Account: email address, name and profile picture if you sign in with Google, and your acceptance of the Terms (with timestamp).",
    "Restaurant: name, web address, language, currency, menu photos, the parsed menu, prices, and images you upload.",
    "Account activity: scans (duration, number of photos and dishes, success or failure), how many corrections were made before publishing, menu publishing, ordering settings and waiters added, plan limits reached, subscription changes and the campaign link you signed up through (if any). These events are sent to PostHog with an account ID, without your name, email or menu content.",
    "Usage and security: IP address, scan timestamps, and technical data (browser, device, server logs) for abuse prevention, quotas and operations.",
    "Diners viewing a menu: we do not ask them to sign in and do not build profiles. To show the restaurant its statistics we count menu views, the dishes and categories looked at, the language, how the menu was reached (QR code or link) and load time, without cookies and without storing IP addresses: visitors are told apart by a hash that changes every day. Raw records are deleted after 30 days and only daily totals remain. Basic technical data (such as IP and server logs) is processed for operation and security.",
    "Orders and waiter calls: when a diner sends an order we store its contents, the table number, the name and phone number if given, any notes, a random device identifier and a hash of the IP address to prevent abuse. The restaurant's staff see it, and we process it on the restaurant's behalf.",
  ]},
  { h: "3. Why we use it", p: [
    "To run the Service (create and show the menu), authenticate you, prevent fraud and abuse, send service messages (welcome, trial-ending reminders, security), improve the Service, and comply with law.",
    "GDPR legal bases: performance of our contract with you, legitimate interests (security and improvement), consent where required, and legal obligation.",
    "We do not sell personal information, do not share it for targeted advertising, and do not use your content to train our own models.",
  ]},
  { h: "4. Who we share it with (sub-processors)", p: [
    "Supabase: database and authentication. Vercel: website hosting. Railway: server hosting. Cloudinary: image storage and processing. OpenAI: reading and translating menu images. Resend: email delivery. Cloudflare: bot protection (Turnstile). Polar: payments and billing (Merchant of Record). Google: sign-in, if you choose it. PostHog (hosted in the EU): usage statistics for our site and restaurant owners, and error reports.",
    "Providers process data for us under data processing agreements and only to provide the Service. Menu content is sent to OpenAI through its API; under its current terms, data sent through the API is not used to train models.",
    "Payments: when you buy a subscription, Polar is the Merchant of Record and the controller of your payment details (card, billing address, tax ID). We do not see or store card details; we receive from Polar only a customer and subscription ID, the plan, the billing interval and the payment status. Polar's use of data is governed by its own privacy policy.",
    "We may also disclose information if required by law, or in a merger or sale of the business, subject to the same protections.",
  ]},
  { h: "5. International transfers", p: [
    "Our providers may process data outside Israel and the European Economic Area, including in the United States. Where required, transfers rely on lawful mechanisms such as Standard Contractual Clauses, adequacy decisions or the Data Privacy Framework, and on the EU's recognition of Israel as adequate.",
  ]},
  { h: "6. Retention", p: [
    "Active accounts and restaurants: while they remain active. Unpublished signup drafts: up to 30 days.",
    "Unpaid trial end: a one-week grace period, then the menu goes offline and is soft-deleted, with permanent deletion after 90 days.",
    "Orders: the name, phone number, notes, device identifier and IP address hash are erased after 30 days. After 90 days the order itself is deleted and only a daily summary per restaurant remains (number of orders, amounts and quantities per dish), with nothing that identifies a diner.",
    "Security logs and quota data: a short period needed for those purposes. Data we must keep by law (such as invoices) is kept as required.",
  ]},
  { h: "7. Your rights", p: [
    "You may request access, correction, deletion, restriction or objection, a portable copy (GDPR), withdraw consent, and complain to a supervisory authority (in Israel the Privacy Protection Authority; in the EU the authority in your country).",
    "California and other US residents may know, delete and correct their information and opt out of its sale or sharing. We do not sell personal information and will not discriminate against you for exercising these rights.",
    `To exercise your rights contact ${L.email}. We respond within 30 days.`,
  ]},
  { h: "8. Cookies and local storage", p: [
    "We use strictly necessary cookies and local storage, for sign-in, remembering your language and your cart, your last order and a random device identifier used when you send an order. We use no advertising or tracking cookies. Cloudflare Turnstile may set technical signals to detect bots. Statistics (PostHog, Vercel Analytics and Speed Insights): if you accept, we measure visits, where you came from, signup steps, errors and page speed, and keep an identifier in local storage; while you are signed in, this is linked to your account. If you decline, PostHog only counts the visit anonymously (a daily identifier computed on its server), with nothing kept on your device. Nothing is sent before you choose. PostHog does not run on the menu pages diners see. You can change your choice at any time via \"Cookie settings\" at the bottom of the page.",
  ]},
  { h: "9. Security", p: [
    "We take reasonable measures: encryption in transit, per-account permissions and separation between restaurants. No system is perfectly secure. We will notify of security incidents as the law requires.",
  ]},
  { h: "10. Children", p: ["The Service is not intended for children under 16 and we do not knowingly collect their data."] },
  { h: "11. Providing data", p: ["Providing data is voluntary, but without account and restaurant details we cannot provide the Service."] },
  { h: "12. Changes and contact", p: [
    "We update this policy from time to time and show the update date at the top. Material changes will be announced on the site or by email.",
    `${L.operatorEn}, ${L.addressEn}. Email: ${L.email}`,
  ]},
];
