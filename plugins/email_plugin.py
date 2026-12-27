"""Reads new e-mails (IMAP) and sends e-mails (SMTP), always encrypted."""

import email
import email.policy
import imaplib
import re
import smtplib
import ssl
from email.message import EmailMessage

from modules.plugin_manager import Param, PluginBase, Tool, ToolError

ADDRESS = re.compile(r"[^@\s,;<>]{1,64}@[^@\s,;<>]{1,255}")


class EmailPlugin(PluginBase):
    name = "E-mail"
    version = "2.0.0"
    description = "Shows new e-mails and sends e-mails"

    def initialize(self) -> bool:
        missing = [k for k in ("address", "password", "imap_host", "smtp_host") if not self.config.get(k)]
        if missing:
            self.reason = "Missing in the settings: " + ", ".join(f"plugins.email.{k}" for k in missing)
        return not missing

    def tools(self):
        return [
            Tool("read_new_emails", "Shows sender, subject and beginning of unread e-mails", self.read,
                 {"limit": Param("1 to 20", "integer", False)}),
            Tool("send_email", "Sends an e-mail", self.send,
                 {"to": Param("one address"), "subject": Param("subject"), "body": Param("text")}, confirm=True,
                 summary=lambda a: f"Send this e-mail to {a['to']}?\n\n{a['subject']}\n\n{a['body']}"),
        ]

    def read(self, limit: int = 5) -> str:
        limit = max(1, min(limit, 20))
        try:
            with imaplib.IMAP4_SSL(self.config["imap_host"], int(self.config.get("imap_port", 993)),
                                   ssl_context=ssl.create_default_context(), timeout=20) as box:
                box.login(self.config["address"], self.config["password"])
                box.select("INBOX", readonly=True)  # reading must not mark them as read
                numbers = box.search(None, "UNSEEN")[1][0].split()
                lines = []
                for number in reversed(numbers[-limit:]):
                    data = box.fetch(number, "(BODY.PEEK[]<0.60000>)")[1]
                    lines.append(self._summary(data[0][1]))
        except (imaplib.IMAP4.error, OSError) as e:
            raise ToolError(f"The mailbox cannot be read: {e}") from None
        return f"{len(numbers)} unread" + "".join(f"\n\n{line}" for line in lines)

    @staticmethod
    def _summary(raw: bytes) -> str:
        message = email.message_from_bytes(raw, policy=email.policy.default)
        part = message.get_body(preferencelist=("plain",))
        try:
            text = " ".join(part.get_content().split())[:300] if part else ""
        except (LookupError, ValueError):
            text = ""
        return f"From: {message['from']}\nSubject: {message['subject']}\n{text}"

    def send(self, to: str, subject: str, body: str) -> str:
        if not ADDRESS.fullmatch(to):
            raise ToolError("One correct address is needed")
        message = EmailMessage()
        message["From"], message["To"], message["Subject"] = self.config["address"], to, " ".join(subject.split())
        message.set_content(body)
        port = int(self.config.get("smtp_port", 465))
        context = ssl.create_default_context()
        try:
            if port == 465:
                server = smtplib.SMTP_SSL(self.config["smtp_host"], port, timeout=20, context=context)
            else:
                server = smtplib.SMTP(self.config["smtp_host"], port, timeout=20)
            with server:
                if port != 465:
                    server.starttls(context=context)
                server.login(self.config["address"], self.config["password"])
                server.send_message(message)
        except (smtplib.SMTPException, OSError) as e:
            raise ToolError(f"The e-mail was not sent: {e}") from None
        return f"Sent the e-mail to {to}"
