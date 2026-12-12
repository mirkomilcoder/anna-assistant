"""Fon vazifalari nazorati: har bir sikl (baza, online, Instagram ...) alohida ishlaydi.

- Sikl kutilmagan xato bilan yiqilsa — logga yoziladi, egasi ogohlantiriladi va sikl o'zi QAYTA ishga tushadi
  (30 s, 60 s, 2 daq ... 10 daqiqagacha kutib). Oldin bitta xato sikl qayta ishga tushirilguncha o'lik qolardi.
- Sikl o'zi normal tugasa (masalan, funksiya o'chiq) — qayta ishga tushirilmaydi.
- /health holatni ko'rsatadi: qaysi vazifa ishlayapti, necha marta qayta ishga tushdi, oxirgi xato.
"""
import asyncio
import logging
import time
from collections.abc import Awaitable, Callable

log = logging.getLogger("main")

RESTART_MIN = 30          # birinchi qayta ishga tushirishdan oldin kutish (soniya)
RESTART_MAX = 600         # kutish shundan oshmaydi
HEALTHY_AFTER = 3600      # sikl shuncha vaqt yiqilmay ishlasa — kutish qaytadan 30 s dan boshlanadi


async def _no_alert(text: str) -> None:
    log.warning("%s", text)


alert: Callable[[str], Awaitable[None]] = _no_alert   # main.py nazorat botining alert'ini qo'yadi
TASKS: dict[str, dict] = {}   # nom -> {"state", "restarts", "error", "since"}


def _mark(name: str, state: str, error: str = "") -> dict:
    info = TASKS.setdefault(name, {"restarts": 0, "error": ""})
    info.update(state=state, since=time.time())
    if error:
        info["error"] = error
    return info


async def _safe_alert(text: str) -> None:
    try:
        await alert(text)
    except Exception:
        log.warning("Ogohlantirish yuborilmadi: %s", text)


async def supervise(name: str, make: Callable[[], Awaitable], *, restart: bool = True) -> None:
    """Uzoq ishlaydigan sikl. make — har safar yangi korutina qaytaradigan funksiya (qayta ishga tushirish uchun)."""
    log.info("▶️ %s", name)   # bot jim qolsa, logdan qaysi qismlar ishga tushganini ko'rish uchun
    delay = RESTART_MIN
    while True:
        started = time.time()
        _mark(name, "ishlayapti")
        try:
            await make()
        except asyncio.CancelledError:
            _mark(name, "to'xtatildi")
            raise
        except Exception as e:
            error = type(e).__name__
            log.exception("%s vazifasi xato bilan to'xtadi", name)
        else:
            _mark(name, "tugadi")
            log.warning("%s vazifasi tugadi", name)
            await _safe_alert(f"⚠️ {name} to'xtadi. Logni tekshiring.")
            return
        info = _mark(name, "xato", error)
        if not restart:
            await _safe_alert(f"💥 {name} xato bilan to'xtadi: {error}. Qolgan qismlar ishlashda davom etyapti.")
            return
        if time.time() - started >= HEALTHY_AFTER:
            delay = RESTART_MIN
        info["restarts"] += 1
        # birinchi yiqilishda va har 10 daqiqalik kutishga yetganda xabar — har 30 soniyada emas
        if delay in (RESTART_MIN, RESTART_MAX):
            await _safe_alert(f"💥 {name} xato bilan to'xtadi: {error}. {delay // 60 or delay} "
                              f"{'daqiqadan' if delay >= 60 else 'soniyadan'} keyin o'zi qayta ishga tushadi "
                              f"({info['restarts']}-marta). Qolgan qismlar ishlashda davom etyapti.")
        _mark(name, f"{delay} s dan keyin qayta ishga tushadi", error)
        await asyncio.sleep(delay)
        delay = min(delay * 2, RESTART_MAX)


async def supervise_once(name: str, coro: Awaitable) -> None:
    """Bir martalik fon vazifasi: tugashi normal; xato bo'lsa — logga, qolganlar ishlashda davom etadi."""
    try:
        await coro
    except asyncio.CancelledError:
        raise
    except Exception as e:
        log.exception("%s bo'lmadi", name)
        await _safe_alert(f"⚠️ {name} bo'lmadi: {type(e).__name__}. Asosiy akkaunt ishlayapti.")


def describe() -> str:
    """/health uchun: muammoli vazifalar batafsil, qolganlari bitta qatorda."""
    if not TASKS:
        return ""
    ok = [n for n, i in TASKS.items() if i["state"] == "ishlayapti" and not i["restarts"]]
    lines = [f"⚙️ Fon vazifalari: {len(ok)}/{len(TASKS)} muammosiz ishlayapti"]
    for name, info in TASKS.items():
        if name in ok:
            continue
        extra = f", {info['restarts']} marta qayta ishga tushgan" if info["restarts"] else ""
        err = f", oxirgi xato: {info['error']}" if info["error"] else ""
        lines.append(f"  • {name}: {info['state']}{extra}{err}")
    return "\n".join(lines)
