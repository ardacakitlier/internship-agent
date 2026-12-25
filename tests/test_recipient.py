"""An application may go only to an address that the company itself gives for applications."""

import time

import pytest

from internship_agent.identity import FIRST_PARTY
from internship_agent.recipient import application_address, find_recipient

JOBS = "jobs@acme.example"
# One sentence in a line. JOBS stands for the address, and ' / ' for a new line in the listing.
REQUESTS_EN = """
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
"""
REQUESTS_PL = """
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
CV z klauzulą o przetwarzaniu danych osobowych prosimy wysyłać na adres JOBS
Napisz do nas na JOBS i dołącz CV.
CV z dopiskiem „Staż IT” wyślij na JOBS.
Napisz na JOBS, aby aplikować.
Wyślij CV z klauzulą RODO na JOBS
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
"""
NO_REQUEST_EN = """
Apply through our portal, for more information contact info@acme.example.
Apply online only, for more information contact careers@acme.example.
Apply through our portal, for more information contact JOBS.
Apply through our portal; contact JOBS.
Apply via the form on our website. Contact: JOBS
Apply on our website, write to JOBS if you have questions.
Apply online. Send your CV to JOBS.
Apply through our portal. Send your CV to JOBS.
Applications are accepted only through our portal. Send your CV to JOBS.
Send your CV to JOBS. Applications are accepted only via our online form.
Send your CV to JOBS. Applications must be submitted through our careers page.
You must also apply through our portal. Send your CV to JOBS.
Apply now! Contact JOBS for details.
Apply today and contact our recruiter at JOBS
Apply before 30 June, our recruiter is JOBS
Need help with your application? Email JOBS
Need an accommodation? Send your CV to JOBS.
Unable to apply online? Send your CV to JOBS.
If you have trouble with the form, send your CV to JOBS.
If you have questions about how to apply, contact JOBS.
Questions about your application: JOBS
Application questions: JOBS
Application support: JOBS
Application status: JOBS
Application contact: JOBS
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
After you send your CV to JOBS, fill in the form.
Please don’t send your CV to JOBS
Do not hesitate to contact JOBS.
Send your CV to JOBS. Do not email us your application.
Send your CV to JOBS. This mailbox is not monitored.
Send your CV through our portal and your questions to JOBS
Send your CV through our portal, and contact JOBS.
Submit your application on our website or contact JOBS.
Submit your application via Workday. Recruiter: JOBS
Fill in the application form and send it, or contact JOBS
Send your feedback about the application to JOBS
To apply, visit https://acme.example/jobs. Contact JOBS
To apply, visit our portal, or contact JOBS
Send your CV to JOBS or hr@acme.example.
Send your CV to JOBS or, for data roles, to data@acme.example
Send your CV to JOBS. Data people send their CV to data@acme.example.
Send your CV to JOBS. Please submit your resume to careers@acme.example.
Terms and conditions apply: JOBS
Click "Apply" below. Send your CV to JOBS.
We build applications. Contact JOBS
Deploy applications to JOBS
Email JOBS with questions about your CV
Email JOBS with your CV questions
Contact JOBS with your application number
Candidates outside Poland send their CV to JOBS
Former employees should send their CV to JOBS
The team ships applications: JOBS
If you are hired, send your documents to JOBS
Send the documents to JOBS
Send your CV to JOBS. Applications are no longer accepted.
Apply by 30 June. JOBS
Applications close on 30 June. JOBS
Ready to apply? JOBS
Applications close on 30 June, JOBS
To apply for a work permit, contact JOBS
To apply for an accommodation, contact JOBS
Email JOBS to learn how to apply.
Contact JOBS to apply for a parking space.
Apply through our portal or email JOBS
Do you have questions about the application? JOBS
You can send your CV to JOBS, but we only consider applications submitted on our website.
Please submit your application online. If you have technical difficulties, send your CV to JOBS.
Send applications and inquiries to JOBS
Careers: JOBS
E-mail: JOBS
Recruitment: JOBS / JOBS
Apply now, our team: JOBS
Send your CV today, our team: JOBS
For accessibility support during the application process, email JOBS
Send your CV to JOBS. Send your CV to hr@agency.example.
Send your CV to JOBS and hr@acme.example
Send your CV to JOBS. Applications go to hr@acme.example
Applications via our careers portal; general enquiries to JOBS.
Apply via the button above. Any doubts? JOBS
You will find the application form on our site. For assistance: JOBS
Only online applications will be considered. Our office: JOBS
We only accept applications through Greenhouse. JOBS is for press.
Recruitment process: online form, call, interview. Coordinator: JOBS
If you want to withdraw your application, write to JOBS.
To withdraw your CV, email JOBS
To delete your application, contact JOBS
To update your application send an email to JOBS
Have you applied already? Ask about your application at JOBS
Your CV will be stored by Acme, JOBS
By sending your CV you agree to our rules. JOBS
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
Internal candidates send their CV to JOBS
For senior roles, send your CV to senior@acme.example; for internships, see our website.
We received your CV? Check the status at JOBS
Upload your CV on our careers page or contact JOBS for assistance.
Apply on our careers site; JOBS can help.
Please apply online. Recruiter: Anna Nowak, JOBS
Submit your CV through the portal, and direct any questions to JOBS.
Submit your application via the link and reach out to JOBS
Applications are open until May. Reach us at JOBS
Send your CV through the portal, not to JOBS
To learn more about how we process applications, contact JOBS
Your application is reviewed by our team (JOBS).
Apply today! JOBS is happy to tell you more.
Please do not send CVs to JOBS
CVs sent to JOBS will be ignored.
We don't accept resumes at JOBS.
If your application was rejected, write to JOBS
Would you like feedback on your application? JOBS
Would you like to know more before you apply? Write to JOBS
Unable to apply online? Send your CV to JOBS
To request a reasonable accommodation to apply, email JOBS
Applicants who need assistance should email their CV to JOBS
Send your CV to JOBS only if you were referred by an employee.
W sprawie dostosowania procesu rekrutacji prosimy o kontakt: JOBS
Send your CV to JOBS. Send your CV to talent@acme.example.
Send your CV to JOBS. / Applications by email will not be considered.
Send your CV to JOBS. / All applications must be submitted through our website.
Apply only via our portal. Send your CV to JOBS.
To apply, visit our website. Email: JOBS
Email your CV to JOBS. CVs sent by email are not accepted.
"""
NO_REQUEST_PL = """
Aplikuj przez nasz portal, w razie pytań pisz na JOBS
Aplikuj przez formularz, kontakt: JOBS
Aplikuj wyłącznie online, więcej informacji: JOBS
Aplikuj przez stronę. Wyślij CV na JOBS.
Aplikacje przyjmujemy wyłącznie przez formularz. CV wyślij na JOBS
Wyślij CV na JOBS. Zgłoszenia przyjmujemy tylko przez naszą stronę internetową.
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
Wyślij CV na JOBS. Aplikacje rozpatruje hr@acme.example
Chcesz wycofać swoją aplikację? Napisz na JOBS
Aby usunąć CV z bazy, napisz na JOBS
Aplikuj klikając przycisk poniżej, a w sprawach technicznych pisz na JOBS
Rekrutację prowadzi Anna, JOBS
Więcej o procesie: JOBS. Aplikuj online.
Status aplikacji sprawdzisz pod JOBS
Osoby, które nie mogą aplikować online, prosimy o przesłanie CV na JOBS
Aplikacje przyjmujemy przez Workday, CV wysłane na JOBS nie będą czytane
Zgoda na przetwarzanie danych: JOBS
CV przechowujemy rok, kontakt JOBS
Aplikuj przez portal, a w razie pytań napisz do nas na JOBS
CV składaj przez formularz. Kontakt do rekrutera: JOBS
Masz pytania dotyczące aplikacji? Pisz: JOBS
Nie przesyłaj CV na JOBS
Aplikacje tylko przez stronę, informacje: JOBS
Po wysłaniu aplikacji skontaktujemy się z adresu JOBS
Aplikuj online. Szczegóły: JOBS
Po przesłaniu CV otrzymasz odpowiedź z JOBS
Wyślij CV na JOBS. / Aplikacje przyjmujemy wyłącznie przez formularz.
"""
# What a listing for software says about its work, and what a listing says about its portal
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
"""
PAGES = """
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
"""


def lines(*texts: str) -> list[str]:
    return [
        line.replace("JOBS", JOBS).replace(" / ", "\n")
        for text in texts
        for line in text.strip().splitlines()
    ]


@pytest.fixture
def address(make_job):
    def find(text: str, company: str = "Acme", source: str = "greenhouse") -> str | None:
        return application_address(make_job(description=text, company=company, source=source))

    return find


@pytest.mark.parametrize(
    "text",
    [
        f"Send your CV to {JOBS}",
        f"Please send your CV and cover letter to {JOBS}.",
        f"To apply, email {JOBS} with your resume!",
        f"Apply: {JOBS}",
        f"Applications: {JOBS}",
        f"Send your CV to:\n{JOBS}",
        f"Send your CV to <{JOBS}>.",
        f"Send your CV to Jobs@ACME.example ({JOBS})",
        f"Python and SQL. Submit your application to {JOBS}. We answer within a week.",
        f"Wyślij CV na adres {JOBS}",
        f"Prosimy o przesłanie CV na adres: {JOBS}",
        f"Aplikuj: {JOBS}",
        f"CV proszę wysłać na adres {JOBS}",
        f"Dokumenty można składać pod adresem {JOBS}",
        f"Swoje CV przesyłajcie na {JOBS}",
        f"Zgłoszenia prosimy kierować na adres {JOBS}.",
        f"Swoją aplikację wyślij na {JOBS}. Administrator danych: iod@acme.example",
        f"Send your CV to {JOBS}. Questions about privacy: privacy@acme.example",
    ],
)
def test_an_address_that_the_company_gives_for_applications(address, text: str) -> None:
    assert address(text) == JOBS


@pytest.mark.parametrize(
    "text",
    [
        "",
        "Apply on our website",
        # Mentioned, but nobody asks for an application there.
        JOBS,
        f"Contact: {JOBS}",
        f"Questions? Write to {JOBS}",
        f"Our recruiters only write from {JOBS}",
        f"Pytania prosimy kierować na adres {JOBS}",
        # The opposite is said.
        f"Do not send your CV to {JOBS}",
        f"Please don't apply by writing to {JOBS}",
        f"Applications sent to {JOBS} are not read",
        f"Nie wysyłaj CV na adres {JOBS}",
        f"If you send your CV to {JOBS}, it will be deleted",
        f"We cannot accept applications by email. Send your CV to {JOBS}",
        f"Send your CV to {JOBS}. Applications sent by e-mail will not be considered.",
        f"Nie przyjmujemy zgłoszeń drogą mailową. Wyślij CV: {JOBS}",
        f"Wyślij CV: {JOBS}. Aplikacje przesłane mailem nie będą rozpatrywane.",
        f"Wyślij CV: {JOBS}. Nie rozpatrujemy CV wysłanych e-mailem.",
        f"Send your CV to {JOBS}. We do not accept emailed applications.",
        f"Send your CV to {JOBS}. Email applications are not considered.",
        # Said once so and once otherwise.
        f"Send your CV to {JOBS}. For questions, write to {JOBS}",
        # For somebody else.
        f"If you need an accommodation to apply, email {JOBS}",
        f"Employees send a referral with the CV to {JOBS}",
        f"Agencies: send no unsolicited CVs to {JOBS}",
        "Send your CV to iod@acme.example",
        "Send your CV to privacy@acme.example",
        "Send your CV to no-reply@acme.example",
        "Send your CV to accommodations@acme.example",
        "Wyślij CV na daneosobowe@acme.example",
    ],
)
def test_with_any_doubt_there_is_no_address(address, text: str) -> None:
    assert address(text) is None


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Apply through our portal, for more information contact info@acme.example.", None),
        ("Apply online only, for more information contact careers@acme.example.", None),
        ("Please send your CV to jobs@acme.example.", "jobs@acme.example"),
    ],
)
def test_the_word_apply_next_to_an_address_is_not_enough(address, text, expected) -> None:
    """The three cases of the independent review of pull request 16."""
    assert address(text) == expected


@pytest.mark.parametrize("text", lines(REQUESTS_EN, REQUESTS_PL))
def test_a_request_for_applications_is_understood(address, text: str) -> None:
    assert address(text) == JOBS


@pytest.mark.parametrize("text", lines(NO_REQUEST_EN, NO_REQUEST_PL))
def test_everything_else_gives_no_address(address, text: str) -> None:
    assert address(text) is None


@pytest.mark.parametrize("way", ["Apply through our portal", "Aplikuj przez formularz"])
@pytest.mark.parametrize(
    "sign", [", ", "; ", ". ", " - ", " \u2013 ", " and ", " or ", " (", ": ", "\n"]
)
def test_no_joint_turns_an_address_for_information_into_one_for_applications(
    address, way: str, sign: str
) -> None:
    for purpose in (
        "for more information contact", "questions:", "contact us at", "our recruiter is",
        "our team:", "for support email", "w razie pytań pisz na", "kontakt:", "więcej informacji:",
    ):  # fmt: skip
        assert address(f"{way}{sign}{purpose} {JOBS}") is None, purpose


@pytest.mark.parametrize("text", lines(SOFTWARE))
def test_talk_about_software_does_not_hide_the_address(address, text: str) -> None:
    """'Applications' and 'apply' are also what the work is about."""
    assert address(f"{text}\nSend your CV to {JOBS}.") == JOBS


@pytest.mark.parametrize("text", lines(PAGES))
def test_a_page_and_an_address_without_a_choice_are_a_doubt(address, text: str) -> None:
    assert address(f"{text}\nSend your CV to {JOBS}.") is None
    assert address(f"Send your CV to {JOBS}.\n{text}") is None


@pytest.mark.parametrize(
    "text",
    [
        "Apply on our website or send your CV to JOBS.",
        "Send your CV to JOBS or apply on our website.",
        "Apply on our website.\nAlternatively, send your CV to JOBS.",
        "Send your CV to JOBS.\nYou can also apply on our website.",
        "Aplikuj przez formularz lub wyślij CV na JOBS.",
    ],
)
def test_a_choice_between_a_page_and_an_address_is_no_doubt(address, text: str) -> None:
    assert address(text.replace("JOBS", JOBS)) == JOBS


def test_the_names_in_a_listing_do_not_change_what_an_address_is_for(make_job) -> None:
    def find(text: str) -> str | None:
        title = "Customer Support Intern"
        return application_address(make_job(source="lever", title=title, description=text))

    assert find(f"Send your CV for the Customer Support Intern position to {JOBS}") == JOBS
    assert find(f"Customer Support Intern: {JOBS}") is None


def test_the_sentence_that_gives_the_address_is_kept(make_job) -> None:
    def sentence(text: str) -> str:
        found = find_recipient(make_job(source="lever", description=text))
        assert found and found.address == JOBS
        return found.sentence

    asks = "Prosimy o przesłanie CV na adres: Jobs@Acme.example."
    assert sentence(f"Python, SQL.\nWe pay well! {asks} Questions? hr@acme.example") == asks
    # What the address answers belongs to it.
    assert sentence(f"Send your CV to:\n{JOBS}\nGood luck") == f"Send your CV to: {JOBS}"
    # A listing without full stops, and one with a character that turns the text around
    endless = sentence(f"{'please ' * 40}, send your CV to {JOBS} {'word ' * 500}")
    assert endless.startswith("…") and endless.endswith("…") and len(endless) < 450
    assert f"send your CV to {JOBS}" in endless
    assert sentence(f"Send your \u202eCV to {JOBS}") == f"Send your CV to {JOBS}"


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
    ],
    ids=range(8),
)
def test_a_text_without_an_end_does_not_stop_the_program(address, text: str) -> None:
    """A listing is text from strangers, and patterns can take minutes for some of it."""
    started = time.perf_counter()
    address(text)
    assert time.perf_counter() - started < 5


# The mailbox is the company's own, but perhaps of another office, team or kind of job.
FOR_SOMEBODY_ELSE = """
For the London office, send your CV to JOBS.
For the London office: send your CV to JOBS.
For the London office / Send your CV to JOBS.
London office / Send your CV to JOBS.
London office: send your CV to JOBS.
Engineers: send your CV to JOBS.
For the Data Science internship, send your CV to JOBS.
For winter internships, send your CV to JOBS.
For senior positions: JOBS
If you want to work in marketing, send your CV to JOBS.
In Lisbon, send your CV to JOBS.
Outside Poland, send your CV to JOBS.
Are you based in London? Send your CV to JOBS.
Not in Warsaw? Send your CV to JOBS.
Returning interns, send your CV to JOBS.
Send your CV to JOBS for the London office.
Send your CV to JOBS if you live in Germany.
Send your CV to JOBS to apply for the Berlin internship.
Send your CV to JOBS (London office).
Send your CV to JOBS - Berlin
Send your CV to JOBS, London office.
Applications (London): JOBS
Send your CV to JOBS. This mailbox is for the London office only.
For the London office contact x@acme.example or send your CV to JOBS.
Dla biura w Krakowie: wyślij CV na JOBS.
Dla biura w Krakowie / Wyślij CV na JOBS.
Kandydaci z Krakowa: wyślij CV na JOBS.
Osoby z Krakowa prosimy o przesłanie CV na JOBS.
Mieszkasz w Gdańsku? Wyślij CV na JOBS.
Jeśli mieszkasz w Gdańsku, wyślij CV na JOBS.
Na stanowiska seniorskie: wyślij CV na JOBS.
Wyślij CV na JOBS, jeśli mieszkasz w Gdańsku.
Wyślij CV na adres JOBS (biuro w Krakowie).
Wyślij CV na JOBS w przypadku oferty w Krakowie.
"""
# The same kinds of sentences, and they name nothing but this opening: an internship in Warsaw.
FOR_THIS_OPENING = """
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


