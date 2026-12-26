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
    "open_official": ("Resmî ilanı aç", "Open the official listing"),
    "open_copy": (
        "İlanı aç (şirketin kendi sayfası değil)",
        "Open the listing (not the company's own page)",
    ),
    "place_unknown": ("Konum ilanda yazmıyor", "The listing gives no place"),
    "apply": ("📝 Başvuruyu hazırla", "📝 Prepare application"),
    "skip": ("⏭ Geç", "⏭ Skip"),
    "create_draft": ("✉️ Gmail taslağı oluştur", "✉️ Create Gmail draft"),
    "save_trial": ("🧪 Deneme taslağını kaydet", "🧪 Save as a trial file"),
    "open_draft": ("✉️ Taslağı Gmail'de aç", "✉️ Open the draft in Gmail"),
    "cancel": ("Vazgeç", "Cancel"),
    "applied_myself": ("✅ Başvurdum", "✅ I applied"),
    "skipped": ("Geçildi.", "Skipped."),
    "skipped_with_draft": (
        "Geçildi. Gmail'deki taslak hâlâ orada, istemiyorsan Gmail'de sil.",
        "Skipped. The draft is still in Gmail. Delete it there if you do not want it.",
    ),
    "cancelled": ("Vazgeçildi, taslak oluşturulmadı.", "Cancelled, no draft was created."),
    "writing": ("Mektubu yazıyorum…", "Writing the letter…"),
    "preview_gmail": (
        "✉️ Düğmeye basınca Gmail hesabında bu taslak oluşur. Kimseye gönderilmez.",
        "✉️ The button puts this draft into your Gmail. It is not sent to anybody.",
    ),
    "preview_test": (
        "🧪 Deneme modu: Gmail bağlı değil, düğme taslağı yalnızca bir dosyaya kaydeder",
        "🧪 Test mode: Gmail is not connected, and the button only saves a file",
    ),
    "signature_hidden": (
        "(Adın ve iletişim bilgilerin mailin sonunda yer alır, burada göstermiyorum.)",
        "(Your name and contact details stand at the end of the email. They are not shown here.)",
    ),
    "listing_edited": (
        "⚠️ Şirket bu ilanı sana önerdikten sonra değiştirmiş. Puanı ve nedenleri eski metne ait. "
        "İlanı kendi sayfasından yeniden oku.",
        "⚠️ The company has changed this listing since I suggested it. The score and its reasons "
        "are about the old text. Read the listing again on its own page.",
    ),
    # How the company takes applications, see application_method.py
    "method_email": (
        "Başvuru yöntemi: E-posta. İlan, başvuruyu e-postayla istiyor.",
        "How to apply: by email. The listing asks for applications by email.",
    ),
    "method_portal": (
        "Başvuru yöntemi: Yalnızca şirketin kariyer sayfası. E-postayla başvurma.",
        "How to apply: only on the company's page. Do not apply by email.",
    ),
    "method_unknown": (
        "Başvuru yöntemi: İlanda açıkça yazmıyor. Önce resmî ilana bak. Orada bir başvuru formu "
        "varsa oradan başvur. Taslağı yalnızca şirket e-postayla başvuru alıyorsa kullan.",
        "How to apply: the listing does not say it clearly. Look at the official listing first. "
        "If it has a form, apply there. Use the draft only if the company takes applications by "
        "email.",
    ),
    "no_recipient": (
        "Kime: <b>boş</b>. Alıcıyı InternOS yazmaz. Adresi resmî ilandan kontrol edip Gmail'de "
        "kendin yazacaksın.",
        "To: <b>empty</b>. InternOS never fills in a recipient. Look the address up in the "
        "official listing and type it into Gmail yourself.",
    ),
    "subject": ("Konu", "Subject"),
    "chosen_cv": ("Seçilen CV", "Chosen CV"),
    "show_cv": ("📄 CV'yi göster", "📄 Show the CV"),
    "cv_shown": (
        "📄 Taslağa eklenecek dosya. Şirkete gönderilmedi.",
        "📄 The file that goes into the draft. It was not sent to the company.",
    ),
    "cv_version": ("CV sürümü {number}", "CV version {number}"),
    "cv_for_listing": (
        "CV sürümü {number}, bu ilan için hazırlandı",
        "CV version {number}, made for this listing",
    ),
    "cv_own": ("kendi dosyan", "your own file"),
    "letter_claims": (
        "⚠️ Mektupta geçiyor, profilinde yok: {names}. Doğru değilse kullanma.",
        "⚠️ The letter names this, and your profile does not: {names}. Do not use it unless it "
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
    # Why there is no button for a draft, next to the letter that could go into a form
    "no_draft_portal": (
        "ℹ️ <b>Başvuru yöntemi: Yalnızca şirketin kariyer sayfası.</b> İlan, başvuruyu orada "
        "istiyor, bu yüzden Gmail taslağı hazırlamıyorum. Resmî ilanı açıp oradan başvur. Formda "
        "kullanabileceğin mektup:",
        "ℹ️ <b>How to apply: only on the company's page.</b> The listing asks for applications "
        "there, so there will be no Gmail draft. Open the official listing and apply there. A "
        "letter you can paste into the form:",
    ),
    "no_draft_text_gone": (
        "ℹ️ <b>Başvuru yöntemi: Şu an bilinmiyor.</b> Şirketin sayfası bu ilanın metnini artık "
        "göstermiyor, bu yüzden taslak hazırlamıyorum. Önce resmî ilana bak, hâlâ açıksa oradan "
        "başvur. Eski metne göre yazılmış mektup:",
        "ℹ️ <b>How to apply: not known right now.</b> The company's page no longer shows the text "
        "of this listing, so there will be no draft. Look at the official listing first, and "
        "apply there if it is still open. A letter that was written for the old text:",
    ),
    "no_draft_closed": (
        "⛔ Şirket bu ilanı kapatmış. Taslak hazırlamıyorum.",
        "⛔ The company has closed this listing. There will be no draft.",
    ),
    "no_draft_expired": (
        "⛔ Bu ilanın son başvuru günü geçmiş. Taslak hazırlamıyorum.",
        "⛔ The last day to apply has passed. There will be no draft.",
    ),
    "no_draft_unseen": (
        "⛔ Bu ilanı 30 gündür hiçbir kaynakta görmedim, büyük olasılıkla kapandı. Taslak "
        "hazırlamıyorum. İlan hâlâ açıksa kendi sayfasından başvurabilirsin.",
        "⛔ No source has shown this listing for 30 days, so it has probably closed. There will be "
        "no draft. If it is still open, you can apply on its own page.",
    ),
    "no_draft_other_cv": (
        "⛔ Seçili CV başka bir ilan için hazırlanmış. Taslak hazırlamıyorum. Mektup:",
        "⛔ The chosen CV was made for another listing. There will be no draft. The letter:",
    ),
    "no_draft_other_company": (
        "⛔ Mektupta başka bir şirketin adı geçiyor: {name}. Bu haliyle taslak hazırlamıyorum:",
        "⛔ The letter names another company: {name}. There will be no draft of it like this:",
    ),
    "no_draft_other_position": (
        "⛔ Mektup aynı şirketin başka bir ilanını anlatıyor: {name}. Bu haliyle taslak "
        "hazırlamıyorum:",
        "⛔ The letter is about another listing of this company: {name}. There will be no draft "
        "of it like this:",
    ),
    "no_draft_unrelated_letter": (
        "⛔ Mektupta ne bu şirketin ne de bu pozisyonun adı geçiyor. Bu haliyle taslak "
        "hazırlamıyorum:",
        "⛔ The letter names neither this company nor this position. There will be no draft of it "
        "like this:",
    ),
    "draft_created": (
        "✅ <b>Taslak Gmail'inde hazır. Başvuru henüz GÖNDERİLMEDİ.</b>\n"
        "Taslağı aç. Önce sağ üstte başvuru e-posta hesabının açık olduğuna bak, değilse hesabı "
        "değiştir. Alıcı alanı boş: başvuru adresini resmî ilandan kontrol edip kendin yaz. Metni "
        "ve CV'yi de kontrol et, sonra Gmail'den kendin gönder. Gönderdikten sonra buradan "
        "Başvurdum'a bas.",
        "✅ <b>The draft is in your Gmail. The application has NOT been sent.</b>\n"
        "Open it. First look at the top right whether your account for applications is open, and "
        "switch to it if it is not. The field for the recipient is empty: look the address up in "
        "the official listing and type it in yourself. Check the text and the CV too, then send "
        "it yourself in Gmail. After that, press I applied here.",
    ),
    "draft_outdated": (
        "⚠️ Şirket bu taslaktan sonra ilanı değiştirmiş ya da kapatmış. Göndermeden önce ilanın "
        "sayfasına bak. Artık uymuyorsa taslağı Gmail'de sil.",
        "⚠️ The company has changed or closed this listing since the draft was made. Look at its "
        "page before you send it, and delete the draft in Gmail if it does not fit any more.",
    ),
    "draft_not_checked": (
        "⚠️ Gmail'deki taslağın önizlemeyle aynı ve alıcısının boş olduğunu doğrulayamadım. "
        "Göndermeden önce alıcı alanlarını ve her satırı kontrol et.",
        "⚠️ I could not confirm that the draft in Gmail equals the preview and has no recipient. "
        "Check the fields for recipients and every line before you send it.",
    ),
    "dry_run": (
        "🧪 Deneme modu: Gmail'de taslak yok, hiçbir şey gönderilmedi. Dosya: {path}",
        "🧪 Test mode: there is no draft in Gmail, and nothing was sent. The file: {path}",
    ),
    "saved_already": (
        "🧪 Bu taslağı zaten kaydettim, ikinci kopyayı oluşturmadım. Hiçbir şey gönderilmedi.",
        "🧪 This draft is already saved, and I made no second copy. Nothing was sent.",
    ),
    "create_failed": (
        "⚠️ Taslak oluşturulamadı: {error}\nHiçbir şey gönderilmedi. Tekrar denemek için aynı "
        "düğmeye bas.",
        "⚠️ Could not create the draft: {error}\nNothing was sent. Press the same button to try "
        "again.",
    ),
    "draft_login": (
        "Gmail bağlantısı yok ya da süresi dolmuş. Bilgisayarında şunu çalıştır: "
        "internship-agent gmail on",
        "Gmail is not connected, or the sign-in has ended. Run this on your computer: "
        "internship-agent gmail on",
    ),
    "draft_account": (
        "Bağlı Gmail hesabı, profilindeki adres ve bu e-postanın göndereni aynı değil. "
        "Bilgisayarında şunu çalıştır: internship-agent gmail status. Profilini yeni "
        "değiştirdiysen InternOS'u yeniden başlat.",
        "The connected Gmail account, the address in your profile and the sender of this email are "
        "not the same. Run this on your computer: internship-agent gmail status. If you have just "
        "changed your profile, start InternOS again.",
    ),
    "draft_refused": ("Gmail taslağı kabul etmedi.", "Gmail refused the draft."),
    "draft_connection": ("Gmail'e ulaşılamadı.", "Gmail could not be reached."),
    "draft_file": ("Dosya kaydedilemedi.", "The file could not be saved."),
    "draft_addressed": (
        "E-postada bir alıcı vardı. InternOS alıcısı olan bir taslak oluşturmaz.",
        "The email named a recipient. InternOS creates no draft that has one.",
    ),
    "cv_problem": (
        "⚠️ Önizleme hazırlanamadı: {error}\nDüzeltip Başvuruyu hazırla'ya tekrar bas.",
        "⚠️ Could not prepare the preview: {error}\nFix it and press Prepare application again.",
    ),
    "cv_not_as_saved": (
        "CV sürümü {number} kaydedildiği gibi değil ya da bunu doğrulayamıyorum. Bilgisayarında "
        "şunu çalıştır: internship-agent cv build",
        "CV version {number} is not the file that was saved, or I cannot verify it. Run this on "
        "your computer: internship-agent cv build",
    ),
    "cv_fix": (
        "Bilgisayarında internship-agent cv check ile bak. Yenisini cv build yapar, cv use seçer.",
        "Look at it on your computer with internship-agent cv check. cv build makes a new one, and "
        "cv use chooses it.",
    ),
    "content_changed": (
        "⚠️ Bu önizlemeden sonra ilan, CV'n, bilgilerin ya da Gmail bağlantın değişmiş. "
        "Taslak oluşturmadım. Güncel hali aşağıda, uygunsa oradan devam et.",
        "⚠️ The listing, your CV, your details or the connection to Gmail have changed since this "
        "preview. No draft was created. Check the new one below and go on from there.",
    ),
    "already_handled": ("Bu zaten işlendi.", "This was already handled."),
    "draft_unclear": (
        "⚠️ Taslağın Gmail'de oluşup oluşmadığını bilmiyorum, bağlantı yarıda kesildi. İkinci bir "
        "taslak oluşmasın diye tekrar denemiyorum. Hiçbir şey gönderilmedi. Gmail'de Taslaklar'a "
        "bak:",
        "⚠️ I cannot tell whether the draft is in Gmail, because the connection was interrupted. "
        "I will not try again, so that there is no second one. Nothing was sent. Check Drafts in "
        "Gmail:",
    ),
    "send_unclear": (
        "⚠️ InternOS'un eski bir sürümü bu başvuruyu göndermeye çalışırken yarıda kaldı. Mailin "
        "gidip gitmediğini bilmiyorum. Bu sürüm mail göndermez. Gmail'de Gönderilenler'e bak:",
        "⚠️ An older version of InternOS was interrupted while it sent this application. I cannot "
        "tell whether the email went out. This version sends none. Check Sent in Gmail:",
    ),
    "is_indrafts": ("✅ Taslaklar'da var", "✅ It is in Drafts"),
    "is_insent": ("✅ Gönderilenler'de var", "✅ It is in Sent"),
    "not_there": ("❌ Orada yok", "❌ It is not there"),
    "confirmed_sent": ("Gönderildi olarak kaydettim.", "Recorded as sent."),
    "confirmed_missing": (
        "Orada olmadığını kaydettim. Aşağıdaki önizleme uygunsa taslağı yeniden oluşturabilirsin.",
        "Recorded as missing. If the preview below is right, you can create the draft again.",
    ),
    "letter_failed": ("⚠️ Mektup yazılamadı: {error}", "⚠️ Could not write the letter: {error}"),
    "marked_applied": ("✅ Başvuruldu olarak kaydettim.", "✅ Marked as applied."),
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
    "cv_contact_bad": (
        "CV'deki iletişim bilgileri profilindekiyle aynı değil: {found}",
        "The contact details in the CV are not those of your profile: {found}",
    ),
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
    "cv_part_other_email": ("içinde başka bir e-posta adresi var", "another email address in it"),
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
