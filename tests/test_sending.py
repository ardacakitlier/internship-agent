"""An application leaves at most once, also when the connection breaks at a bad moment.

The real smtplib talks to a scripted mail server through a pair of local sockets.
"""

import socket
import threading
from email.message import EmailMessage

import pytest

from internship_agent import mailer
from internship_agent.mailer import GmailMailer, MailError

HANG_UP, SILENCE = "hang up", "silence"
ANSWERS = {
    "CONNECT": "220 ready",
    "EHLO": "250-hello\r\n250 AUTH PLAIN",
    "AUTH": "235 accepted",
    "MAIL": "250 ok",
    "RCPT": "250 ok",
    "DATA": "354 go ahead",
    "TEXT": "250 queued",
    "RSET": "250 ok",
    "QUIT": "221 bye",
}


class MailServer:
    """One conversation. `texts` holds every email that arrived completely."""

    def __init__(self, **answers: str) -> None:
        self.texts: list[bytes] = []
        self._answers = ANSWERS | answers
        self.client, self._side = socket.socketpair()
        self._is_over = threading.Event()
        self._thread = threading.Thread(target=self._talk, daemon=True)
        self._thread.start()

    def _talk(self) -> None:
        with self._side, self._side.makefile("rwb") as line:
            try:
                goes_on = self._answer(line, "CONNECT")
                while goes_on and (command := line.readline()):
                    name = command.split()[0].decode().upper()
                    goes_on = self._answer(line, name)
                    if name == "DATA" and goes_on and self._answers["DATA"].startswith("354"):
                        self.texts.append(b"".join(iter(line.readline, b".\r\n")))
                        goes_on = self._answer(line, "TEXT")
            except OSError:
                pass  # The program closed the connection first.

    def _answer(self, line, name: str) -> bool:
        answer = self._answers[name]
        if answer == SILENCE:
            self._is_over.wait(5)
        if answer in {HANG_UP, SILENCE}:
            return False
        line.write(f"{answer}\r\n".encode())
        line.flush()
        return True

    def close(self) -> None:
        self._is_over.set()
        self.client.close()
        self._thread.join(5)


@pytest.fixture
def gmail(monkeypatch):
    """gmail(TEXT=HANG_UP) prepares the server for the next email."""
    servers: list[MailServer] = []

    def start(**answers: str) -> MailServer:
        server = MailServer(**answers)
        servers.append(server)

        def connect(connection, host, port, timeout):
            server.client.settimeout(0.3)
            return server.client

        monkeypatch.setattr("smtplib.SMTP_SSL._get_socket", connect)
        return server

    yield start
    for server in servers:
        server.close()


@pytest.fixture
def message() -> EmailMessage:
    email = EmailMessage()
    email["From"], email["To"] = "Alex Example <alex@example.com>", "jobs@example.com"
    email["Subject"] = "Internship"
    email.set_content("Hello")
    return email


SENDER = GmailMailer("alex@example.com", "app password")


def test_an_accepted_email_is_sent(gmail, message) -> None:
    server = gmail()
    assert SENDER.send(message) is None
    assert len(server.texts) == 1


@pytest.mark.parametrize("goodbye", [HANG_UP, SILENCE, "451 try later"])
def test_a_bad_goodbye_does_not_undo_an_accepted_email(gmail, message, goodbye: str) -> None:
    server = gmail(QUIT=goodbye)
    assert SENDER.send(message) is None
    assert len(server.texts) == 1


@pytest.mark.parametrize("answer", [HANG_UP, SILENCE])
def test_without_an_answer_nobody_knows_whether_it_was_sent(gmail, message, answer) -> None:
    server = gmail(TEXT=answer)
    with pytest.raises(mailer.DeliveryUnknown):
        SENDER.send(message)
    assert len(server.texts) == 1, "the text was out, so a second attempt could be a second email"


@pytest.mark.parametrize(
    ("answers", "problem"),
    [
        ({"CONNECT": HANG_UP}, "connection"),
        ({"CONNECT": SILENCE}, "connection"),
        ({"AUTH": "535 wrong password"}, "login"),
        ({"AUTH": HANG_UP}, "connection"),
        ({"MAIL": HANG_UP}, "connection"),
        ({"MAIL": "550 sender not allowed"}, "refused"),
        ({"RCPT": "550 no such user"}, "recipient"),
        ({"RCPT": SILENCE}, "connection"),
        ({"DATA": "451 try later"}, "refused"),
        ({"TEXT": "554 message rejected"}, "refused"),
    ],
)
def test_a_known_failure_is_safe_to_try_again(gmail, message, answers, problem) -> None:
    gmail(**answers)
    with pytest.raises(MailError) as error:
        SENDER.send(message)
    assert error.value.problem == problem