@pytest.mark.parametrize("text", lines(FOR_SOMEBODY_ELSE))
def test_an_address_that_may_be_of_another_office_or_job_is_a_doubt(make_job, text: str) -> None:
    job = make_job(source="lever", title="Data Intern", location="Warsaw", description=text)
    assert application_address(job) is None


@pytest.mark.parametrize("text", lines(FOR_THIS_OPENING))
def test_words_about_this_opening_limit_nothing(make_job, text: str) -> None:
    job = make_job(source="lever", title="Data Intern", location="Warsaw", description=text)
    assert application_address(job) == JOBS


def test_a_long_line_is_a_text_and_no_heading(make_job) -> None:
    """As in real listings: this line is no title for what stands below it."""
    line = "For jobs located in the United States, the range of the salary is on our site: acme.com"
    text = f"{line}\nSend your CV to {JOBS}."
    assert application_address(make_job(source="lever", description=text)) == JOBS


def test_no_place_of_a_limit_hides_it(make_job) -> None:
    whom = ["the London office", "our Berlin team", "graduates", "other internships", "Germany"]
    asks = ["send your CV to JOBS", "email your resume to JOBS", "apply by email: JOBS"]
    places = [
        "For {}, {}.",
        "For {}: {}.",
        "For {}\n{}.",
        "If you are interested in {}, {}.",
        "Interested in {}? {}.",
        "{}: {}.",
        "For {} please {}.",
    ]
    places_after = ["{1} for {0}.", "{1} ({0}).", "{1}, but only for {0}.", "{1} - {0}"]
    for one in whom:
        for ask in asks:
            for place in places + places_after:
                text = place.format(one, ask.replace("JOBS", JOBS))
                assert application_address(make_job(source="lever", description=text)) is None, text


