"""How a company takes applications, read from its listing. No answer here ever holds an address."""

import time
from typing import get_args

import pytest

from internship_agent import application_method
from internship_agent.application_method import Method, method_of
from internship_agent.identity import FIRST_PARTY

JOBS = "jobs@acme.example"
# One listing in a line. JOBS stands for an address, and ' / ' for a new line in the listing.
BY_EMAIL = """
Please send your CV to JOBS.
Send us your CV and cover letter at JOBS.
Submit your resume and a short cover letter to JOBS by 31 January 2027.
Email your CV to JOBS
E-mail your resume to JOBS today!
Interested? Send your CV to JOBS.
If you are interested, please send your CV to JOBS.
If you're interested in this internship, send your CV (PDF) to JOBS.
Interested candidates should send their CV to JOBS.
Candidates should submit their application to JOBS.
Applications should be sent to JOBS.
Applications can be submitted by email to JOBS.
CVs must be sent to JOBS before 15 February.
To apply, please email JOBS.
To apply, email your CV to JOBS.
To apply, send an email to JOBS with your CV attached.
To apply, contact JOBS.
How to apply: JOBS
How to apply? Send your CV to JOBS.
Apply by email: JOBS
Apply by sending your CV to JOBS.
Apply now by sending us your CV and cover letter to JOBS!
Apply via email at JOBS
Apply at JOBS.
You can apply by email to JOBS.
CV: JOBS
Email for applications: JOBS
Applications to: JOBS
Email JOBS with your CV and cover letter.
Write to JOBS with your CV and we will answer within a week.
Don't hesitate to send your CV to JOBS.
Don’t wait, send your CV to JOBS!
Send your CV to JOBS (a cover letter is not required).
Send your CV and a link to your GitHub profile to JOBS.
Send your CV with the subject "Python Intern" to JOBS.
Send your CV in English to our recruitment team at JOBS.
Forward your resume to JOBS and let us know if you have any questions.
Join our team and send your CV to JOBS.
We would love to meet you, so send your CV to JOBS.
We look forward to receiving your application at JOBS.
Apply on our website or send your CV to JOBS.
Apply through our portal or by email to JOBS.
Send your CV to JOBS or apply through our portal.
Apply on our website. Alternatively, send your CV to JOBS.
Apply on our website. You can also send your CV to JOBS.
Send your CV to JOBS and questions to info@acme.example.
Send your CV to JOBS, for more information contact info@acme.example.
For more information contact info@acme.example, and to apply send your CV to JOBS.
Send your CV to JOBS. Questions? Write to hr@acme.example.
Send your CV to JOBS. For more information, contact info@acme.example.
Send your CV to JOBS. If you need an accommodation, email access@acme.example.
Contact: hello@acme.example / Send your CV to JOBS
Czekamy na Twoje CV pod adresem JOBS!
Czekamy na CV: JOBS
Send your CV to the following address: / JOBS
How to apply: / Send your CV to JOBS
Please send your application (CV, transcript of grades) to JOBS
Please email your resume to JOBS. We do not accept calls.
Submit applications to JOBS
Resumes: JOBS
Please apply to JOBS
Please apply with your CV and cover letter to JOBS
Send your CV for the Python Intern position to JOBS
Send your CV to Acme at JOBS
Email JOBS to apply.
Contact us at JOBS to apply for this internship!
CV → JOBS
Job applications: JOBS
Send your CV here: JOBS
Send your CV to JOBS or upload it on our website.
Send your CV to JOBS. Your application data: privacy@acme.example
Python, SQL and English. Please send your CV to JOBS. Applications are reviewed on a rolling basis.
Sounds like you? Drop us your CV at JOBS.
Sound good? Then send us your resume: JOBS
Ready to join us? Email your CV to JOBS
Please forward your CV in English to JOBS before the end of January.
All applications should be emailed to JOBS.
To be considered, please submit your CV to JOBS.
Please submit your CV along with a cover letter to JOBS.
Kindly send your updated resume to JOBS
We offer 20 hours a week and mentoring. If this sounds like you, send your CV to JOBS.
Send your application to JOBS with the subject line: Python Intern
You may apply by emailing your CV to JOBS.
Application process / 1. Send your CV to JOBS / 2. Short call / 3. Technical interview
Apply: send your CV to JOBS
Interested students are invited to send their CV and transcript to JOBS.
Submit your CV and portfolio (if any) to JOBS
Prepare your CV and send it to JOBS.
Apply by e-mail to JOBS. No phone calls, please.
E-mail us your CV at JOBS
If you want to join, send your CV and a few words about yourself to JOBS.
Interested? Email us at JOBS with your resume.
Applications (CV + cover letter) to: JOBS
Send us your application: JOBS
Please apply by sending your resume to JOBS by March 1st.
Your application, including CV and grades, should be sent to JOBS
Think you'd fit in? Send your CV to JOBS
Please send CV to JOBS
Drop your resume at JOBS
Please email your application to JOBS no later than 31 May 2027.
Wyślij swoje CV na JOBS.
Wyślij nam CV i list motywacyjny na adres e-mail: JOBS
Prosimy o przesyłanie CV wraz z listem motywacyjnym na adres JOBS.
Osoby zainteresowane prosimy o przesłanie CV na adres JOBS
Zainteresowane osoby prosimy o przesyłanie aplikacji na adres: JOBS.
CV prosimy wysyłać na adres JOBS
CV w języku angielskim prosimy przesłać na JOBS do 31 stycznia 2027.
Aplikuj na adres JOBS
Aplikuj mailowo: JOBS
Aplikuj, wysyłając CV na adres JOBS.
Aplikacje prosimy przesyłać na JOBS
Aplikacje przyjmujemy pod adresem JOBS.
Dokumenty aplikacyjne należy przesłać na adres JOBS
Zgłoszenia: JOBS
Aby aplikować, wyślij CV na JOBS.
Aby aplikować, napisz na JOBS.
Nie czekaj, wyślij CV na JOBS!
Jeśli jesteś zainteresowany, wyślij CV na adres JOBS.
Jesteś zainteresowana? Wyślij CV na JOBS.
Wyślij CV na JOBS, a pytania na info@acme.example.
Wyślij CV na adres JOBS. W razie pytań pisz na info@acme.example.
Aplikuj przez naszą stronę lub wyślij CV na JOBS.
Aplikuj przez formularz. Możesz też wysłać CV na JOBS.
Podeślij CV na JOBS
Napisz do nas na JOBS i dołącz CV.
CV z dopiskiem „Staż IT” wyślij na JOBS.
Napisz na JOBS, aby aplikować.
Send your CV to JOBS. Inspektor danych czyta zgłoszenia pod iod@acme.example
Prosimy o przesłanie CV na adres JOBS. Informujemy, że odpowiemy na wybrane zgłoszenia.
Osoby zainteresowane ofertą prosimy o przesłanie CV na adres: JOBS
Zainteresowanych studentów prosimy o wysłanie CV na JOBS
Jeżeli chcesz do nas dołączyć, wyślij CV na JOBS
Wyślij nam swoje CV oraz krótki list motywacyjny: JOBS
Zgłoszenia prosimy przesyłać drogą elektroniczną na adres JOBS
Aplikacje w języku angielskim prosimy kierować na: JOBS
CV ślij na JOBS
Swoje zgłoszenie wyślij mailem na JOBS do 15 lutego 2027 r.
Zachęcamy do przesyłania CV na adres JOBS.
Zapraszamy do składania aplikacji na adres JOBS
Jak aplikować? / Wyślij CV na adres JOBS.
W celu aplikowania prosimy o przesłanie CV na JOBS
Aplikuj wysyłając CV na adres JOBS
Aplikuj poprzez przesłanie CV na adres JOBS
CV prosimy przesyłać na adres JOBS
Prosimy o przesyłanie aplikacji na adres e-mail: JOBS
Aplikacje proszę wysyłać na JOBS
CV wraz z listem motywacyjnym prosimy przesłać na adres: JOBS
Czekamy na Twoje CV: JOBS
Jesteś zainteresowany? Prześlij CV na JOBS
Prosimy o wysłanie CV w języku angielskim na adres JOBS
Dokumenty aplikacyjne prosimy składać na adres JOBS
For our office in Warsaw, send your CV to JOBS.
For the Warsaw office / Send your CV to JOBS.
Warsaw office: send your CV to JOBS.
For this internship, send your CV to JOBS.
For the Data Intern position, send your CV to JOBS.
Send your CV to JOBS for the Data Intern position.
Send your CV to JOBS for this role.
Send your CV to JOBS if you want to join us.
Send your CV to JOBS (Warsaw office).
Send your CV to JOBS and we will get back to you within two weeks.
Send your CV to JOBS as soon as possible.
Do you want to work with us? Send your CV to JOBS.
Does this sound like you? Send your CV to JOBS.
We have offices in London and Berlin. Send your CV to JOBS.
How to apply / Send your CV to JOBS
Friendly team / Send your CV to JOBS
This mailbox is for our Warsaw internships. Send your CV to JOBS.
Dla biura w Warszawie: wyślij CV na JOBS.
Oferta w Warszawie: wyślij CV na JOBS.
Dla studentów: wyślij CV na JOBS.
Jeśli chcesz rozwijać się z nami, wyślij CV na JOBS.
Wyślij CV na JOBS do 31 stycznia 2027 r.
"""
# A page and nothing else, whatever address stands beside it
ON_A_PAGE = """
Apply through our website.
Apply for this internship on our website.
Apply only via our portal.
Please apply directly on our website.
You can easily apply exclusively through our portal.
Aplikuj wyłącznie przez formularz.
Aplikować można tylko przez stronę.
Apply for the Python Intern position through our careers page.
Apply online at https://acme.example.
Apply here: https://acme.example/jobs
Apply: www.acme.example
Aplikuj przez stronę internetową.
Aplikuj na stanowisko przez formularz.
CV prześlij przez formularz.
Aplikacje przyjmujemy online.
Only online applications are accepted.
Applications via our portal.
Submit your CV on our site.
Click the button below to apply.
Fill in the application form.
Wypełnij formularz aplikacyjny.
Please upload your resume in our system.
Apply through our portal, for more information contact info@acme.example.
Apply online only, for more information contact careers@acme.example.
Apply through our portal, for more information contact JOBS.
Apply through our portal; contact JOBS.
Apply via the form on our website. Contact: JOBS
Apply on our website, write to JOBS if you have questions.
Applications are accepted only through our portal. Send your CV to JOBS.
Send your CV to JOBS. Applications are accepted only via our online form.
Send your CV to JOBS. Applications must be submitted through our careers page.
You must also apply through our portal. Send your CV to JOBS.
Unable to apply online? Send your CV to JOBS.
After you send your CV to JOBS, fill in the form.
Send your CV to JOBS. Do not email us your application.
Send your CV through our portal and your questions to JOBS
Submit your application on our website or contact JOBS.
Submit your application via Workday. Recruiter: JOBS
Fill in the application form and send it, or contact JOBS
You can send your CV to JOBS, but we only consider applications submitted on our website.
Please submit your application online. If you have technical difficulties, send your CV to JOBS.
Applications via our careers portal; general enquiries to JOBS.
Apply via the button above. Any doubts? JOBS
Only online applications will be considered. Our office: JOBS
Upload your CV on our careers page or contact JOBS for assistance.
Apply on our careers site; JOBS can help.
Please apply online. Recruiter: Anna Nowak, JOBS
Submit your CV through the portal, and direct any questions to JOBS.
Send your CV through the portal, not to JOBS
Unable to apply online? Send your CV to JOBS
Send your CV to JOBS. / Applications by email will not be considered.
Send your CV to JOBS. / All applications must be submitted through our website.
Apply only via our portal. Send your CV to JOBS.
Email your CV to JOBS. CVs sent by email are not accepted.
Aplikuj przez nasz portal, w razie pytań pisz na JOBS
Aplikuj wyłącznie online, więcej informacji: JOBS
Aplikacje przyjmujemy wyłącznie przez formularz. CV wyślij na JOBS
Wyślij CV na JOBS. Zgłoszenia przyjmujemy tylko przez naszą stronę internetową.
Więcej o procesie: JOBS. Aplikuj online.
Osoby, które nie mogą aplikować online, prosimy o przesłanie CV na JOBS
Aplikacje przyjmujemy przez Workday, CV wysłane na JOBS nie będą czytane
Aplikuj przez portal, a w razie pytań napisz do nas na JOBS
CV składaj przez formularz. Kontakt do rekrutera: JOBS
Aplikacje tylko przez stronę, informacje: JOBS
Aplikuj online. Szczegóły: JOBS
Wyślij CV na JOBS. / Aplikacje przyjmujemy wyłącznie przez formularz.
"""
# An address is there, and nobody asks for an application at it. Or it is said once so and once
# otherwise.
NOT_SAID = """
Apply online. Send your CV to JOBS.
Apply through our portal. Send your CV to JOBS.
Apply now! Contact JOBS for details.
Apply today and contact our recruiter at JOBS
Apply before 30 June, our recruiter is JOBS
Need help with your application? Email JOBS
Need an accommodation? Send your CV to JOBS.
If you have trouble with the form, send your CV to JOBS.
If you have questions about how to apply, contact JOBS.
Questions about your application: JOBS
Application questions: JOBS
Application support: JOBS
Application status: JOBS
For information on how to apply, contact JOBS.
Not sure how to apply? Email JOBS
Technical problems with the application form: JOBS
We will forward your application to JOBS.
We read your CV and send it to JOBS.
We read every application, and forward it to JOBS.
Your application is forwarded to JOBS.
Applications are forwarded to JOBS.
Our recruiters send your CV to JOBS.
If you send your CV to JOBS, we will reply within a week.
Please don’t send your CV to JOBS
Do not hesitate to contact JOBS.
Send your CV through our portal, and contact JOBS.
Send your feedback about the application to JOBS
To apply, visit https://acme.example/jobs. Contact JOBS
To apply, visit our portal, or contact JOBS
Click "Apply" below. Send your CV to JOBS.
We build applications. Contact JOBS
Deploy applications to JOBS
Email JOBS with questions about your CV
Email JOBS with your CV questions
Contact JOBS with your application number
If you are hired, send your documents to JOBS
Send the documents to JOBS
Applications close on 30 June. JOBS
Applications close on 30 June, JOBS
To apply for an accommodation, contact JOBS
Email JOBS to learn how to apply.
Do you have questions about the application? JOBS
Send applications and inquiries to JOBS
Careers: JOBS
E-mail: JOBS
Recruitment: JOBS / JOBS
For accessibility support during the application process, email JOBS
You will find the application form on our site. For assistance: JOBS
We only accept applications through Greenhouse. JOBS is for press.
Recruitment process: online form, call, interview. Coordinator: JOBS
If you want to withdraw your application, write to JOBS.
To withdraw your CV, email JOBS
To delete your application, contact JOBS
To update your application send an email to JOBS
Have you applied already? Ask about your application at JOBS
Your CV will be stored by Acme, JOBS
Report bugs in our applications to JOBS
Submit bug reports to JOBS
You will support customers who send applications to JOBS
If you applied and did not hear back, write to JOBS
Apply through the portal, e-mail JOBS if it fails.
Apply with one click. Talk to a human: JOBS
Before applying, contact JOBS
Before you apply, email JOBS
We'd love to chat: JOBS
Administratorem danych jest Acme, JOBS
For visa support with your application: JOBS
Send your CV to JOBS. Then fill in the form on our website.
Applicants with a disability can send their CV to JOBS
We received your CV? Check the status at JOBS
Submit your application via the link and reach out to JOBS
Applications are open until May. Reach us at JOBS
To learn more about how we process applications, contact JOBS
Your application is reviewed by our team (JOBS).
Apply today! JOBS is happy to tell you more.
Please do not send CVs to JOBS
CVs sent to JOBS will be ignored.
We don't accept resumes at JOBS.
If your application was rejected, write to JOBS
Would you like feedback on your application? JOBS
Would you like to know more before you apply? Write to JOBS
To request a reasonable accommodation to apply, email JOBS
Applicants who need assistance should email their CV to JOBS
Send your CV to JOBS only if you were referred by an employee.
W sprawie dostosowania procesu rekrutacji prosimy o kontakt: JOBS
To apply, visit our website. Email: JOBS
Aplikuj przez formularz, kontakt: JOBS
Aplikuj przez stronę. Wyślij CV na JOBS.
Kontakt: JOBS
Kontakt w sprawie rekrutacji: JOBS
Więcej informacji o rekrutacji: JOBS
Pytania dotyczące rekrutacji: JOBS
Pytania o aplikację kieruj na JOBS
Masz problem z wysłaniem CV? Napisz na JOBS
Pomoc techniczna przy wysyłaniu CV: JOBS
Osoby z niepełnosprawnościami prosimy o kontakt: JOBS
W sprawie udogodnień w procesie rekrutacji pisz na JOBS
Po wysłaniu CV na JOBS otrzymasz odpowiedź
Prosimy nie wysyłać CV na JOBS
Przekażemy Twoje CV na JOBS
Aplikuj już dziś! Rekruter: JOBS
Kliknij Aplikuj. Wyślij CV na JOBS.
Zgłoszenia RODO: JOBS
Chcesz wycofać swoją aplikację? Napisz na JOBS
Aby usunąć CV z bazy, napisz na JOBS
Aplikuj klikając przycisk poniżej, a w sprawach technicznych pisz na JOBS
Rekrutację prowadzi Anna, JOBS
Status aplikacji sprawdzisz pod JOBS
Zgoda na przetwarzanie danych: JOBS
CV przechowujemy rok, kontakt JOBS
Masz pytania dotyczące aplikacji? Pisz: JOBS
Nie przesyłaj CV na JOBS
Po wysłaniu aplikacji skontaktujemy się z adresu JOBS
Po przesłaniu CV otrzymasz odpowiedź z JOBS
"""
# What a listing for software says about its work
SOFTWARE = """
You will build web applications on our platform.
Apply what you learn in real systems.
Use Python to apply models in online systems.
You must know how web applications work in distributed systems.
Work on scalable online applications.
Design tools that address real needs, not toys.
Tworzenie aplikacji na naszej platformie.
Rozwijasz aplikacje w systemach bankowych, nie tylko prototypy.
You press for quality in every application.
Send data from sensors to our platform.
We ship applications, not slides.
You will accept data in web forms.
Only our platform runs applications at this scale.
Users submit forms in our applications.
Learn how to deploy applications online.
We apply SQL and Python to projects on site.
They apply to HR ops on site.
"""


