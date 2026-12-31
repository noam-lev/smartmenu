"""Email copy for the card trial: welcome after the card is added, and the reminder before the first charge.

Merged into `copy.TEMPLATES` at the bottom of copy.py. {date} is the day of the first charge, {plan} the
plan that will be charged and {amount} its price before tax.
"""

from __future__ import annotations

PLAN_NAMES: dict[str, str] = {"starter": "Starter", "pro": "Classic", "enterprise": "Studio"}
PLAN_NAMES_HE: dict[str, str] = {"starter": "בסיסי", "pro": "קלאסי", "enterprise": "סטודיו"}

CARD_TRIAL_TEMPLATES: dict[str, dict[str, tuple[str, str, str]]] = {
    "card_welcome": {
        "en": ("Your card is saved: {name} is free until {date}", "Your free trial is extended", "Until {date}, {name} has at least all the Classic features, free of charge.\n\nOn {date} your {plan} plan starts and your card is charged. From then on you have what that plan includes. To cancel before then and pay nothing, open the billing page."),
        "he": ("הכרטיס נשמר: {name} בחינם עד {date}", "תקופת הניסיון שלכם הוארכה", "עד {date} יש ל-{name} לפחות את כל יכולות המסלול קלאסי, בלי תשלום.\n\nב-{date} מתחיל מסלול {plan} והכרטיס מחויב. מאותו יום עומדות לרשותכם היכולות של אותו מסלול. כדי לבטל לפני כן ולא לשלם כלום, היכנסו לעמוד החיוב."),
        "ar": ("تم حفظ بطاقتك: {name} مجانًا حتى {date}", "تم تمديد فترتكم التجريبية", "حتى {date} يتمتع {name} بكل ميزات خطة Classic على الأقل، مجانًا.\n\nفي {date} تبدأ خطة {plan} ويتم الخصم من بطاقتك، ومن حينها تحصل على ما تتضمنه تلك الخطة. للإلغاء قبل ذلك دون دفع أي شيء، افتح صفحة الفوترة."),
        "ru": ("Карта сохранена: {name} бесплатно до {date}", "Ваш пробный период продлён", "До {date} у {name} есть как минимум все возможности тарифа Classic, бесплатно.\n\n{date} начнётся тариф {plan} и с карты спишется оплата. После этого доступно то, что входит в этот тариф. Чтобы отменить заранее и ничего не платить, откройте страницу оплаты."),
        "es": ("Tarjeta guardada: {name} es gratis hasta el {date}", "Tu prueba gratuita se ha ampliado", "Hasta el {date}, {name} tiene como mínimo todas las funciones de Classic, sin coste.\n\nEl {date} empieza tu plan {plan} y se cobra en tu tarjeta. A partir de entonces tendrás lo que incluya ese plan. Para cancelar antes y no pagar nada, abre la página de facturación."),
        "fr": ("Carte enregistrée : {name} est gratuit jusqu'au {date}", "Votre essai gratuit est prolongé", "Jusqu'au {date}, {name} dispose au moins de toutes les fonctions Classic, gratuitement.\n\nLe {date}, votre offre {plan} démarre et votre carte est débitée. Vous aurez alors ce que comprend cette offre. Pour annuler avant et ne rien payer, ouvrez la page de facturation."),
        "de": ("Karte gespeichert: {name} ist bis {date} kostenlos", "Ihre Testphase wurde verlängert", "Bis {date} hat {name} mindestens alle Classic-Funktionen, kostenlos.\n\nAm {date} beginnt der Tarif {plan} und Ihre Karte wird belastet. Ab dann gilt der Umfang dieses Tarifs. Um vorher zu kündigen und nichts zu zahlen, öffnen Sie die Abrechnungsseite."),
        "it": ("Carta salvata: {name} è gratis fino al {date}", "La tua prova gratuita è stata prolungata", "Fino al {date}, {name} ha almeno tutte le funzioni Classic, gratis.\n\nIl {date} parte il piano {plan} e la carta viene addebitata. Da quel giorno avrai ciò che il piano include. Per annullare prima e non pagare nulla, apri la pagina di fatturazione."),
        "pt": ("Cartão salvo: {name} é grátis até {date}", "Seu teste grátis foi estendido", "Até {date}, {name} tem pelo menos todos os recursos do Classic, sem custo.\n\nEm {date} começa o plano {plan} e o cartão é cobrado. A partir daí você terá o que esse plano inclui. Para cancelar antes e não pagar nada, abra a página de cobrança."),
        "tr": ("Kartınız kaydedildi: {name} {date} tarihine kadar ücretsiz", "Ücretsiz deneme süreniz uzatıldı", "{date} tarihine kadar {name} en azından tüm Classic özelliklerini ücretsiz kullanır.\n\n{date} tarihinde {plan} planı başlar ve kartınızdan ödeme alınır. Sonrasında o planın içerdikleri geçerlidir. Önceden iptal edip hiç ödememek için faturalandırma sayfasını açın."),
        "zh": ("银行卡已保存：{name} 在 {date} 之前免费", "您的免费试用期已延长", "在 {date} 之前，{name} 可免费使用至少全部 Classic 功能。\n\n{date} 起 {plan} 套餐开始并从您的卡中扣款，之后可使用该套餐包含的功能。如需在此之前取消且不付任何费用，请打开账单页面。"),
        "ja": ("カードを登録しました：{name} は {date} まで無料です", "無料トライアルが延長されました", "{date} まで、{name} では少なくとも Classic の全機能を無料でご利用いただけます。\n\n{date} に {plan} プランが始まり、カードに請求されます。以降はそのプランに含まれる機能となります。それより前に解約して支払いをなくすには、請求ページを開いてください。"),
        "ko": ("카드가 등록되었습니다: {name}은(는) {date}까지 무료입니다", "무료 체험이 연장되었습니다", "{date}까지 {name}은(는) 최소한 Classic의 모든 기능을 무료로 사용합니다.\n\n{date}에 {plan} 요금제가 시작되고 카드에서 결제됩니다. 이후에는 해당 요금제에 포함된 기능을 사용합니다. 그 전에 취소하고 비용을 내지 않으려면 결제 페이지를 열어 주세요."),
        "hi": ("आपका कार्ड सेव हो गया: {name} {date} तक मुफ़्त है", "आपका मुफ़्त ट्रायल बढ़ा दिया गया है", "{date} तक {name} को कम से कम Classic की सभी सुविधाएँ मुफ़्त मिलती हैं।\n\n{date} को {plan} प्लान शुरू होगा और आपके कार्ड से भुगतान लिया जाएगा। उसके बाद उस प्लान की सुविधाएँ मिलेंगी। उससे पहले रद्द करके कुछ भी न चुकाने के लिए बिलिंग पेज खोलें।"),
        "uk": ("Картку збережено: {name} безкоштовно до {date}", "Ваш пробний період подовжено", "До {date} {name} має щонайменше всі можливості тарифу Classic, безкоштовно.\n\n{date} почнеться тариф {plan} і з картки буде списано оплату. Далі доступне те, що входить до цього тарифу. Щоб скасувати раніше й нічого не платити, відкрийте сторінку оплати."),
    },
    "card_reminder": {
        "en": ("Reminder: {name} will be charged {amount} on {date}", "Your trial ends soon", "On {date} your card is charged {amount} (plus tax where it applies) for the {plan} plan of {name}.\n\nThe extra Classic features of the trial end then, and you keep what {plan} includes. For example, Starter has no ordering from the menu. To change plan or cancel before the charge, open the billing page."),
        "he": ("תזכורת: {name} יחויב ב-{amount} בתאריך {date}", "תקופת הניסיון מסתיימת בקרוב", "ב-{date} הכרטיס יחויב ב-{amount} (בתוספת מס אם חל) על מסלול {plan} של {name}.\n\nיכולות הקלאסי של תקופת הניסיון מסתיימות אז, ונשארות היכולות של מסלול {plan}. למשל, במסלול בסיסי אין הזמנות מהתפריט. כדי להחליף מסלול או לבטל לפני החיוב, היכנסו לעמוד החיוב."),
        "ar": ("تذكير: سيتم خصم {amount} من {name} في {date}", "فترتك التجريبية تنتهي قريبًا", "في {date} سيتم خصم {amount} (مع الضريبة إن وجدت) من بطاقتك مقابل خطة {plan} لـ {name}.\n\nعندها تنتهي ميزات Classic الإضافية للفترة التجريبية وتحتفظ بما تتضمنه خطة {plan}. مثلًا، خطة Starter لا تتضمن الطلب من القائمة. لتغيير الخطة أو الإلغاء قبل الخصم، افتح صفحة الفوترة."),
        "ru": ("Напоминание: {date} с {name} спишется {amount}", "Пробный период скоро закончится", "{date} с вашей карты спишется {amount} (плюс налог, если применимо) за тариф {plan} для {name}.\n\nДополнительные возможности Classic пробного периода закончатся, останется то, что входит в {plan}. Например, в Starter нет заказа из меню. Чтобы сменить тариф или отменить до списания, откройте страницу оплаты."),
        "es": ("Recordatorio: el {date} se cobrarán {amount} por {name}", "Tu prueba termina pronto", "El {date} se cobrarán {amount} (más impuestos si corresponde) en tu tarjeta por el plan {plan} de {name}.\n\nEntonces terminan las funciones Classic extra de la prueba y conservas lo que incluye {plan}. Por ejemplo, Starter no tiene pedidos desde el menú. Para cambiar de plan o cancelar antes del cobro, abre la página de facturación."),
        "fr": ("Rappel : {amount} seront débités le {date} pour {name}", "Votre essai se termine bientôt", "Le {date}, votre carte sera débitée de {amount} (plus taxes le cas échéant) pour l'offre {plan} de {name}.\n\nLes fonctions Classic de l'essai s'arrêtent alors et vous gardez ce que comprend {plan}. Par exemple, Starter n'inclut pas la commande depuis le menu. Pour changer d'offre ou annuler avant le débit, ouvrez la page de facturation."),
        "de": ("Erinnerung: Am {date} werden {amount} für {name} abgebucht", "Ihre Testphase endet bald", "Am {date} wird Ihre Karte mit {amount} (ggf. zzgl. Steuer) für den Tarif {plan} von {name} belastet.\n\nDann enden die zusätzlichen Classic-Funktionen der Testphase und es gilt der Umfang von {plan}. Starter hat zum Beispiel keine Bestellung über die Speisekarte. Um vor der Abbuchung den Tarif zu wechseln oder zu kündigen, öffnen Sie die Abrechnungsseite."),
        "it": ("Promemoria: il {date} verranno addebitati {amount} per {name}", "La prova sta per finire", "Il {date} la carta verrà addebitata di {amount} (più imposte se previste) per il piano {plan} di {name}.\n\nLe funzioni Classic extra della prova terminano e resta ciò che {plan} include. Per esempio, Starter non ha gli ordini dal menu. Per cambiare piano o annullare prima dell'addebito, apri la pagina di fatturazione."),
        "pt": ("Lembrete: {amount} serão cobrados em {date} por {name}", "Seu teste termina em breve", "Em {date} o cartão será cobrado em {amount} (mais impostos, se houver) pelo plano {plan} de {name}.\n\nOs recursos extras do Classic no teste terminam e ficam os do plano {plan}. Por exemplo, o Starter não tem pedidos pelo cardápio. Para mudar de plano ou cancelar antes da cobrança, abra a página de cobrança."),
        "tr": ("Hatırlatma: {date} tarihinde {name} için {amount} tahsil edilecek", "Deneme süreniz yakında bitiyor", "{date} tarihinde {name} {plan} planı için kartınızdan {amount} (varsa vergi eklenir) tahsil edilecek.\n\nDenemedeki ek Classic özellikleri o gün sona erer ve {plan} planının içerdikleri kalır. Örneğin Starter planında menüden sipariş yoktur. Ödemeden önce plan değiştirmek veya iptal etmek için faturalandırma sayfasını açın."),
        "zh": ("提醒：{date} 将为 {name} 扣款 {amount}", "试用期即将结束", "{date} 将从您的卡中扣除 {amount}（如适用另加税），用于 {name} 的 {plan} 套餐。\n\n届时试用期额外的 Classic 功能结束，保留 {plan} 包含的功能。例如 Starter 不含菜单点单。如需在扣款前更换套餐或取消，请打开账单页面。"),
        "ja": ("お知らせ：{date} に {name} へ {amount} を請求します", "トライアルがまもなく終了します", "{date} に、{name} の {plan} プラン料金 {amount}（該当する場合は税別）をカードに請求します。\n\nその時点でトライアル中の追加の Classic 機能は終了し、{plan} に含まれる機能になります。たとえば Starter ではメニューからの注文はできません。請求前にプラン変更や解約をするには、請求ページを開いてください。"),
        "ko": ("알림: {date}에 {name}의 요금 {amount}이(가) 결제됩니다", "체험 기간이 곧 끝납니다", "{date}에 {name}의 {plan} 요금제로 {amount}(해당 시 세금 별도)이 카드에서 결제됩니다.\n\n그때 체험 중의 추가 Classic 기능은 종료되고 {plan}에 포함된 기능이 유지됩니다. 예를 들어 Starter에는 메뉴 주문 기능이 없습니다. 결제 전에 요금제를 바꾸거나 취소하려면 결제 페이지를 열어 주세요."),
        "hi": ("याद दिलाना: {date} को {name} के लिए {amount} लिए जाएँगे", "आपका ट्रायल जल्द खत्म हो रहा है", "{date} को {name} के {plan} प्लान के लिए आपके कार्ड से {amount} (लागू होने पर कर अलग) लिए जाएँगे।\n\nतब ट्रायल की अतिरिक्त Classic सुविधाएँ खत्म होंगी और {plan} की सुविधाएँ रहेंगी। जैसे Starter में मेन्यू से ऑर्डर नहीं होता। भुगतान से पहले प्लान बदलने या रद्द करने के लिए बिलिंग पेज खोलें।"),
        "uk": ("Нагадування: {date} за {name} буде списано {amount}", "Пробний період скоро закінчиться", "{date} з картки буде списано {amount} (плюс податок, якщо застосовний) за тариф {plan} для {name}.\n\nДодаткові можливості Classic пробного періоду завершаться, залишиться те, що входить до {plan}. Наприклад, у Starter немає замовлення з меню. Щоб змінити тариф або скасувати до списання, відкрийте сторінку оплати."),
    },
}