@pytest.mark.parametrize(
    ("mail", "listing", "is_right"),
    [
        ("london@acme.example", "We also have an office in London.", False),
        ("jobs.london@acme.example", "You work with our London team.", False),
        ("salesjobs@acme.example", "Acme also hires for its sales team.", False),
        ("krakow@acme.example", "Nasze biura: Warszawa i Kraków.", False),
        ("warsaw@acme.example", "Our offices are in Warsaw and London.", True),
        ("data@acme.example", "You work with data every day.", True),  # as in the title
        ("jobs@acme.example", "We have many jobs in London.", True),
        ("anna.nowak@acme.example", "Your contact is Anna Nowak.", True),
    ],
)
def test_a_mailbox_named_after_something_else_in_the_listing_is_a_doubt(
    make_job, mail: str, listing: str, is_right: bool
) -> None:
    text = f"{listing} Send your CV to {mail}."
    job = make_job(source="lever", title="Data Intern", location="Warsaw", description=text)
    assert application_address(job) == (mail if is_right else None)


def test_too_much_text_before_a_request_is_a_doubt(address) -> None:
    ask = f"send your CV to {JOBS}"
    assert address(f"{'Please ' * 30}, {ask}") == JOBS
    assert address(f"For the London office {'please ' * 100}, {ask}") is None


