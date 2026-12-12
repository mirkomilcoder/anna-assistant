"""supervisor: yiqilgan fon sikli o'zi qayta ishga tushadi, normal tugagani — yo'q."""
import asyncio

import pytest

import supervisor
from conftest import run


@pytest.fixture(autouse=True)
def fresh(monkeypatch):
    alerts = []

    async def alert(text):
        alerts.append(text)

    monkeypatch.setattr(supervisor, "alert", alert)
    monkeypatch.setattr(supervisor, "TASKS", {})
    return alerts


def test_crashed_loop_restarts_with_backoff(fresh, fast_sleep):
    calls = []

    async def loop():
        calls.append(1)
        if len(calls) < 4:
            raise RuntimeError("tasodifiy xato")
        await asyncio.Event().wait()      # 4-urinishda ishlab ketdi

    async def scenario():
        task = asyncio.create_task(supervisor.supervise("Sinov", loop))
        for _ in range(50):
            await asyncio.sleep(0)
        assert len(calls) == 4 and not task.done()
        info = supervisor.TASKS["Sinov"]
        assert info["state"] == "ishlayapti" and info["restarts"] == 3 and info["error"] == "RuntimeError"
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    run(scenario())
    assert len(fresh) == 1 and "qayta ishga tushadi" in fresh[0]   # har yiqilishda emas — bitta xabar
    assert "3 marta qayta ishga tushgan" in supervisor.describe()


def test_finished_loop_is_not_restarted(fresh):
    calls = []

    async def loop():
        calls.append(1)

    run(supervisor.supervise("Tugaydigan", loop))
    assert calls == [1] and supervisor.TASKS["Tugaydigan"]["state"] == "tugadi"
    assert fresh == ["⚠️ Tugaydigan to'xtadi. Logni tekshiring."]


def test_no_restart_when_disabled(fresh):
    calls = []

    async def loop():
        calls.append(1)
        raise ValueError

    run(supervisor.supervise("Bir martalik", loop, restart=False))
    assert calls == [1] and "ValueError" in fresh[0]


def test_supervise_once_reports_error(fresh):
    async def boom():
        raise KeyError

    run(supervisor.supervise_once("2-akkaunt", boom()))
    assert fresh and "KeyError" in fresh[0]


def test_describe_lists_only_problems(fresh):
    supervisor._mark("A", "ishlayapti")
    supervisor._mark("B", "xato", "OSError")
    text = supervisor.describe()
    assert "1/2 muammosiz" in text and "B: xato" in text and "A:" not in text