# Added to the free-trial reminders: the longer trial is only open while the free one runs.
CARD_OFFER_LINE: dict[str, str] = {
    "en": "Add a card now and you pay nothing until 60 days after you opened your menu.",
    "he": "מי שמוסיף כרטיס עכשיו לא משלם כלום עד 60 יום מיום פתיחת התפריט.",
    "ar": "أضف بطاقة الآن ولن تدفع شيئًا حتى 60 يومًا من فتح قائمتك.",
    "ru": "Добавьте карту сейчас и не платите ничего до 60-го дня после создания меню.",
    "es": "Añade una tarjeta ahora y no pagarás nada hasta 60 días después de abrir tu menú.",
    "fr": "Ajoutez une carte maintenant et vous ne payez rien avant 60 jours après la création de votre menu.",
    "de": "Hinterlegen Sie jetzt eine Karte, und Sie zahlen bis 60 Tage nach Anlegen der Speisekarte nichts.",
    "it": "Aggiungi ora una carta e non paghi nulla fino a 60 giorni dall'apertura del menu.",
    "pt": "Adicione um cartão agora e não pague nada até 60 dias após criar o cardápio.",
    "tr": "Şimdi kart ekleyin, menünüzü açtıktan 60 gün sonrasına kadar ödeme yapmayın.",
    "zh": "现在添加银行卡，从创建菜单起 60 天内无需付费。",
    "ja": "今カードを登録すると、メニュー作成から60日後までお支払いはありません。",
    "ko": "지금 카드를 등록하면 메뉴를 만든 날부터 60일까지 결제되지 않습니다.",
    "hi": "अभी कार्ड जोड़ें और मेन्यू बनाने के 60 दिन बाद तक कुछ न चुकाएँ।",
    "uk": "Додайте картку зараз і не платіть нічого до 60-го дня після створення меню.",
}
