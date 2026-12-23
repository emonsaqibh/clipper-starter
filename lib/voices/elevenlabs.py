"""The ElevenLabs voice. Paid, so film.py takes the price from the monthly budget first."""
import json, os, urllib.error, urllib.parse, urllib.request
import core
from core import Problem

NAME, PAID, EXT = "ElevenLabs (paid, natural)", True, "mp3"
API = os.environ.get("CLIPPER_VOICE_API", "https://api.elevenlabs.io")


def voice_id(lang: str) -> str:
    return core.setting("CLIPPER_VOICE_" + lang.upper())


def model() -> str:
    return core.setting("CLIPPER_VOICE_MODEL", "eleven_v4")


def problem(lang: str) -> str:
    """Why this voice cannot speak now, or ''."""
    if not voice_id(lang):
        return f"no {core.LANGS[lang]} voice is chosen (CLIPPER_VOICE_{lang.upper()} in clipper.env)"
    if not core.secret("voice"):
        return "the ElevenLabs key is not saved; run: bash scripts/secret.sh voice"
    if core.number("CLIPPER_VOICE_USD_PER_1000", 0.10) <= 0:
        return "CLIPPER_VOICE_USD_PER_1000 in clipper.env must be the real price, so the budget is right"
    return ""


def mark(lang: str) -> list:
    """What makes this voice sound the way it does. A change here means recording again."""
    return [voice_id(lang), model()]


def usd(letters: int) -> float:
    return letters / 1000 * core.number("CLIPPER_VOICE_USD_PER_1000", 0.10)


def speak(text: str, lang: str, out) -> None:
    url = f"{API}/v1/text-to-speech/{urllib.parse.quote(voice_id(lang), safe='')}?output_format=mp3_44100_128"
    body = {"text": text, "model_id": model(), "language_code": lang}
    req = urllib.request.Request(url, data=json.dumps(body, ensure_ascii=False).encode(),
                                 headers={"xi-api-key": core.secret("voice"), "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=180) as r:
            out.write_bytes(r.read())
    except urllib.error.HTTPError as e:
        try:
            why = json.load(e).get("detail")
            why = why.get("message") if isinstance(why, dict) else why
        except Exception:
            why = ""
        raise Problem(f"ElevenLabs refused the voice (HTTP {e.code}){': ' + str(why)[:200] if why else ''}") from None
    except Exception as e:
        raise Problem(f"cannot reach ElevenLabs ({type(e).__name__})") from None
