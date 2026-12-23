"""This Mac's own voice. Free. Drafts always use it; as the final voice it is a choice in /studio.

To add another voice, copy this file, rename it and fill in the same six things: NAME (shown in Telegram), PAID,
EXT (the kind of file it writes), problem, mark, usd and speak. Keep its key in the Keychain (core.secret).
"""
import pathlib, re, tempfile
import core
from core import Problem

NAME, PAID, EXT = "Mac voice (free)", False, "wav"
VOICES = {"bn": ("Piya",), "en": ("Samantha", "Aman", "Fred")}


def problem(lang: str) -> str:
    return ""


def mark(lang: str) -> list:
    return [""]


def usd(letters: int) -> float:
    return 0.0


def speak(text: str, lang: str, out) -> None:
    import film
    have = film.run(["/usr/bin/say", "-v", "?"])
    name = next((v for v in VOICES[lang] if re.search(rf"^{v}\s", have, re.M)), None)
    if not name:
        raise Problem(f"this Mac has no {core.LANGS[lang]} voice; add one in System Settings, Accessibility, Spoken Content")
    with tempfile.TemporaryDirectory() as t:
        words, raw = pathlib.Path(t) / "words.txt", pathlib.Path(t) / "voice.aiff"
        words.write_text(text, encoding="utf-8")
        film.run(["/usr/bin/say", "-v", name, "-f", words, "-o", raw], 120)
        if film.probe(raw)["seconds"] < 0.2:
            raise Problem(f"the Mac voice {name} recorded nothing")
        film.ffmpeg("-i", raw, "-ar", "48000", "-ac", "1", out)
