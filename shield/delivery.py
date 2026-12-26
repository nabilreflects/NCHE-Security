"""Delivery boundary. Only synthetic test code should inspect the mock inbox."""
import asyncio
import os
import smtplib
import ssl
from email.message import EmailMessage
from typing import Protocol


class Provider(Protocol):
    async def send(self,address: str,body: str) -> None: ...


class Mock:
    def __init__(self) -> None:
        self.inbox: list[tuple[str,str]]=[]

    async def send(self,address: str,body: str) -> None:
        self.inbox.append((address,body))
        del self.inbox[:-50]


class Email:
    def deliver(self,address: str,body: str) -> None:
        mail=EmailMessage()
        mail["Subject"]="NCHE Security | Contact request"
        mail["From"]=os.environ["SMTP_FROM"]
        mail["To"]=address
        mail.set_content(body)
        with smtplib.SMTP_SSL(os.environ["SMTP_HOST"],int(os.getenv("SMTP_PORT","465")),
                              context=ssl.create_default_context(),timeout=6) as server:
            server.login(os.environ["SMTP_USER"],os.environ["SMTP_PASSWORD"])
            server.send_message(mail)

    async def send(self,address: str,body: str) -> None:
        await asyncio.to_thread(self.deliver,address,body)


class SMS:
    async def send(self,address: str,body: str) -> None:
        raise NotImplementedError("Registered SMS transport required")
