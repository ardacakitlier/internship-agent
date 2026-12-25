"""Everything the student reads, in Turkish and English."""

from datetime import date
from typing import Literal

Language = Literal["tr", "en"]

_TEXTS: dict[str, tuple[str, str]] = {
    # key: (Turkish, English)
    "score": ("Teknik eşleşme", "Technical match"),
    "may_apply_eligible": ("✅ Başvurabilirsin", "✅ You can apply"),
    "may_apply_conditional": (
        "❔ Koşullu uygun: önce netleşmesi gereken var",
        "❔ Depends on something that is still open",
    ),
    "may_apply_not_eligible": ("⛔ Uygun değil", "⛔ You do not meet the requirements"),
    "may_apply_unknown": (
        "❔ Bilgi yetersiz: çalışma süresi yazmıyor",
        "❔ Not enough information: the hours are not stated",
    ),
    "remote": ("Uzaktan", "Remote"),
    "commute": ("Yol: {minutes} dk", "Commute: {minutes} min"),
    "commute_centre": (
        "Yol: ofis adresi yazmıyor (merkeze {minutes} dk)",
        "Commute: office address not given ({minutes} min to the centre)",
    ),
    "commute_unknown": ("Yol: hesaplanamadı", "Commute: unknown"),
    "leave_home": (
        "🚇 Evden yaklaşık {minutes} dk. 10 dakika erken varmak için {time}'de çık",
        "🚇 About {minutes} min from home. Leave at {time} to be 10 minutes early",
    ),
    "commute_campus": ("üniversiteden {minutes} dk", "{minutes} min from university"),
    "hybrid": ("hibrit", "hybrid"),
    "hybrid_days": (
        "hibrit: haftada {count} gün ofis",
        "hybrid: {count} days a week in the office",
    ),
    "by_rules": (
        "🔎 Anahtar kelimelerle değerlendirildi, yapay zekâ okumadı",
        "🔎 Judged by keywords, not read by the AI",
    ),
    "open": ("İlanı aç", "Open listing"),
    "apply": ("📝 Başvuruyu hazırla", "📝 Prepare application"),
    "skip": ("⏭ Geç", "⏭ Skip"),
    "send": ("📤 Gönder", "📤 Send"),
    "cancel": ("Vazgeç", "Cancel"),
    "applied_myself": ("✅ Başvurdum", "✅ I applied"),
    "skipped": ("Geçildi.", "Skipped."),
    "cancelled": ("Vazgeçildi, mail gönderilmedi.", "Cancelled, nothing was sent."),
    "writing": ("Mektubu yazıyorum…", "Writing the letter…"),
    "preview_real": (
        "📨 Gerçek mail: Gönder'e basınca bu adrese gider",
        "📨 Real email: Send delivers it to this address",
    ),
    "preview_test": (
        "🧪 Deneme modu: Gönder'e basınca mail gitmez, dosyaya kaydedilir",
        "🧪 Test mode: Send only saves this email to a file",
    ),
    "to": ("Kime", "To"),
    "subject": ("Konu", "Subject"),
    "attachment": ("Ek", "Attached"),
    "show_cv": ("📄 CV'yi göster", "📄 Show the CV"),
    "cv_shown": (
        "📄 Bu maile eklenecek dosya. Hiçbir yere gönderilmedi.",
        "📄 The file that goes with this email. It was not sent to anybody.",
    ),
    "cv_version": ("CV sürümü {number}", "CV version {number}"),
    "cv_for_listing": (
        "CV sürümü {number}, bu ilan için hazırlandı",
        "CV version {number}, made for this listing",
    ),
    "letter_claims": (
        "⚠️ Mektupta geçiyor, profilinde yok: {names}. Doğru değilse gönderme.",
        "⚠️ The letter names this, and your profile does not: {names}. Do not send it unless it "
        "is true.",
    ),
    "revise_hint": (
        "Değiştirmek için bu mesajı yanıtla ve ne istediğini yaz.",
        "To change it, reply to this message and say what you want.",
    ),
    "template_hint": (
        "Bu hazır bir şablon. İsteğine göre değiştirmek için yapay zekâ gerekiyor (AI_MODE).",
        "This is a fixed template. Changing it on request needs the AI (AI_MODE).",
    ),
    "template_used": (
        "⚠️ Yapay zekâ bu mektubu yazamadı: {error}\nAşağıdaki hazır şablon, dikkatle oku.",
        "⚠️ The AI could not write this letter: {error}\nBelow is a fixed template, so read it "
        "with care.",
    ),
    "not_revised": (
        "⚠️ Mektup DEĞİŞMEDİ: {error}\nAşağıdaki, önceki hali.",
        "⚠️ The letter was NOT changed: {error}\nBelow is the previous version.",
    ),
    "form_only": (
        "Bu ilanda başvuru maili yok, başvuru sitedeki formdan yapılıyor. "
        "Formda kullanabileceğin mektup:",
        "This listing gives no application address, so it goes through the form on the site. "
        "A letter you can paste there:",
    ),
    "sent": ("📨 Gönderildi: {recipient}", "📨 Sent to {recipient}"),
    "dry_run": (
        "🧪 Deneme modu: mail GÖNDERİLMEDİ, şuraya kaydedildi: {path}",
        "🧪 Test mode: the email was NOT sent, it was saved to {path}",
    ),
    "saved_already": (
        "🧪 Bu maili zaten kaydettim, ikinci kopyayı oluşturmadım. Hiçbir şey gönderilmedi.",
        "🧪 This email is already saved, and I made no second copy. Nothing was sent.",
    ),
    "send_failed": (
        "⚠️ Gönderilemedi: {error}\nTekrar denemek için Gönder'e bas.",
        "⚠️ Could not send: {error}\nPress Send to try again.",
    ),
    "cv_problem": (
        "⚠️ Önizleme hazırlanamadı: {error}\nDüzeltip Başvuruyu hazırla'ya tekrar bas.",
        "⚠️ Could not prepare the preview: {error}\nFix it and press Prepare application again.",
    ),
    "content_changed": (
        "⚠️ Bu önizlemeden sonra alıcı, CV'n, bilgilerin ya da gönderme modu (deneme ya da "
        "gerçek) değişmiş. Hiçbir şey göndermedim. Yenisi aşağıda, uygunsa oradan gönder.",
        "⚠️ The recipient, your CV, your details or the way of sending (test or real) have "
        "changed since this preview. Nothing was sent. Check the new one below and send it from "
        "there.",
    ),
    "already_handled": ("Bu zaten işlendi.", "This was already handled."),
    "send_unclear": (
        "⚠️ <b>{title}</b> başvurusunun {recipient} adresine gidip gitmediğini bilmiyorum, "
        "gönderim yarıda kaldı. Kendiliğimden tekrar göndermem. Gmail'de Gönderilenler'e bak:",
        "⚠️ I cannot tell whether the application for <b>{title}</b> to {recipient} went out, "
        "because sending was interrupted. I will not send it again by myself. "
        "Check Sent in Gmail:",
    ),
    "is_in_sent": ("✅ Gönderilenler'de var", "✅ It is in Sent"),
    "not_in_sent": ("❌ Orada yok", "❌ It is not there"),
    "confirmed_sent": ("Gönderildi olarak kaydettim.", "Recorded as sent."),
    "confirmed_unsent": (
        "Gitmediğini kaydettim. Aşağıdaki önizleme uygunsa yeniden gönderebilirsin.",
        "Recorded as not sent. If the preview below is right, you can send it.",
    ),
    "letter_failed": ("⚠️ Mektup yazılamadı: {error}", "⚠️ Could not write the letter: {error}"),
    "marked_applied": ("Başvuruldu olarak kaydettim.", "Marked as applied."),
    "searching": ("İlanlara bakıyorum…", "Looking for internships…"),
    "search_failed": ("⚠️ Arama yarıda kaldı: {error}", "⚠️ The search stopped: {error}"),
    "daily_head": ("📋 <b>Günlük özet, {date}</b>", "📋 <b>Daily summary, {date}</b>"),
    "daily_found": (
        "Bugünkü aramada {found} yeni staj ilanı vardı.",
        "New internship listings in today's search: {found}.",
    ),
    "daily_fitting": (
        "Sana uygun ve daha önce yazmadığım ilan: {count}",
        "Listings that fit you and that I have not told you about yet: {count}",
    ),
    "daily_none": (
        "Sana uygun yeni ilan yok.",
        "There is no new listing that fits you.",
    ),
    "daily_more": (
        "{count} uygun ilan daha var. Hepsi panelde, sonraki günlerde buraya da yazarım.",
        "{count} more fit you. All of them are in the dashboard, and I will tell you about them "
        "here in the next days.",
    ),
    "daily_offline": (
        "⚠️ Bugün hiçbir ilan kaynağını okuyamadım. Yarın yeniden ararım.",
        "⚠️ I could not read any source of listings today. I will search again tomorrow.",
    ),
    "search_running": (
        "Şu anda başka bir arama sürüyor. Bu aramayı atladım.",
        "Another search is running right now, so I skipped this one.",
    ),
    "summary": (
        "Bugün {found} yeni staj ilanı buldum, {offered} tanesi sana uygun.",
        "Found {found} new internship listings today, {offered} fit you.",
    ),
    "source_failed": ("⚠️ Okunamayan kaynak: {sources}", "⚠️ Could not read: {sources}"),
    "not_assessed": (
        "⚠️ Yedek mod: {count} ilanı yapay zekâ okuyamadı ({error}). Onlara anahtar kelimelerle "
        "baktım. Net olmayanları silmedim, sonraki aramada yapay zekâyı tekrar denerim.",
        "⚠️ Fallback mode: the AI could not read {count} listings ({error}). I judged them by "
        "keywords. The unclear ones are kept, and I will try the AI again in the next search.",
    ),
    "undecided": (
        "🤔 {count} yeni ilanı kurallar önermedi ama kesin de eleyemedi. Silmedim, saklıyorum.",
        "🤔 The rules do not recommend {count} new listings, but cannot rule them out. "
        "They are kept.",
    ),
    "help": (
        "Merhaba! {schedule}\n/ara: şimdi ara, uygun ilanları başvuru düğmesiyle gönder\n"
        "/durum: sayılar\n"
        "/basvurular: başvurularının sonucu\n/takvim: görüşmelerin ve boş saatlerin\n"
        "/kullanim: yapay zekâ kullanımı",
        "Hi! {schedule}\n"
        "/search: search now, and send what fits with a button to apply\n"
        "/status: numbers\n/applications: how your applications went\n"
        "/calendar: your interviews and free hours\n/usage: AI usage",
    ),
    "search_daily": (
        "Her gün {run_at} gibi staj ararım.",
        "I look for internships every day around {run_at}.",
    ),
    "search_on_request": (
        "Günlük arama kapalı, yalnızca sen isteyince ararım.",
        "The daily search is off, so I only search when you ask me to.",
    ),
    "demo_start": (
        "🧪 <b>DENEME</b>\nBundan sonraki ilanlar, kişi ve CV uydurma. Hiçbir mail gönderilmez. "
        "İstediğin düğmeye basabilirsin. /ara bekleyen ilanları tekrar gösterir.",
        "🧪 <b>TRIAL</b>\nThe listings, the person and the CV below are made up. No email is sent. "
        "Press any button you like. /search shows the listings that still wait.",
    ),
    "demo_end": (
        "🧪 Deneme bitti. Hiçbir mail gönderilmedi. Yukarıdaki düğmeler artık bir şey yapmaz.",
        "🧪 The trial is over. No email was sent. The buttons above do nothing any more.",
    ),
    "status": (
        "Bekleyen: {offered}\nBaşvurulan: {applied}\n  Görüşme: {interviews}\n"
        "  İş teklifi: {job_offers}\n  Ret: {rejections}\nGeçilen: {skipped}\n"
        "Elenen: {rejected}\nÖnerilmeyen, saklanan: {undecided}",
        "Waiting: {offered}\nApplied: {applied}\n  Interview: {interviews}\n"
        "  Job offer: {job_offers}\n  Rejection: {rejections}\nSkipped: {skipped}\n"
        "Filtered out: {rejected}\nNot recommended, kept: {undecided}",
    ),
    # What happens after an application
    "reply": (
        "📬 <b>{title}</b>, {company}: cevap geldi.\n{guess}\n"
        "Bu tahmini bilgisayarındaki kurallar yaptı, yanılabilir. Maili Gmail'de oku, sonra "
        "doğru olanı seç:",
        "📬 <b>{title}</b>, {company}: an answer arrived.\n{guess}\n"
        "Rules on your computer guessed this, and they can be wrong. Read the email in Gmail, "
        "then press what is true:",
    ),
    "reply_interview": (
        "Görüşme ya da test daveti gibi görünüyor.",
        "It looks like an invitation to an interview or a test.",
    ),
    "reply_job_offer": ("İş teklifi gibi görünüyor.", "It looks like a job offer."),
    "reply_rejection": ("Ret gibi görünüyor.", "It looks like a rejection."),
    "reply_unclear": ("Ne dediğini anlayamadım.", "I could not tell what it says."),
    "reply_received": (
        "📬 <b>{title}</b>, {company}: başvurunun ulaştığını yazmışlar gibi görünüyor. "
        "Mailde başka bir şey yazıyorsa düğmeye bas:",
        "📬 <b>{title}</b>, {company}: it looks like they confirm that your application arrived. "
        "If the email says something else, press the button:",
    ),
    "reply_more": (
        "📬 <b>{title}</b>, {company}: yeni bir mail var. Gmail'de oku. Durum aynı kaldı: {stage}",
        "📬 <b>{title}</b>, {company}: another email arrived. Read it in Gmail. "
        "The stage stays: {stage}",
    ),
    "reply_undelivered": (
        "⚠️ <b>{title}</b>, {company}: bir posta sunucusu mailinin ulaşmadığını ya da henüz "
        "ulaşmadığını yazdı. Nedenini Gmail'de oku. Adres yanlışsa asıl ilandan kendin başvur.",
        "⚠️ <b>{title}</b>, {company}: a mail server says that your email did not arrive, or not "
        "yet. Read why in Gmail. If the address is wrong, apply on the original listing.",
    ),
    "reply_which": (
        "📬 {company} cevap yazdı, ama hangi başvurun için olduğunu anlayamadım. "
        "Maili Gmail'de oku, sonra başvuruyu seç:",
        "📬 {company} answered, but I could not tell which application it is about. "
        "Read the email in Gmail, then choose the application:",
    ),
    "replies_failed": (
        "⚠️ Başvurularına gelen cevaplara bakamadım: {error}\nDenemeye devam ederim.",
        "⚠️ I could not look for answers to your applications: {error}\nI will keep trying.",
    ),
    "inbox_login": (
        "Gmail girişi reddetti. .env dosyandaki GMAIL_ADDRESS ve GMAIL_APP_PASSWORD "
        "değerlerini kontrol et.",
        "Gmail refused the sign-in. Check GMAIL_ADDRESS and GMAIL_APP_PASSWORD in your .env file.",
    ),
    "inbox_connection": ("Gmail'e ulaşılamadı.", "Gmail could not be reached."),
    "inbox_answer": ("Gmail beklenmeyen bir yanıt verdi.", "Gmail gave an unexpected answer."),
    "track_list": (
        "Hangi başvurunun sonucunu kaydedelim?",
        "Which application do you want to update?",
    ),
    "track_none": ("Henüz yapılmış başvurun yok.", "You have no applications yet."),
    "track_one": (
        "<b>{title}</b>, {company}\nŞu an: {stage}\nNe oldu?",
        "<b>{title}</b>, {company}\nNow: {stage}\nWhat happened?",
    ),
    "stage_waiting": ("⏳ Cevap bekleniyor", "⏳ Waiting for an answer"),
    "stage_interview": ("🗓 Görüşme", "🗓 Interview"),
    "stage_job_offer": ("🎉 İş teklifi", "🎉 Job offer"),
    "stage_rejection": ("✖️ Ret", "✖️ Rejection"),
    "stage_saved": ("Kaydettim. <b>{title}</b>: {stage}", "Saved. <b>{title}</b>: {stage}"),
    "stage_change": ("Değiştir", "Change"),
    "nothing_new": ("Bir şey değişmedi", "Nothing changed"),
    # The calendar
    "ask_time": (
        "🗓 <b>{title}</b>, {company}\nGörüşme ne zaman? Bu mesajı yanıtlayıp yaz, örneğin:\n"
        "<code>14.01 15:30-16:30 Google Meet</code>\n"
        "<code>yarın 10:00 Prosta 20, Varşova</code>",
        "🗓 <b>{title}</b>, {company}\nWhen is the interview? Reply to this message, for example:\n"
        "<code>14.01 15:30-16:30 Google Meet</code>\n"
        "<code>tomorrow 10:00 Prosta 20, Warsaw</code>",
    ),
    "time_unclear": (
        "Bu zamanı tam anlayamadım, hiçbir şey kaydetmedim. Bu mesajı yanıtla: önce gün, sonra "
        "24 saatlik biçimde Varşova saati, en sonda yer. Örneğin:\n"
        "<code>14.01 15:30-16:30 Google Meet</code>",
        "I could not read this time, so nothing was saved. Reply to this message with the day, "
        "the time in Warsaw on the 24-hour clock, then the place. For example:\n"
        "<code>14.01 15:30-16:30 Google Meet</code>",
    ),
    "time_past": (
        "Bu zaman geçmişte kalmış. Doğrusunu bu mesaja yanıt olarak yaz.",
        "This time is in the past. Reply to this message with the right one.",
    ),
    "planned": ("🗓 Takvimde", "🗓 In your calendar"),
    "time_left": ("⏰ Görüşmene {left} kaldı", "⏰ Your interview is in {left}"),
    "place": ("Yer", "Place"),
    "class": ("ders", "class"),
    "clash": ("⚠️ Aynı saatte: {hours} {title}", "⚠️ At the same time: {hours} {title}"),
    "move_hint": (
        "Zaman değişirse bu mesajı yanıtlayıp yenisini yaz.",
        "If the time changes, reply to this message with the new one.",
    ),
    "to_google": ("Google Takvim'e ekle", "Add to Google Calendar"),
    "unplan": ("Görüşme olmayacak", "It does not take place"),
    "unplanned": (
        "Görüşmeyi takvimden çıkardım. Başvurunun durumu değişmedi.",
        "I took the interview out of the calendar. The application keeps its status.",
    ),
    "days_heading": ("<b>Sonraki {count} gün</b>", "<b>The next {count} days</b>"),
    "free_hours": ("Boş: {hours}", "Free: {hours}"),
    "set_time": ("🕒 Zamanını yaz: {title}", "🕒 Set the time: {title}"),
    "hours": ("{count} saat", "{count} h"),
    "minutes": ("{count} dakika", "{count} min"),
    "unexpected": (
        "⚠️ Beklemediğim bir sorun oldu. Çalışmaya devam ediyorum. Ayrıntısı programın çalıştığı "
        "pencerede yazıyor.",
        "⚠️ Something happened that I did not expect. I keep running. The window in which the "
        "program runs shows more.",
    ),
    "calendar_failed": (
        "⚠️ Takvim bağlantını okuyamadım: {error}\nSon okuduğum hali kullanıyorum.",
        "⚠️ I could not read your calendar link: {error}\nI am using the last copy.",
    ),
    "calendar_address": ("adres geçersiz", "the address is not valid"),
    "calendar_connection": ("bağlantı kurulamadı", "no connection"),
    "calendar_file": ("bu bir takvim dosyası değil", "this is not a calendar file"),
    "calendar_size": ("takvim çok büyük", "the calendar is too large"),
    "weekdays": (
        "Pazartesi Salı Çarşamba Perşembe Cuma Cumartesi Pazar",
        "Monday Tuesday Wednesday Thursday Friday Saturday Sunday",
    ),
    "months": (
        "Ocak Şubat Mart Nisan Mayıs Haziran Temmuz Ağustos Eylül Ekim Kasım Aralık",
        "January February March April May June July August September October November December",
    ),
    "noted": ("Tamam, durum aynı kaldı.", "All right, nothing was changed."),
    # AI usage
    "budget_day": (
        "günlük yapay zekâ sınırı doldu, gece yarısı sıfırlanır",
        "the daily AI limit is reached, it starts again at midnight",
    ),
    "budget_month": (
        "aylık yapay zekâ sınırı doldu, ayın birinde sıfırlanır",
        "the monthly AI limit is reached, it starts again on the 1st",
    ),
    "usage_mode": ("Yapay zekâ modu: {mode}", "AI mode: {mode}"),
    "usage_free": (
        "Ücretli istek yapılmaz. İlanları kurallar okur, mektuplar şablondan gelir.",
        "No paid requests are made. Rules read the listings, and letters use a template.",
    ),
    "usage_assessments": (
        "İlan okuma: bugün {day}/{day_limit} (kalan {day_left}), "
        "bu ay {month}/{month_limit} (kalan {month_left})",
        "Listings read: today {day}/{day_limit} ({day_left} left), "
        "this month {month}/{month_limit} ({month_left} left)",
    ),
    "usage_letters": (
        "Mektup: bugün {day}/{day_limit} (kalan {day_left}), "
        "bu ay {month}/{month_limit} (kalan {month_left})",
        "Letters: today {day}/{day_limit} ({day_left} left), "
        "this month {month}/{month_limit} ({month_left} left)",
    ),
    "today": ("Bugün", "Today"),
    "this_month": ("Bu ay", "This month"),
    "usage_period": (
        "\n{period}\n  İstek: {requests} (başarısız çağrı: {failed})\n"
        "  Önbellekten, isteksiz: {cache_hits}\n"
        "  Token: {input} giriş, {output} çıkış\n  Tahmini maliyet: {cost}",
        "\n{period}\n  Requests: {requests} (failed calls: {failed})\n"
        "  From the cache, no request: {cache_hits}\n"
        "  Tokens: {input} in, {output} out\n  Estimated cost: {cost}",
    ),
    "cost_no_prices": (
        "fiyat girilmemiş (.env: AI_PRICES)",
        "no prices set (.env: AI_PRICES)",
    ),
    "cost_partial": (
        "(+ maliyeti bilinmeyen {count} çağrı)",
        "(+ {count} calls of unknown cost)",
    ),
    "usage_estimate": (
        "\nMaliyet bir tahmindir, fatura değildir. Gerçek tutar Claude Console'da yazar.",
        "\nThe cost is an estimate, not a bill. The real amount is in the Claude Console.",
    ),
    "for_assessments": ("ilan okuma", "reading listings"),
    "for_letters": ("mektup", "letters"),
    "last_request_failed": (
        "son istek başarısız oldu ({error})",
        "the last request failed ({error})",
    ),
    "fallback_on": (
        "Yedek mod: AÇIK, bu işleri kurallar yapıyor. {reasons}",
        "Fallback mode: ON, the rules do this work. {reasons}",
    ),
    "fallback_off": ("Yedek mod: kapalı", "Fallback mode: off"),
    # Reasons that Python adds to a card
    "summer_only": (
        "Yaz döneminde, derslerinle çakışmıyor",
        "In the summer, no clash with classes",
    ),
    "fits_week": (
        "Haftada {needed} saat istiyor, sende {free} saat boş",
        "Needs {needed} h a week, you have {free} h free",
    ),
    "fits_week_with_trip": (
        "Haftada {needed} saat istiyor. {total} boş saatinden yol düşünce {free} saat kalıyor",
        "Needs {needed} h a week. The commute leaves {free} of your {total} free hours",
    ),
    "too_many_hours_with_trip": (
        "Haftada {needed} saat istiyor. {total} boş saatinden yol düşünce yalnızca {free} saat "
        "kalıyor",
        "Needs {needed} h a week. The commute leaves only {free} of your {total} free hours",
    ),
    "too_many_hours": (
        "Haftada {needed} saat istiyor, derslerden {free} saat kalıyor",
        "Needs {needed} h a week, your classes leave {free} h",
    ),
    "hours_depend_on_office": (
        "Haftada {needed} saat istiyor. Ofis adresi belli değil: yakınsa {most} saatin var, "
        "merkez kadar uzaksa {free}",
        "Needs {needed} h a week. The office address is unknown: you have {most} h if it is "
        "close, {free} h if it is as far as the centre",
    ),
    "hours_only_in_summer": (
        "Haftada {needed} saat istiyor. Ders döneminde {free} saatin var, yani ancak yaz "
        "tatilinde olur. Tarihleri sor",
        "Needs {needed} h a week. You have {free} h during the term, so it only works in the "
        "summer break. Ask about the dates",
    ),
    "part_time": (
        "Yarı zamanlı, saati yazmıyor. Sende haftada {free} saat boş",
        "Part-time, without a number of hours. You have {free} h free a week",
    ),
    "hours_unknown": (
        "Haftalık saat yazmıyor. Sende {free} saat boş",
        "Weekly hours not stated. You have {free} h free",
    ),
    "flexible_hours": (
        "Saatler esnek, ama toplam saat değişmez",
        "Flexible hours, but not fewer of them",
    ),
    "period_summer": ("Yaz stajı", "A summer internship"),
    "period_summer_months": (
        "Yaz stajı, en az {months} ay",
        "A summer internship of at least {months} months",
    ),
    "period_term": ("Ders döneminde de sürüyor", "Runs during the term too"),
    "period_term_months": (
        "En az {months} ay, yani ders döneminde de sürüyor",
        "At least {months} months, so it runs during the term too",
    ),
    "period_open": (
        "En az {months} ay, hangi dönemde olduğu yazmıyor",
        "At least {months} months, the season is not stated",
    ),
    "period_longer_than_break": (
        "En az {months} ay, yaz tatilinden biraz uzun",
        "At least {months} months, a little longer than the summer break",
    ),
    "status_student": ("Öğrenci olmanı istiyor", "For students"),
    "status_either": ("Öğrencilere ve yeni mezunlara açık", "For students and recent graduates"),
    "status_graduate": (
        "Mezun olmanı istiyor, sen hâlâ öğrencisin",
        "Wants a completed degree, and you are still a student",
    ),
    "status_degree": (
        "Diploma istiyor, öğrencileri kabul edip etmediği yazmıyor",
        "Names a degree, but not whether students may apply",
    ),
    "year_exact": (
        "{first}. sınıf istiyor, sen {yours}. sınıftasın",
        "Wants year {first} of studies, you are in year {yours}",
    ),
    "year_from": (
        "En az {first}. sınıf istiyor, sen {yours}. sınıftasın",
        "Wants year {first} of studies or later, you are in year {yours}",
    ),
    "year_range": (
        "{first}. ile {last}. sınıf arasını istiyor, sen {yours}. sınıftasın",
        "Wants years {first} to {last} of studies, you are in year {yours}",
    ),
    "year_completed": (
        "{count}. sınıfın bitmiş olmasını istiyor, sen {yours}. sınıftasın",
        "Wants {count} completed years of studies, you are in year {yours}",
    ),
    "year_final": (
        "Son sınıf istiyor, sen {yours}. sınıftasın",
        "Wants the final year of studies, you are in year {yours}",
    ),
    "year_penultimate": (
        "Sondan bir önceki sınıfı istiyor, sen {yours}. sınıftasın",
        "Wants the year before the final one, you are in year {yours}",
    ),
    "graduation_in": (
        "Mezuniyet: {first} istiyor, seninki {yours}",
        "Wants graduation in {first}, yours is {yours}",
    ),
    "graduation_between": (
        "Mezuniyet: {first} ile {last} arası istiyor, seninki {yours}",
        "Wants graduation between {first} and {last}, yours is {yours}",
    ),
    "graduation_from": (
        "Mezuniyet: en erken {first} istiyor, seninki {yours}",
        "Wants graduation in {first} or later, yours is {yours}",
    ),
    "graduation_until": (
        "Mezuniyet: en geç {last} istiyor, seninki {yours}",
        "Wants graduation by {last}, yours is {yours}",
    ),
    "graduation_in_unknown": (
        "Mezuniyet: {first} istiyor, profilinde tarih yok",
        "Wants graduation in {first}, your profile has no date",
    ),
    "graduation_between_unknown": (
        "Mezuniyet: {first} ile {last} arası istiyor, profilinde tarih yok",
        "Wants graduation between {first} and {last}, your profile has no date",
    ),
    "graduation_from_unknown": (
        "Mezuniyet: en erken {first} istiyor, profilinde tarih yok",
        "Wants graduation in {first} or later, your profile has no date",
    ),
    "graduation_until_unknown": (
        "Mezuniyet: en geç {last} istiyor, profilinde tarih yok",
        "Wants graduation by {last}, your profile has no date",
    ),
    "language_any_level": ("{language} (seviye yazmıyor)", "{language} (level not stated)"),
    "language_need": ("{language} istiyor, sende {have}", "Needs {language}, you have {have}"),
    "language_need_missing": (
        "{language} istiyor, profilinde yok",
        "Needs {language}, which is not in your profile",
    ),
    "language_wish": (
        "{language} artı sayılır, sende {have}",
        "{language} would be a plus, you have {have}",
    ),
    "language_wish_missing": (
        "{language} artı sayılır, profilinde yok",
        "{language} would be a plus, but is not in your profile",
    ),
    "language_names": (
        "en:İngilizce pl:Lehçe de:Almanca fr:Fransızca es:İspanyolca it:İtalyanca uk:Ukraynaca "
        "ru:Rusça cs:Çekçe nl:Felemenkçe tr:Türkçe",
        "en:English pl:Polish de:German fr:French es:Spanish it:Italian uk:Ukrainian ru:Russian "
        "cs:Czech nl:Dutch tr:Turkish",
    ),
    "not_internship": ("Staj ilanı değil", "Not an internship"),
    "commute_limit": (
        "Yol {minutes} dk, sınırın {limit} dk",
        "Commute is {minutes} min, limit {limit}",
    ),
    "skills_missing": ("Profilinde yok: {names}", "Not in your profile: {names}"),
    "low_score": ("Teknik eşleşme düşük: {score}", "Low technical match: {score}"),
    # What a program finds in the CV: cv_<name of the check>_<whether it is good>
    "cv_opens_good": ("Dosya açılıyor", "The file opens"),
    "cv_opens_bad": (
        "PDF olarak açılmıyor: bozuk, şifreli ya da başka tür bir dosya",
        "It does not open as a PDF: damaged, locked with a password, or another kind of file",
    ),
    "cv_text_good": ("Metni okunuyor", "Its text can be read"),
    "cv_text_bad": (
        "Neredeyse hiç metin yok. Sayfa bir resimse programlar okuyamaz",
        "It has hardly any text. If the page is a picture, programs cannot read it",
    ),
    "cv_letters_good": ("Harfler doğru okunuyor", "The letters are read correctly"),
    "cv_letters_bad": (
        "Bazı harfler okunamıyor, bu yüzden aranan kelimeler bulunmayabilir",
        "Some letters cannot be read, so a search may not find your words",
    ),
    "cv_contact_good": ("İletişim bilgilerin bulundu", "Your contact details were found"),
    "cv_contact_bad": ("Bulunamadı: {found}", "Not found: {found}"),
    "cv_headings_good": ("Bilinen başlıklar var", "It has the usual headings"),
    "cv_headings_bad": (
        "Tek başına bir satırda duran bilinen başlık yok: {found}",
        "No usual heading on a line of its own for: {found}",
    ),
    "cv_length_good": ("Tek sayfa", "One page"),
    "cv_length_bad": (
        "{found} sayfa. Staj için bir sayfa yeter",
        "{found} pages. One is enough for an internship",
    ),
    "cv_skills_good": ("Profilindeki becerilerin hepsi var", "It names every skill you have"),
    "cv_skills_bad": (
        "Profilinde var, CV'de yok: {found}",
        "In your profile, but not in the CV: {found}",
    ),
    "cv_extra_skills_good": (
        "Profilinde olmayan bir teknoloji geçmiyor",
        "It names no technology that your profile lacks",
    ),
    "cv_extra_skills_bad": (
        "CV'de var, profilinde yok: {found}. Doğruysa profile.yaml'a ekle, ilanlar onunla da "
        "eşleşsin",
        "In the CV, but not in your profile: {found}. If it is true, add it to profile.yaml, so "
        "that listings match it too",
    ),
    "cv_part_name": ("ad", "name"),
    "cv_part_email": ("e-posta", "email"),
    "cv_part_phone": ("telefon", "phone"),
    "cv_part_education": ("eğitim", "education"),
    "cv_part_experience": ("deneyim ya da projeler", "experience or projects"),
    "cv_part_skills": ("beceriler", "skills"),
    # What the CV says about one thing that a listing asks for
    "cv_asked": ("İlanın istedikleri:", "What the listing asks for:"),
    "cv_asked_nothing": (
        "İlanda tanınan bir teknoloji yok, bu yüzden öneri de yok.",
        "The listing names no technology that is known here, so there is no advice.",
    ),
    "cv_or": (" ya da ", " or "),
    "cv_optional": (" (artı)", " (a plus)"),
    "cv_advice_shown": ("CV'n gösteriyor: {where}", "your CV shows it: {where}"),
    "cv_advice_listed": (
        "yalnızca beceri listende. Bir projede kullandıysan orada da yaz",
        "only in your list of skills. If you used it in a project, say so there",
    ),
    "cv_advice_other_word": (
        "CV'nde {yours}, ilanda {listing_word} diye geçiyor. İlandaki yazımı da kullan",
        "your CV writes {yours}, the listing {listing_word}. Use the listing's word too",
    ),
    "cv_advice_implied": (
        "{yours} bunu kapsıyor ama CV'nde adı geçmiyor. Adını da yaz",
        "{yours} covers it, but your CV does not name it. Name it too",
    ),
    "cv_advice_not_listed": (
        "{where} bunu gösteriyor ama profilinde yok. profile.yaml'a ekle",
        "{where} shows it, but your profile does not list it. Add it to profile.yaml",
    ),
    "cv_advice_only_named": (
        "CV'nde adı geçiyor ama profilinde yok. profile.yaml'a ekle",
        "your CV names it, but your profile does not list it. Add it to profile.yaml",
    ),
    "cv_advice_missing": (
        "ne profilinde ne CV'nde var. Ancak gerçekten biliyorsan ekle",
        "neither in your profile nor in your CV. Add it only if you really know it",
    ),
}


