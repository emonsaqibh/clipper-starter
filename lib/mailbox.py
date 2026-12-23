"""Clipper's own mailbox (IMAP and SMTP). It opens mail from the team only and writes to the team only."""
import email, email.policy, html, imaplib, mimetypes, pathlib, re, smtplib, time
from datetime import timedelta
from email.message import EmailMessage
from email.utils import formataddr, formatdate, make_msgid, parseaddr, parsedate_to_datetime
import core
from core import Problem

MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def team() -> set:
    return {x.lower() for x in core.items("CLIPPER_TEAM_EMAILS")}


def account() -> tuple:
    addr, pw = core.setting("CLIPPER_EMAIL_ADDRESS").lower(), core.secret("mailbox")
    if not addr:
        raise Problem("CLIPPER_EMAIL_ADDRESS is empty in clipper.env")
    if not pw:
        raise Problem("the mailbox password is not saved; run: bash scripts/secret.sh mailbox")
    return addr, pw


def host(kind: str) -> str:
    h = core.setting(f"CLIPPER_{kind}_HOST")
    if not h:
        raise Problem(f"CLIPPER_{kind}_HOST is empty in clipper.env")
    return h


def inbox():
    addr, pw = account()
    try:
        box = imaplib.IMAP4_SSL(host("IMAP"), 993, timeout=30)
    except Problem:
        raise
    except Exception as e:
        raise Problem(f"cannot reach the mailbox ({type(e).__name__})") from None
    try:
        box.login(addr, pw)
    except imaplib.IMAP4.error:
        raise Problem("the mailbox refused the password; run: bash scripts/secret.sh mailbox") from None
    box.select("INBOX", readonly=True)
    return box


def _bytes(data) -> bytes:
    return b"".join(p[1] for p in data or [] if isinstance(p, tuple))


def unread(days: int = 5) -> list:
    """New mail from the team. For anything else only the sender line is looked at."""
    done, people, out = core.load("mail_done.json"), team(), []
    if not people:
        raise Problem("CLIPPER_TEAM_EMAILS is empty in clipper.env")
    box = inbox()
    try:
        day = core.now() - timedelta(days=days)
        valid = ((box.response("UIDVALIDITY")[1] or [b"0"])[0] or b"0").decode()
        _, hits = box.uid("SEARCH", None, "SINCE", f"{day.day:02d}-{MONTHS[day.month - 1]}-{day.year}")
        for uid in reversed((hits[0] or b"").decode().split()[-200:]):
            mid = f"{valid}:{uid}"
            if mid in done:
                continue
            _, head = box.uid("FETCH", uid, "(BODY.PEEK[HEADER.FIELDS (FROM)])")
            if parseaddr(_bytes(head).decode("utf-8", "replace").partition(":")[2].strip())[1].lower() not in people:
                continue
            _, raw = box.uid("FETCH", uid, "(BODY.PEEK[])")
            m = email.message_from_bytes(_bytes(raw), policy=email.policy.default)
            part = m.get_body(preferencelist=("plain", "html"))
            text = part.get_content() if part else ""
            if part and part.get_content_type() == "text/html":
                text = html.unescape(re.sub(r"<[^>]+>", " ", text))
            try:
                when = core.nice(parsedate_to_datetime(str(m["Date"])))
            except Exception:
                when = ""
            out.append({"id": mid, "from": parseaddr(str(m["From"]))[1].lower(), "subject": str(m["Subject"] or ""), "received": when,
                        "body": re.sub(r"\n{3,}", "\n\n", text).strip()[:8000]})
            if len(out) >= 20:
                break
    finally:
        try:
            box.logout()
        except Exception:
            pass
    return out


def files(paths: list) -> list:
    out = []
    for p in paths or []:
        f = (core.ROOT / p).resolve()
        if (core.OUT / "reports").resolve() not in f.parents or not f.is_file():
            raise Problem(f"only files in out/reports can be attached, not {p}")
        out.append(f)
    if sum(f.stat().st_size for f in out) > 15 * 1024 * 1024:
        raise Problem("the files are larger than 15 MB together")
    return out


def send(to: list, subject: str, body: str, attach: list = None) -> dict:
    to = [a.strip().lower() for a in to if a.strip()]
    out = [a for a in to if a not in team()]
    if not to or out:
        raise Problem(f"Clipper writes only to its team (CLIPPER_TEAM_EMAILS), not to {', '.join(out) or 'nobody'}")
    if not subject.strip() or not body.strip():
        raise Problem("subject and body are needed")
    extra = files(attach)
    if core.dry():
        core.note_dry("email", {"to": to, "subject": subject, "body": body, "files": [f.name for f in extra]})
        return {"dry_run": True}
    if core.paused():
        raise Problem("Clipper is paused (PAUSED file exists)")
    addr, pw = account()
    m = EmailMessage()
    m["From"], m["To"], m["Subject"] = formataddr(("Clipper", addr)), ", ".join(to), re.sub(r"[\r\n]+", " ", subject)
    m["Date"], m["Message-ID"] = formatdate(localtime=True), make_msgid(domain=addr.split("@")[-1])
    m.set_content(body.strip() + "\n\nClipper")
    for f in extra:
        kind = (mimetypes.guess_type(f.name)[0] or "application/octet-stream").split("/", 1)
        m.add_attachment(f.read_bytes(), maintype=kind[0], subtype=kind[1], filename=f.name)
    try:
        with smtplib.SMTP_SSL(host("SMTP"), 465, timeout=60) as s:
            s.login(addr, pw)
            s.send_message(m)
    except Problem:
        raise
    except smtplib.SMTPAuthenticationError:
        raise Problem("the mailbox refused the password; run: bash scripts/secret.sh mailbox") from None
    except Exception as e:
        raise Problem(f"the email was not sent ({type(e).__name__})") from None
    return {"sent": True, "to": to}
