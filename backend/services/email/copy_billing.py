"""Billing-related email copy: trial emails that link to the billing page, and the failed-payment email.

Merged into `copy.TEMPLATES` / `copy.COMMON` at import time (see the bottom of copy.py). Locale order:
en he ar ru es fr de it pt tr zh ja ko hi uk.
"""

from __future__ import annotations

# Button labels, added to COMMON: "plan" opens the billing page, "pay" opens the payment portal.
LABELS: dict[str, dict[str, str]] = {
    "en": {"plan": "Choose a plan", "pay": "Update payment details"},
    "he": {"plan": "בחירת תוכנית", "pay": "עדכון פרטי תשלום"},
    "ar": {"plan": "اختيار خطة", "pay": "تحديث بيانات الدفع"},
    "ru": {"plan": "Выбрать тариф", "pay": "Обновить способ оплаты"},
    "es": {"plan": "Elegir un plan", "pay": "Actualizar el método de pago"},
    "fr": {"plan": "Choisir une offre", "pay": "Mettre à jour le paiement"},
    "de": {"plan": "Tarif wählen", "pay": "Zahlungsdaten aktualisieren"},
    "it": {"plan": "Scegli un piano", "pay": "Aggiorna il pagamento"},
    "pt": {"plan": "Escolher um plano", "pay": "Atualizar pagamento"},
    "tr": {"plan": "Plan seçin", "pay": "Ödeme bilgilerini güncelle"},
    "zh": {"plan": "选择套餐", "pay": "更新付款信息"},
    "ja": {"plan": "プランを選ぶ", "pay": "お支払い情報を更新"},
    "ko": {"plan": "요금제 선택", "pay": "결제 정보 업데이트"},
    "hi": {"plan": "प्लान चुनें", "pay": "भुगतान जानकारी अपडेट करें"},
    "uk": {"plan": "Обрати тариф", "pay": "Оновити спосіб оплати"},
}