def test_two_addresses_are_a_doubt(address) -> None:
    text = f"Send your CV to {JOBS} or, for data roles, send your CV to data@acme.example"
    assert address(text) is None


@pytest.mark.parametrize(
    "text",
    [
        "Send your CV to JOBS.\nPlease do not write to JOBS.",
        "Send your CV to JOBS, but it will never be read.",
        "Wyślij CV na JOBS.\nNie pisz na JOBS.",
        "Apply only on our website.\nAlternatively, send your CV to JOBS.",
        "Aplikacje przyjmujemy wyłącznie przez formularz.\nMożesz też wysłać CV na JOBS.",
    ],
)
def test_instructions_that_exclude_each_other_are_a_doubt(address, text: str) -> None:
    assert address(text.replace("JOBS", JOBS)) is None


def test_an_unexplained_address_beside_the_right_one_is_a_doubt(address) -> None:
    assert address(f"Send your CV to {JOBS}, Anna Nowak anna@acme.example") is None
    assert address(f"Send your CV to {JOBS}. Anna Nowak: anna@acme.example") == JOBS


def test_one_address_for_applications_among_others(address) -> None:
    text = """Contact: hello@acme.example
Send your CV to jobs@acme.example, and questions to info@acme.example.
For an adjustment, write to access@acme.example. Administrator danych: iod@acme.example.
Press: press@acme.example"""
    assert address(text) == JOBS


