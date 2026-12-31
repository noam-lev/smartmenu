// DRAFT billing/refund wording (Dec 2026): have a lawyer review sections 5 and 7 before relying on it.
import { LEGAL as L } from "./config";

export type Section = { h: string; p: string[] };

export const TERMS_HE: Section[] = [
  { h: "1. מי אנחנו ומה השירות", p: [
    `Tafrito (״השירות״) מופעל על ידי ${L.operator} (״אנחנו״). השירות מאפשר לבעלי מסעדות להפוך תמונה של תפריט לתפריט דיגיטלי, לפרסם אותו, ולסועדים לעיין בו.`,
    "השימוש בשירות, לרבות יצירת חשבון, מהווה הסכמה לתנאים אלה. אם אינכם מסכימים, אל תשתמשו בשירות.",
  ]},
  { h: "2. חשבון ואחריות המשתמש", p: [
    "יש למסור פרטים נכונים ולשמור על סודיות פרטי ההתחברות. אתם אחראים לכל פעולה שנעשית בחשבונכם.",
    "השירות מיועד לבעלי עסקים ולבני 18 ומעלה, או לקטינים בהסכמת ובאחריות הורה או אפוטרופוס.",
    "בשלב זה ניתן להחזיק מספר מוגבל של מסעדות לחשבון. אפשר לבקש הגדלה מאתנו.",
  ]},
  { h: "3. התוכן שלכם", p: [
    "תמונות התפריט, הטקסטים, המחירים והתמונות שאתם מעלים (״התוכן״) נשארים בבעלותכם. אתם מעניקים לנו רישיון לא בלעדי, עולמי וללא תמלוגים לאחסן, לעבד (לרבות באמצעות בינה מלאכותית), לתרגם, להציג ולהפיץ את התוכן, לצורך הפעלת השירות עבורכם בלבד.",
    "אתם מצהירים שיש לכם הזכות להעלות את התוכן, ושאינו מפר זכויות של אחרים ואינו מכיל תוכן בלתי חוקי, פוגעני או מטעה.",
    "הסריקה והתרגום נעשים באופן אוטומטי ועלולים להכיל טעויות, ובכלל זה במחירים, בהרכב מנות ובמידע על אלרגנים. באחריותכם לבדוק ולתקן את התפריט לפני הפרסום ובכל שינוי. איננו אחראים לדיוק המידע המוצג לסועדים.",
  ]},
  { h: "4. שימוש אסור", p: [
    "אסור להשתמש בשירות באופן בלתי חוקי, לפגוע בו או בזמינותו, לעקוף מגבלות או מנגנוני הגנה, לבצע סריקה אוטומטית של השירות, להעלות קוד זדוני, או להתחזות לאחר.",
    "אנחנו רשאים להשעות או להסיר תוכן או חשבון שמפר תנאים אלה או את הדין, בהתראה כשניתן ובלעדיה כשיש חשש לפגיעה.",
  ]},
  { h: "5. תקופת ניסיון, תוכניות ותשלום", p: [
    "מסעדה חדשה מקבלת תקופת ניסיון של 30 יום ללא תשלום. מגבלות השימוש (למשל מספר סריקות) מפורטות באתר ועשויות להשתנות.",
    "אפשר, בזמן תקופת הניסיון, להוסיף אמצעי תשלום ולבחור תוכנית. במקרה כזה החיוב הראשון יהיה 60 יום מיום פתיחת המסעדה, והמנוי יתחדש אוטומטית מאותו מועד. ביטול לפני מועד החיוב הראשון, מעמוד החיוב, לא יחויב בדבר. המסלול הזה ניתן פעם אחת ללקוח.",
    "בתום הניסיון נדרש מעבר לתוכנית בתשלום. אם לא תעברו, ניתן שבוע חסד שבו הניהול זמין לקריאה בלבד, ולאחריו התפריט יוסר מהאוויר ובהמשך יימחק. נשלח תזכורות לכתובת המייל שבחשבון לפני כל שלב.",
    "מחירי התוכניות מוצגים בעמוד החיוב באתר, לפני תחילת החיוב. החיוב הוא מנוי חוזר, חודשי או שנתי לפי בחירתכם, ומתחדש אוטומטית בסוף כל תקופה עד שתבטלו אותו.",
    "התשלום ובחירת אמצעי התשלום מבוצעים דרך Polar, שפועלת כסוחר הרשום (Merchant of Record) ומוכרת לכם את המנוי, גובה את התשלום, מחשבת ומעבירה מסים (כגון מע״מ או מס מכירות) ומנפיקה קבלות וחשבוניות. Polar היא ספק זר, ולכן המסמכים שלה אינם חשבונית מס ישראלית. פרטי כרטיס האשראי נמסרים ל־Polar ואינם נשמרים אצלנו. התשלום כפוף גם לתנאים של Polar. ייתכן שהמחיר הסופי יכלול מס בהתאם למדינתכם.",
    "ביטול: אפשר לבטל את המנוי בכל עת מעמוד החיוב. הביטול נכנס לתוקף בסוף התקופה ששולמה, והשירות ממשיך לפעול עד אז. לא יהיו חיובים נוספים לאחר מכן.",
    "החזר כספי: אם ביטלתם בתוך 14 ימים מהחיוב הראשון שלכם, תקבלו החזר מלא על אותו חיוב. לאחר 14 הימים אין החזר על תקופה ששולמה, גם אם לא נעשה בה שימוש מלא. חידוש אוטומטי אינו מקנה זכות להחזר חדש. אין בכך כדי לגרוע מזכויות שאי אפשר להתנות עליהן בדין. לבקשת החזר פנו אלינו בדוא״ל.",
    "שדרוג והורדת תוכנית: שדרוג חל מיד. בהורדת תוכנית נשארים בתוכנית הנוכחית עד סוף התקופה, ובמעבר לתוכנית קטנה ייתכן שלא יהיה אפשר להוסיף תוכן מעל המכסה החדשה. אם החיוב נכשל, נשלח התראה ונבצע ניסיונות חיוב חוזרים; אם החיוב לא יצליח, המנוי יסתיים והחשבון יעבור לתקופת חסד כמתואר לעיל.",
    "אנחנו רשאים לשנות מחירים בהודעה מראש של 30 יום לפחות. השינוי יחול על תקופת החיוב הבאה, ואפשר לבטל לפניו.",
  ]},
  { h: "6. קניין רוחני", p: [
    "השירות, התוכנה, העיצוב והסימנים שלנו שייכים לנו או למעניקי הרישיון שלנו. אין בתנאים אלה העברת זכויות מעבר לרישיון שימוש אישי, מוגבל ובלתי ניתן להעברה בהתאם לתנאים.",
  ]},
  { h: "7. שירותי צד שלישי", p: [
    "השירות נשען על ספקים חיצוניים (אחסון, מסד נתונים, דוא״ל, עיבוד תמונות, בינה מלאכותית ותשלומים). פירוט במדיניות הפרטיות. אנחנו לא אחראים לשירותי צד שלישי שאינם בשליטתנו, ובכלל זה לתקלות אצלם.",
  ]},
  { h: "8. הסרת אחריות והגבלת אחריות", p: [
    "השירות ניתן כפי שהוא (AS IS) וכפי שהוא זמין, ללא התחייבות לזמינות רציפה או לאי־קיום תקלות.",
    "במידה המרבית המותרת בדין, לא נהיה אחראים לנזק עקיף, תוצאתי, אובדן רווחים או אובדן מידע. האחריות הכוללת שלנו כלפיכם מוגבלת לסכום ששילמתם לנו ב־12 החודשים שקדמו לאירוע, ואם לא שילמתם, ל־100 ש״ח.",
    "אין באמור כדי לשלול אחריות שאי אפשר להגביל על פי דין, ובכלל זה לצרכנים באיחוד האירופי או במדינות אחרות שבהן הזכויות אינן ניתנות להתנאה.",
  ]},
  { h: "9. שיפוי", p: [
    "אתם מסכימים לשפות אותנו על תביעות, נזקים והוצאות סבירות שנובעים מהתוכן שהעליתם או מהפרת תנאים אלה על ידיכם.",
  ]},
  { h: "10. סיום", p: [
    "אפשר להפסיק להשתמש בשירות ולבקש מחיקת חשבון בכל עת, בפנייה אלינו. אנחנו רשאים להפסיק את השירות או חלקים ממנו בהודעה סבירה מראש.",
    "סעיפים שמטבעם נועדו לשרוד (קניין רוחני, הגבלת אחריות, שיפוי, דין חל) ימשיכו לחול.",
  ]},
  { h: "11. שינויים בתנאים", p: [
    "נוכל לעדכן את התנאים. שינוי מהותי יימסר בהודעה באתר או במייל, ושימוש בשירות אחריו מהווה הסכמה. התאריך בראש העמוד מציין את העדכון האחרון.",
  ]},
  { h: "12. דין חל וסמכות שיפוט", p: [
    "על התנאים יחול הדין הישראלי, וסמכות השיפוט הבלעדית נתונה לבתי המשפט המוסמכים בתל אביב־יפו, ללא תחולת כללי ברירת הדין.",
    "לצרכנים באיחוד האירופי: הוראה זו אינה גורעת מההגנות המחייבות של דין מדינת מגוריכם ומזכותכם לפנות לערכאות שם. ללקוחות בארצות הברית: ויתור על תובענה ייצוגית אינו חל במידה שהדין המקומי אוסר זאת.",
  ]},
  { h: "13. יצירת קשר", p: [
    `${L.operator}. דוא״ל: ${L.email}`,
    "הודעות לפי תנאים אלה נשלחות בדוא״ל: אלינו לכתובת שלמעלה, ואליכם לכתובת הדוא״ל שבחשבון.",
  ] },
];