# New body for existing templates (subject and heading are kept): the "reply to this email" is replaced
# by "choose a plan from your dashboard".
BODIES: dict[str, dict[str, str]] = {
    "trial_d23": {
        "en": "The free trial for {name} ends in about a week. Your menu stays live until then.\n\nTo keep it running without interruption, choose a plan from your dashboard. It takes a minute.",
        "he": "תקופת הניסיון החינמית של {name} מסתיימת בעוד כשבוע. עד אז התפריט ממשיך להיות באוויר.\n\nכדי שימשיך לפעול ללא הפרעה, בוחרים תוכנית מלוח הניהול. זה לוקח דקה.",
        "ar": "تنتهي الفترة التجريبية المجانية لـ {name} بعد نحو أسبوع، وتبقى قائمتكم متاحة حتى ذلك الحين.\n\nلكي تستمر دون انقطاع، اختاروا خطة من لوحة التحكم. الأمر لا يستغرق سوى دقيقة.",
        "ru": "Бесплатный пробный период для {name} закончится примерно через неделю. До этого меню остаётся онлайн.\n\nЧтобы оно работало без перерыва, выберите тариф в панели управления. Это займёт минуту.",
        "es": "La prueba gratuita de {name} termina en una semana aproximadamente. Hasta entonces tu menú sigue en línea.\n\nPara que siga funcionando sin interrupciones, elige un plan desde tu panel. Solo lleva un minuto.",
        "fr": "L'essai gratuit de {name} se termine dans environ une semaine. D'ici là, votre menu reste en ligne.\n\nPour qu'il continue sans interruption, choisissez une offre depuis votre tableau de bord. Cela prend une minute.",
        "de": "Die kostenlose Testphase für {name} endet in etwa einer Woche. Bis dahin bleibt Ihre Speisekarte online.\n\nDamit sie ohne Unterbrechung weiterläuft, wählen Sie im Dashboard einen Tarif. Das dauert nur eine Minute.",
        "it": "La prova gratuita di {name} termina tra circa una settimana. Fino ad allora il tuo menu resta online.\n\nPer non interromperlo, scegli un piano dalla tua dashboard. Ci vuole un minuto.",
        "pt": "O teste gratuito de {name} termina em cerca de uma semana. Até lá, seu cardápio continua no ar.\n\nPara que siga funcionando sem interrupções, escolha um plano no painel. Leva um minuto.",
        "tr": "{name} için ücretsiz deneme yaklaşık bir hafta içinde bitiyor. O zamana kadar menünüz yayında kalır.\n\nKesintisiz devam etmesi için panelinizden bir plan seçin. Bir dakikanızı alır.",
        "zh": "{name} 的免费试用大约一周后结束，在此之前菜单会保持在线。\n\n为了不中断使用，请在后台选择一个套餐，只需一分钟。",
        "ja": "{name} の無料トライアルはあと1週間ほどで終了します。それまでメニューは公開されたままです。\n\n中断なくご利用いただくには、ダッシュボードからプランをお選びください。1分で完了します。",
        "ko": "{name}의 무료 체험은 약 일주일 후에 끝납니다. 그때까지 메뉴는 계속 공개됩니다.\n\n중단 없이 이용하시려면 대시보드에서 요금제를 선택해 주세요. 1분이면 됩니다.",
        "hi": "{name} का मुफ़्त ट्रायल लगभग एक हफ़्ते में समाप्त हो जाएगा। तब तक आपका मेन्यू लाइव रहेगा।\n\nबिना रुकावट चलाते रहने के लिए डैशबोर्ड से कोई प्लान चुनें। इसमें बस एक मिनट लगता है।",
        "uk": "Безкоштовний пробний період для {name} закінчиться приблизно через тиждень. До того часу меню лишається онлайн.\n\nЩоб воно працювало без перерви, оберіть тариф у панелі керування. Це займе хвилину.",
    },
    "trial_d28": {
        "en": "The free trial for {name} ends in two days.\n\nChoose a plan from your dashboard to continue without interruption, so your menu never goes dark.",
        "he": "תקופת הניסיון החינמית של {name} מסתיימת בעוד יומיים.\n\nבוחרים תוכנית מלוח הניהול וממשיכים ללא הפרעה, כדי שהתפריט לא ייעלם.",
        "ar": "تنتهي الفترة التجريبية المجانية لـ {name} بعد يومين.\n\nاختاروا خطة من لوحة التحكم لتستمروا دون انقطاع، حتى لا تختفي قائمتكم.",
        "ru": "Бесплатный пробный период для {name} закончится через два дня.\n\nВыберите тариф в панели управления, чтобы продолжить без перерыва и не потерять меню онлайн.",
        "es": "La prueba gratuita de {name} termina en dos días.\n\nElige un plan desde tu panel para continuar sin interrupciones y que tu menú no se apague.",
        "fr": "L'essai gratuit de {name} se termine dans deux jours.\n\nChoisissez une offre depuis votre tableau de bord pour continuer sans interruption, afin que votre menu ne disparaisse pas.",
        "de": "Die kostenlose Testphase für {name} endet in zwei Tagen.\n\nWählen Sie im Dashboard einen Tarif, um ohne Unterbrechung weiterzumachen, damit Ihre Speisekarte nicht offline geht.",
        "it": "La prova gratuita di {name} termina tra due giorni.\n\nScegli un piano dalla tua dashboard per continuare senza interruzioni, così il tuo menu non sparisce.",
        "pt": "O teste gratuito de {name} termina em dois dias.\n\nEscolha um plano no painel para continuar sem interrupções e seu cardápio não sair do ar.",
        "tr": "{name} için ücretsiz deneme iki gün içinde bitiyor.\n\nKesintisiz devam etmek ve menünüzün kapanmaması için panelinizden bir plan seçin.",
        "zh": "{name} 的免费试用将在两天后结束。\n\n请在后台选择一个套餐以继续使用，避免菜单下线。",
        "ja": "{name} の無料トライアルはあと2日で終了します。\n\nダッシュボードからプランを選んで、メニューを止めずにご利用を続けてください。",
        "ko": "{name}의 무료 체험이 이틀 후에 끝납니다.\n\n대시보드에서 요금제를 선택해 중단 없이 이어가세요. 메뉴가 사라지지 않도록요.",
        "hi": "{name} का मुफ़्त ट्रायल दो दिन में समाप्त हो जाएगा।\n\nडैशबोर्ड से कोई प्लान चुनकर बिना रुकावट जारी रखें, ताकि आपका मेन्यू बंद न हो।",
        "uk": "Безкоштовний пробний період для {name} закінчиться через два дні.\n\nОберіть тариф у панелі керування, щоб продовжити без перерви, і меню не зникло.",
    },
    "trial_ended": {
        "en": "Your free trial has ended. The menu for {name} stays live for one more week, but editing is now locked.\n\nTo keep it, choose a plan from your dashboard and editing unlocks right away. If you don't, the menu goes offline in 7 days. Nothing is lost at that point: we keep your data safe.",
        "he": "תקופת הניסיון החינמית הסתיימה. התפריט של {name} נשאר באוויר עוד שבוע, אבל העריכה ננעלה.\n\nכדי לשמור עליו, בוחרים תוכנית מלוח הניהול והעריכה נפתחת מיד. אחרת התפריט יורד מהאוויר בעוד 7 ימים. גם אז שום דבר לא הולך לאיבוד: הנתונים שלכם נשמרים.",
        "ar": "انتهت الفترة التجريبية المجانية. ستبقى قائمة {name} متاحة أسبوعًا آخر، لكن التعديل أصبح مقفلًا.\n\nللاحتفاظ بها، اختاروا خطة من لوحة التحكم وسيُفتح التعديل فورًا. وإلا ستتوقف القائمة عن العمل بعد 7 أيام. حتى حينها لا يضيع شيء: نحتفظ ببياناتكم بأمان.",
        "ru": "Бесплатный пробный период закончился. Меню {name} останется онлайн ещё неделю, но редактирование заблокировано.\n\nЧтобы сохранить его, выберите тариф в панели управления, и редактирование откроется сразу. Иначе через 7 дней меню отключится. Даже тогда ничего не потеряется: мы сохраним ваши данные.",
        "es": "Tu prueba gratuita ha terminado. El menú de {name} sigue en línea una semana más, pero la edición está bloqueada.\n\nPara conservarlo, elige un plan desde tu panel y la edición se desbloquea al instante. Si no, el menú se desconecta en 7 días. Aun entonces no se pierde nada: guardamos tus datos.",
        "fr": "Votre essai gratuit est terminé. Le menu de {name} reste en ligne une semaine de plus, mais la modification est verrouillée.\n\nPour le conserver, choisissez une offre depuis votre tableau de bord et la modification se débloque aussitôt. Sinon, le menu passe hors ligne dans 7 jours. Même alors, rien n'est perdu : nous gardons vos données.",
        "de": "Ihre kostenlose Testphase ist beendet. Die Speisekarte von {name} bleibt noch eine Woche online, das Bearbeiten ist jedoch gesperrt.\n\nUm sie zu behalten, wählen Sie im Dashboard einen Tarif, dann ist das Bearbeiten sofort wieder frei. Sonst geht die Karte in 7 Tagen offline. Auch dann geht nichts verloren: Wir bewahren Ihre Daten sicher auf.",
        "it": "La tua prova gratuita è terminata. Il menu di {name} resta online ancora una settimana, ma la modifica è bloccata.\n\nPer mantenerlo, scegli un piano dalla dashboard e la modifica si sblocca subito. Altrimenti il menu va offline tra 7 giorni. Anche allora non si perde nulla: conserviamo i tuoi dati.",
        "pt": "Seu teste gratuito terminou. O cardápio de {name} fica no ar por mais uma semana, mas a edição está bloqueada.\n\nPara mantê-lo, escolha um plano no painel e a edição é liberada na hora. Caso contrário, o cardápio sai do ar em 7 dias. Mesmo assim, nada se perde: guardamos seus dados.",
        "tr": "Ücretsiz deneme süreniz sona erdi. {name} menüsü bir hafta daha yayında kalır, ancak düzenleme kilitlendi.\n\nMenüyü korumak için panelinizden bir plan seçin, düzenleme hemen açılır. Aksi halde menü 7 gün içinde çevrimdışı olur. O zaman bile hiçbir şey kaybolmaz: verilerinizi saklarız.",
        "zh": "您的免费试用已结束。{name} 的菜单还会在线一周，但目前无法编辑。\n\n请在后台选择一个套餐，即可立即恢复编辑。否则菜单将在 7 天后下线。即便如此也不会丢失任何内容：我们会妥善保存您的数据。",
        "ja": "無料トライアルが終了しました。{name} のメニューはあと1週間公開されますが、編集はロックされています。\n\n続けるには、ダッシュボードからプランを選んでください。すぐに編集できるようになります。選ばない場合、メニューは7日後に非公開になります。その場合もデータは安全に保管します。",
        "ko": "무료 체험이 종료되었습니다. {name}의 메뉴는 일주일 더 공개되지만 편집은 잠겨 있습니다.\n\n유지하시려면 대시보드에서 요금제를 선택하세요. 바로 편집이 가능해집니다. 선택하지 않으면 7일 후 메뉴가 비공개로 전환됩니다. 그때도 아무것도 사라지지 않으며 데이터는 안전하게 보관됩니다.",
        "hi": "आपका मुफ़्त ट्रायल समाप्त हो गया है। {name} का मेन्यू एक हफ़्ता और लाइव रहेगा, लेकिन एडिट करना अभी बंद है।\n\nइसे बनाए रखने के लिए डैशबोर्ड से कोई प्लान चुनें, एडिटिंग तुरंत खुल जाएगी। अन्यथा 7 दिन में मेन्यू ऑफ़लाइन हो जाएगा। तब भी कुछ नहीं खोएगा: हम आपका डेटा सुरक्षित रखते हैं।",
        "uk": "Безкоштовний пробний період закінчився. Меню {name} лишається онлайн ще тиждень, але редагування заблоковано.\n\nЩоб зберегти його, оберіть тариф у панелі керування, і редагування одразу відкриється. Інакше через 7 днів меню вимкнеться. Навіть тоді нічого не втратиться: ми збережемо ваші дані.",
    },
}