def lines(texts: str) -> list[str]:
    return [line.replace("JOBS", JOBS).replace(" / ", "\n") for line in texts.strip().splitlines()]


@pytest.fixture
def method(make_job):
    def find(text: str, source: str = "greenhouse") -> Method:
        return method_of(make_job(description=text, source=source))

    return find


@pytest.mark.parametrize("text", lines(BY_EMAIL))
def test_a_request_for_applications_by_email_is_understood(method, text: str) -> None:
    assert method(text) == "email"


@pytest.mark.parametrize("text", lines(ON_A_PAGE))
def test_a_company_that_takes_applications_only_on_its_page(method, text: str) -> None:
    assert method(text) == "portal"


@pytest.mark.parametrize("text", ["", "Python, SQL.", *lines(NOT_SAID), *lines(SOFTWARE)])
def test_what_is_not_said_is_not_guessed(method, text: str) -> None:
    assert method(text) == "unknown"


@pytest.mark.parametrize("text", lines(SOFTWARE))
def test_talk_about_software_changes_nothing(method, text: str) -> None:
    """'Applications' and 'apply' are also what the work is about."""
    assert method(f"{text}\nSend your CV to {JOBS}.") == "email"
    assert method(f"{text}\nPlease apply through our website.") == "portal"


@pytest.mark.parametrize(
    "text",
    [
        "Apply only on our website.\nAlternatively, send your CV to JOBS.",
        "Send your CV to JOBS. Applications are accepted only through our portal.",
        "Aplikacje przyjmujemy wyłącznie przez formularz.\nMożesz też wysłać CV na JOBS.",
        "Send your CV to JOBS.\nWe do not accept emailed applications.",
        "We cannot accept applications by email. Send your CV to JOBS",
        "Nie przyjmujemy zgłoszeń drogą mailową. Wyślij CV: JOBS",
        "Wyślij CV: JOBS. Nie rozpatrujemy CV wysłanych e-mailem.",
    ],
)
def test_only_the_page_counts_when_the_listing_rules_out_an_email(method, text: str) -> None:
    """Whatever address stands in it. Otherwise the student is led to the wrong way to apply."""
    assert method(text.replace("JOBS", JOBS)) == "portal"