class Texts:
    def __init__(self, language: Language) -> None:
        self._index = 0 if language == "tr" else 1

    def __call__(self, key: str, **values: object) -> str:
        return _TEXTS[key][self._index].format(**values)

    def hours(self, hours: float) -> str:
        """'23.75', and '24' without a fraction. A minute is never rounded away."""
        number = f"{round(hours, 2):g}"
        return number.replace(".", ",") if self._index == 0 else number

    def language(self, code: str) -> str:
        """'Polish' for 'pl'. A language without a name here keeps its code."""
        names = dict(pair.split(":") for pair in self("language_names").split())
        return names.get(code.lower(), code.upper())

    def months(self, year: int, first: int, last: int) -> str:
        """'December 2027', 'June–September 2028', and only '2029' for a whole year."""
        names = self("months").split()
        if (first, last) == (1, 12):
            return str(year)
        return f"{names[first - 1]}{'' if first == last else f'–{names[last - 1]}'} {year}"

    def day(self, day: date, with_year: bool = False) -> str:
        """'Thursday, 14 January', also on a computer that speaks another language."""
        weekday = self("weekdays").split()[day.weekday()]
        month = self("months").split()[day.month - 1]
        number = f"{day.day} {month} {day.year}" if with_year else f"{day.day} {month}"
        return f"{number} {weekday}" if self._index == 0 else f"{weekday}, {number}"