# Failed renewal payment: (subject, heading, body). The menu stays live while the provider retries.
PAYMENT_FAILED: dict[str, tuple[str, str, str]] = {
    "en": ("We couldn't charge your card for {name}", "Payment didn't go through", "We tried to renew the subscription for {name}, but the payment failed. Your menu stays live while we retry automatically.\n\nPlease update your payment details so nothing is interrupted."),
    "he": ("לא הצלחנו לחייב את הכרטיס שלכם עבור {name}", "התשלום לא עבר", "ניסינו לחדש את המנוי של {name}, אבל החיוב נכשל. התפריט נשאר באוויר בזמן שאנחנו מנסים שוב אוטומטית.\n\nכדאי לעדכן את פרטי התשלום כדי שלא תהיה הפרעה."),
    "ar": ("تعذّر خصم المبلغ من بطاقتكم لـ {name}", "لم تتم عملية الدفع", "حاولنا تجديد اشتراك {name} لكن عملية الدفع فشلت. تبقى قائمتكم متاحة بينما نعيد المحاولة تلقائيًا.\n\nيُرجى تحديث بيانات الدفع حتى لا يحدث أي انقطاع."),
    "ru": ("Не удалось списать оплату за {name}", "Платёж не прошёл", "Мы попытались продлить подписку для {name}, но платёж не прошёл. Меню остаётся онлайн, пока мы автоматически повторяем попытку.\n\nОбновите платёжные данные, чтобы работа не прервалась."),
    "es": ("No pudimos cobrar tu tarjeta por {name}", "El pago no se completó", "Intentamos renovar la suscripción de {name}, pero el pago falló. Tu menú sigue en línea mientras reintentamos automáticamente.\n\nActualiza tus datos de pago para que nada se interrumpa."),
    "fr": ("Impossible de débiter votre carte pour {name}", "Le paiement a échoué", "Nous avons tenté de renouveler l'abonnement de {name}, mais le paiement a échoué. Votre menu reste en ligne pendant que nous réessayons automatiquement.\n\nMettez à jour vos informations de paiement pour éviter toute interruption."),
    "de": ("Wir konnten Ihre Karte für {name} nicht belasten", "Zahlung fehlgeschlagen", "Wir haben versucht, das Abonnement für {name} zu verlängern, aber die Zahlung ist fehlgeschlagen. Ihre Speisekarte bleibt online, während wir es automatisch erneut versuchen.\n\nBitte aktualisieren Sie Ihre Zahlungsdaten, damit nichts unterbrochen wird."),
    "it": ("Non siamo riusciti ad addebitare la tua carta per {name}", "Pagamento non riuscito", "Abbiamo provato a rinnovare l'abbonamento di {name}, ma il pagamento non è andato a buon fine. Il tuo menu resta online mentre riproviamo automaticamente.\n\nAggiorna i dati di pagamento per evitare interruzioni."),
    "pt": ("Não conseguimos cobrar seu cartão por {name}", "O pagamento não foi concluído", "Tentamos renovar a assinatura de {name}, mas o pagamento falhou. Seu cardápio continua no ar enquanto tentamos de novo automaticamente.\n\nAtualize seus dados de pagamento para que nada seja interrompido."),
    "tr": ("{name} için kartınızdan ödeme alınamadı", "Ödeme gerçekleşmedi", "{name} aboneliğini yenilemeyi denedik ancak ödeme başarısız oldu. Biz otomatik olarak yeniden denerken menünüz yayında kalır.\n\nHerhangi bir kesinti olmaması için ödeme bilgilerinizi güncelleyin."),
    "zh": ("无法为 {name} 扣款", "付款未成功", "我们尝试为 {name} 续订，但付款失败。在系统自动重试期间，菜单会继续在线。\n\n请更新付款信息，以免服务中断。"),
    "ja": ("{name} のお支払いができませんでした", "お支払いが完了しませんでした", "{name} のサブスクリプションの更新を試みましたが、お支払いに失敗しました。自動で再試行する間も、メニューは公開されたままです。\n\n中断を避けるため、お支払い情報を更新してください。"),
    "ko": ("{name} 결제에 실패했습니다", "결제가 완료되지 않았습니다", "{name} 구독을 갱신하려 했지만 결제에 실패했습니다. 자동으로 재시도하는 동안 메뉴는 계속 공개됩니다.\n\n중단되지 않도록 결제 정보를 업데이트해 주세요."),
    "hi": ("{name} के लिए आपके कार्ड से भुगतान नहीं हो सका", "भुगतान पूरा नहीं हुआ", "हमने {name} की सदस्यता रिन्यू करने की कोशिश की, लेकिन भुगतान विफल रहा। हमारे दोबारा कोशिश करने तक आपका मेन्यू लाइव रहेगा।\n\nकोई रुकावट न आए, इसके लिए कृपया भुगतान जानकारी अपडेट करें।"),
    "uk": ("Не вдалося списати оплату за {name}", "Платіж не пройшов", "Ми спробували продовжити підписку для {name}, але платіж не пройшов. Меню лишається онлайн, поки ми автоматично повторюємо спробу.\n\nОновіть платіжні дані, щоб нічого не перервалося."),
}