@pytest.mark.parametrize(
    "mail",
    [
        "jobs@example.com",
        "acme@gmail.com",
        "jobs@acme-careers.example",
        "jobs@acme.evil.example",
        "jobs@acmee.example",
        "jobs@acme.example.evil.org",
        "jobs@notacme.example",
        # The first letter of the domain is a Cyrillic one.
        "jobs@\u0430cme.example",
        "\u0458obs@acme.example",
        "jobs@acme.example@evil.org",
    ],
)
def test_an_address_of_somebody_else_is_refused(address, mail: str) -> None:
    assert address(f"Send your CV to {mail}") is None


@pytest.mark.parametrize(
    ("company", "mail", "is_right"),
    [
        ("Acme Sp. z o.o.", "praca@acme.com.pl", True),
        ("Acme Robotics", "jobs@acmerobotics.example", True),
        ("Acme Robotics", "jobs@acme-robotics.example", True),
        ("Acme Robotics", "jobs@careers.acme.example", True),
        ("Acme Robotics", "jobs@robotics.example", False),
        ("Big Data Company", "jobs@big.example", False),
        ("Big Data Company", "jobs@bigdata.example", True),
        ("XY", "jobs@xy.example", True),
        ("", "jobs@acme.example", False),
        ("---", "jobs@acme.example", False),
    ],
)
def test_the_domain_has_to_be_the_companys(address, company, mail, is_right) -> None:
    assert address(f"Send your CV to {mail}", company) == (mail if is_right else None)


@pytest.mark.parametrize("source", ["adzuna", "alerts", "linkedin", "test", ""])
def test_only_the_companys_own_page_counts(address, source: str) -> None:
    """A search engine or an email can say anything about a company."""
    assert address(f"Send your CV to {JOBS}", source=source) is None


def test_every_source_of_a_company_counts(address) -> None:
    assert len(FIRST_PARTY) >= 8
    for source in FIRST_PARTY:
        assert address(f"Send your CV to {JOBS}", source=source) == JOBS