@pytest.mark.parametrize(
    "text",
    [
        "Apply on our website or send your CV to JOBS.",
        "Send your CV to JOBS or apply on our website.",
        "Apply on our website.\nAlternatively, send your CV to JOBS.",
        "Send your CV to JOBS.\nYou can also apply on our website.",
        "Aplikuj przez formularz lub wyślij CV na JOBS.",
        "Applications by email are welcome, or apply on our website.",
    ],
)
def test_a_choice_leaves_the_email_open(method, text: str) -> None:
    assert method(text.replace("JOBS", JOBS)) == "email"


@pytest.mark.parametrize("source", ["adzuna", "alerts", "linkedin", "test", ""])
def test_a_copy_elsewhere_does_not_say_that_the_company_takes_emails(method, source) -> None:
    """A search engine or an email can say anything. That a page is the only way costs nothing."""
    assert method(f"Send your CV to {JOBS}", source) == "unknown"
    assert method("Please apply only on our careers page.", source) == "portal"


def test_every_source_of_a_company_counts(method) -> None:
    assert len(FIRST_PARTY) >= 8
    for source in FIRST_PARTY:
        assert method(f"Send your CV to {JOBS}", source) == "email"


def test_the_module_can_name_no_address() -> None:
    """There is no function any more that takes an address out of a listing."""
    assert set(get_args(Method)) == {"email", "portal", "unknown"}
    public = {name for name in vars(application_method) if not name.startswith("_")}
    ours = {
        name
        for name in public
        if getattr(vars(application_method)[name], "__module__", "") == application_method.__name__
    }
    assert ours == {"method_of"}


@pytest.mark.parametrize(
    "text",
    [
        "your cv and " * 3000 + f"send to {JOBS}",
        "send your cv, " * 3000 + JOBS,
        "to apply, please " * 3000 + JOBS,
        "apply on our website or " * 2000 + JOBS,
        "apply for " * 4000 + "x",
        "submit your cv " * 3000,
        f"{JOBS} " * 1500,
        ", " * 8000 + JOBS,
        "click " * 5000 + "apply",
        "applications by " * 3000,
        "Apply:\n" * 4000,
        "?\n" * 8000 + "apply online",
    ],
    ids=range(12),
)
def test_a_text_without_an_end_does_not_stop_the_program(method, text: str) -> None:
    """A listing is text from strangers, and patterns can take minutes for some of it."""
    started = time.perf_counter()
    method(text)
    assert time.perf_counter() - started < 5