export const TERMS_EN: Section[] = [
  { h: "1. Who we are and what the service is", p: [
    `Tafrito (the "Service") is operated by ${L.operatorEn} ("we"). It lets restaurant owners turn a photo of a menu into a digital menu, publish it, and lets diners browse it.`,
    "By using the Service, including creating an account, you agree to these Terms. If you do not agree, do not use the Service.",
  ]},
  { h: "2. Accounts and responsibility", p: [
    "Provide accurate information and keep your sign-in credentials secure. You are responsible for all activity under your account.",
    "The Service is intended for businesses and people 18 or older, or minors with the consent and responsibility of a parent or guardian.",
    "Each account can currently hold a limited number of restaurants. You may ask us to raise the limit.",
  ]},
  { h: "3. Your content", p: [
    "You keep ownership of the menu photos, text, prices and images you upload (\"Content\"). You grant us a non-exclusive, worldwide, royalty-free license to store, process (including with AI), translate, display and distribute the Content solely to operate the Service for you.",
    "You represent that you have the right to upload the Content and that it does not infringe others' rights or contain unlawful, offensive or misleading material.",
    "Scanning and translation are automated and may contain errors, including prices, dish composition and allergen information. You are responsible for reviewing and correcting your menu before publishing and after every change. We are not responsible for the accuracy of information shown to diners.",
  ]},
  { h: "4. Prohibited use", p: [
    "Do not use the Service unlawfully, harm it or its availability, bypass limits or protections, scrape it automatically, upload malicious code, or impersonate others.",
    "We may suspend or remove content or accounts that violate these Terms or the law, with notice where practical and without notice where there is a risk of harm.",
  ]},
  { h: "5. Trial, plans and payment", p: [
    "A new restaurant receives a free 30-day trial. Usage limits (for example the number of scans) are described on the site and may change.",
    "During the trial you may add a payment method and choose a plan. The first charge is then made 60 days after the restaurant was created, and the subscription renews automatically from that date. If you cancel on the billing page before the first charge, you pay nothing. This option is available once per customer.",
    "After the trial a paid plan is required. If you do not upgrade, you get a one-week grace period with read-only access, after which the menu is taken offline and later deleted. We send reminders to your account email before each stage.",
    "Plan prices are shown on the billing page before you are charged. A plan is a recurring subscription, monthly or yearly as you choose, that renews automatically at the end of each period until you cancel.",
    "Payments are handled by Polar, which acts as the Merchant of Record: it sells you the subscription, collects payment, calculates and remits taxes (such as VAT or sales tax) and issues receipts and invoices. Polar is a non-Israeli company, so its documents are not Israeli tax invoices (חשבונית מס). Your card details go to Polar and are not stored by us. Polar's terms also apply to the payment. The final price may include tax depending on your country.",
    "Cancellation: you can cancel at any time from the billing page. Cancellation takes effect at the end of the paid period, and the Service keeps working until then. You are not charged again afterwards.",
    "Refunds: if you cancel within 14 days of your first charge, you get a full refund of that charge. After those 14 days there is no refund for a period already paid, even if it was not fully used. Automatic renewals do not create a new refund right. This does not limit rights that cannot be waived by law. To request a refund, email us.",
    "Upgrades and downgrades: an upgrade applies immediately. When you downgrade you stay on your current plan until the end of the period, and on a smaller plan you may be unable to add content beyond the new limits. If a payment fails we notify you and retry the charge; if it still fails, the subscription ends and the account moves to the grace period described above.",
    "We may change prices with at least 30 days' notice. The change applies from the next billing period, and you may cancel before it.",
  ]},
  { h: "6. Intellectual property", p: [
    "The Service, software, design and marks belong to us or our licensors. These Terms grant only a personal, limited, non-transferable right to use the Service in accordance with them.",
  ]},
  { h: "7. Third-party services", p: [
    "The Service relies on third-party providers (hosting, database, email, image processing, AI and payments), described in the Privacy Policy. We are not responsible for third-party services outside our control, including their outages.",
  ]},
  { h: "8. Disclaimer and limitation of liability", p: [
    "The Service is provided \"AS IS\" and \"AS AVAILABLE\", without any promise of uninterrupted or error-free operation.",
    "To the maximum extent permitted by law, we are not liable for indirect, consequential or incidental damages, lost profits or lost data. Our total liability to you is limited to the amount you paid us in the 12 months before the event, or 100 NIS if you paid nothing.",
    "Nothing here excludes liability that cannot be limited by law, including consumer rights in the EU and other places where such rights cannot be waived.",
  ]},
  { h: "9. Indemnity", p: [
    "You agree to indemnify us for reasonable claims, damages and costs arising from Content you upload or your breach of these Terms.",
  ]},
  { h: "10. Termination", p: [
    "You may stop using the Service and ask us to delete your account at any time. We may end the Service or parts of it with reasonable notice.",
    "Provisions that by nature should survive (intellectual property, limitation of liability, indemnity, governing law) continue to apply.",
  ]},
  { h: "11. Changes to the Terms", p: [
    "We may update these Terms. Material changes will be announced on the site or by email, and continued use means acceptance. The date at the top shows the latest update.",
  ]},
  { h: "12. Governing law and jurisdiction", p: [
    "These Terms are governed by the laws of Israel, and the competent courts of Tel Aviv-Jaffa have exclusive jurisdiction, without regard to conflict-of-laws rules.",
    "EU consumers: this does not affect the mandatory protections of your country of residence or your right to bring claims in its courts. US customers: any class-action waiver does not apply where local law prohibits it.",
  ]},
  { h: "13. Contact", p: [
    `${L.operatorEn}. Email: ${L.email}`,
    "Notices under these Terms are sent by email: to us at the address above, and to you at the email address on your account.",
  ] },
];
