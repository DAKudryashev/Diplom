#!/usr/bin/env python3
"""
Нагрузочный тест: N устройств одновременно проходят цикл DDI с замером времени ответа.

Подготовка (сервер должен быть запущен):
  python tests/scripts/load_test.py prepare --count 20

Прогон:
  python tests/scripts/load_test.py run --count 20

Результаты: tests/load_test/results_<timestamp>.json
Состояние:   tests/load_test/state.json
"""
from __future__ import annotations

import argparse
import asyncio
import io
import json
import secrets
import statistics
import sys
import time
import zipfile
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path

try:
    import httpx
except ImportError:
    print("Установите httpx: pip install httpx")
    sys.exit(1)

ROOT = Path(__file__).resolve().parents[2]
TESTS_DIR = ROOT / "tests"
STATE_PATH = TESTS_DIR / "load_test" / "state.json"
RESULTS_DIR = TESTS_DIR / "load_test"

DEFAULT_OTA_BASE = "http://127.0.0.1:8000"
DEFAULT_MANAGEMENT = f"{DEFAULT_OTA_BASE}/management/v1"
DEFAULT_USER = "admin"
DEFAULT_PASSWORD = "admin"
DEVICE_PREFIX = "load-device"


@dataclass
class RequestMetric:
    controller_id: str
    endpoint: str
    method: str
    status_code: int
    duration_ms: float


@dataclass
class DeviceState:
    controller_id: str
    token: str


def login_sync(client: httpx.Client, base: str, user: str, password: str) -> str:
    r = client.post(f"{base}/auth/login", json={"username": user, "password": password})
    if r.status_code == 401:
        print(f"Нет входа. Создайте пользователя:\n  python tests/create_user.py {user} {password} write")
        sys.exit(1)
    r.raise_for_status()
    return r.json()["access_token"]


def prepare_devices(
    count: int,
    ota_base: str,
    management_base: str,
    username: str,
    password: str,
    device_prefix: str,
) -> None:
    ota_base = ota_base.rstrip("/")
    demo_version = f"load-{int(time.time())}"
    devices: list[DeviceState] = []

    with httpx.Client(timeout=120) as client:
        httpx.get(f"{ota_base}/", timeout=5).raise_for_status()
        token = login_sync(client, management_base, username, password)
        headers = {"Authorization": f"Bearer {token}"}

        sm = client.post(
            f"{management_base}/software_modules",
            headers=headers,
            json={
                "name": "load-firmware",
                "version": demo_version,
                "description": "Load test firmware",
            },
        )
        sm.raise_for_status()
        software_id = sm.json()["id"]

        firmware = f"LOAD_TEST_FIRMWARE_{demo_version}\n".encode()
        client.post(
            f"{management_base}/software_modules/{software_id}/artifacts",
            headers=headers,
            files={"file": ("firmware.bin", io.BytesIO(firmware), "application/octet-stream")},
        ).raise_for_status()

        ds = client.post(
            f"{management_base}/distribution_sets",
            headers=headers,
            json={
                "name": "load-ds",
                "version": demo_version,
                "description": "Load test DS",
            },
        )
        ds.raise_for_status()
        distribution_id = ds.json()["id"]

        client.put(
            f"{management_base}/distribution_sets/{distribution_id}/assigned_software_modules",
            headers=headers,
            json={"software_module_id": software_id},
        ).raise_for_status()

        for i in range(1, count + 1):
            controller_id = f"{device_prefix}-{i:02d}"
            device_token = secrets.token_urlsafe(32)

            existing = client.get(
                f"{management_base}/targets/{controller_id}",
                headers=headers,
            )

            if existing.status_code == 200:
                regen = client.post(
                    f"{management_base}/targets/{controller_id}/regenerate_token",
                    headers=headers,
                )
                regen.raise_for_status()
                device_token = regen.json()["security_token"]
            elif existing.status_code == 404:
                created = client.post(
                    f"{management_base}/targets",
                    headers=headers,
                    json={
                        "controller_id": controller_id,
                        "name": f"Load test device {i}",
                        "security_token": device_token,
                    },
                )
                if created.status_code == 409:
                    # controller_id занят (часто: soft-delete в UI — GET даёт 404, CREATE — 409)
                    regen = client.post(
                        f"{management_base}/targets/{controller_id}/regenerate_token",
                        headers=headers,
                    )
                    if regen.status_code == 404:
                        print(
                            f"\nОшибка: {controller_id} есть в БД, но помечен удалённым.\n"
                            "Варианты:\n"
                            "  1) Удалить строку в PostgreSQL (targets) или восстановить deleted=false\n"
                            f"  2) Запустить с другим префиксом: --device-prefix load-dev2\n"
                        )
                        sys.exit(1)
                    regen.raise_for_status()
                    device_token = regen.json()["security_token"]
                else:
                    created.raise_for_status()
                    device_token = created.json()["security_token"]
            else:
                existing.raise_for_status()

            client.patch(
                f"{management_base}/targets/{controller_id}/auto_confirm",
                headers=headers,
                json={"auto_confirm": True},
            ).raise_for_status()

            if existing.status_code == 200 and existing.json().get("assigned_distribution_set_id"):
                client.delete(
                    f"{management_base}/targets/{controller_id}/assigned_distribution_set",
                    headers=headers,
                ).raise_for_status()

            client.put(
                f"{management_base}/targets/{controller_id}/assigned_distribution_set",
                headers=headers,
                json={"distribution_id": distribution_id},
            ).raise_for_status()

            devices.append(DeviceState(controller_id=controller_id, token=device_token))
            print(f"  OK {controller_id}")

    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    STATE_PATH.write_text(
        json.dumps(
            {
                "ota_base_url": ota_base,
                "management_base": management_base,
                "distribution_id": distribution_id,
                "demo_version": demo_version,
                "devices": [asdict(d) for d in devices],
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    print(f"\nПодготовлено {count} устройств. DS version={demo_version}")
    print(f"Состояние: {STATE_PATH}")
    print("Запуск: python tests/scripts/load_test.py run")


def load_state(count: int | None) -> tuple[str, list[DeviceState]]:
    if not STATE_PATH.exists():
        print(f"Нет {STATE_PATH}. Сначала: python tests/scripts/load_test.py prepare")
        sys.exit(1)
    data = json.loads(STATE_PATH.read_text(encoding="utf-8"))
    devices = [DeviceState(**d) for d in data["devices"]]
    if count is not None:
        devices = devices[:count]
    return data["ota_base_url"].rstrip("/"), devices


def extract_firmware(raw: bytes, filename: str, content_type: str) -> bytes:
    if raw[:2] == b"PK" or "zip" in content_type.lower():
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            return archive.read(filename)
    return raw


def percentile(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    k = (len(ordered) - 1) * p / 100
    f = int(k)
    c = min(f + 1, len(ordered) - 1)
    if f == c:
        return ordered[f]
    return ordered[f] + (ordered[c] - ordered[f]) * (k - f)


def summarize(metrics: list[RequestMetric], label: str) -> dict | None:
    subset = [m.duration_ms for m in metrics if m.endpoint == label]
    if not subset:
        return None
    return {
        "endpoint": label,
        "count": len(subset),
        "min_ms": round(min(subset), 2),
        "avg_ms": round(statistics.mean(subset), 2),
        "median_ms": round(statistics.median(subset), 2),
        "p95_ms": round(percentile(subset, 95), 2),
        "max_ms": round(max(subset), 2),
    }


async def run_device_cycle(
    ota_base: str,
    device: DeviceState,
    metrics: list[RequestMetric],
    lock: asyncio.Lock,
) -> tuple[str, float | None, str | None]:
    """Один полный цикл обновления. Возвращает (controller_id, cycle_ms, error)."""
    controller_base = f"{ota_base}/ddi/v1/controller/{device.controller_id}"
    headers = {"Authorization": f"Bearer {device.token}"}
    cycle_start = time.perf_counter()
    error: str | None = None

    async def record(endpoint: str, method: str, status: int, duration_ms: float) -> None:
        async with lock:
            metrics.append(
                RequestMetric(
                    controller_id=device.controller_id,
                    endpoint=endpoint,
                    method=method,
                    status_code=status,
                    duration_ms=duration_ms,
                )
            )

    async with httpx.AsyncClient(timeout=120) as client:
        try:
            t0 = time.perf_counter()
            poll = await client.get(controller_base, headers=headers)
            await record("ddi.GET /controller/{id}", "GET", poll.status_code, (time.perf_counter() - t0) * 1000)

            if poll.status_code == 204:
                return device.controller_id, None, "нет action (204) — запустите prepare"

            poll.raise_for_status()
            action = poll.json()
            action_id = action["action_id"]
            deployment = action["deployment"]

            if action["status"] == "waiting_for_confirmation":
                t0 = time.perf_counter()
                conf = await client.post(
                    f"{controller_base}/confirmation_base/{action_id}/feedback",
                    headers=headers,
                    json={"confirmation": "confirmed"},
                )
                await record(
                    "ddi.POST /confirmation_base/{id}/feedback",
                    "POST",
                    conf.status_code,
                    (time.perf_counter() - t0) * 1000,
                )
                conf.raise_for_status()
                t0 = time.perf_counter()
                detail = await client.get(
                    f"{controller_base}/deployment_base/{action_id}",
                    headers=headers,
                )
                await record(
                    "ddi.GET /deployment_base/{id}",
                    "GET",
                    detail.status_code,
                    (time.perf_counter() - t0) * 1000,
                )
                detail.raise_for_status()
                action = detail.json()
                deployment = action["deployment"]

            for module in deployment.get("software_modules", []):
                for artifact in module.get("artifacts", []):
                    url = artifact["download_url"]
                    if not url.startswith("http"):
                        url = f"{ota_base}{url}"
                    t0 = time.perf_counter()
                    dl = await client.get(url, headers=headers, follow_redirects=True)
                    await record(
                        "ddi.GET /software_modules/{sm}/artifacts/{id}",
                        "GET",
                        dl.status_code,
                        (time.perf_counter() - t0) * 1000,
                    )
                    dl.raise_for_status()
                    extract_firmware(
                        dl.content,
                        artifact["filename"],
                        dl.headers.get("content-type", ""),
                    )

            for fb_status in ("running", "finished"):
                t0 = time.perf_counter()
                fb = await client.post(
                    f"{controller_base}/deployment_base/{action_id}/feedback",
                    headers=headers,
                    json={"status": fb_status, "progress": 100 if fb_status == "finished" else 50},
                )
                await record(
                    f"ddi.POST /deployment_base/{{id}}/feedback [{fb_status}]",
                    "POST",
                    fb.status_code,
                    (time.perf_counter() - t0) * 1000,
                )
                fb.raise_for_status()

        except Exception as exc:
            error = str(exc)

    cycle_ms = (time.perf_counter() - cycle_start) * 1000
    return device.controller_id, cycle_ms, error


async def run_load_test(count: int, ota_base: str | None) -> None:
    base_from_state, devices = load_state(count)
    ota_base = (ota_base or base_from_state).rstrip("/")

    print(f"Нагрузочный тест: {len(devices)} устройств параллельно")
    print(f"OTA: {ota_base}\n")

    metrics: list[RequestMetric] = []
    lock = asyncio.Lock()
    wall_start = time.perf_counter()

    results = await asyncio.gather(
        *[run_device_cycle(ota_base, d, metrics, lock) for d in devices],
        return_exceptions=True,
    )

    wall_ms = (time.perf_counter() - wall_start) * 1000

    endpoint_labels = sorted({m.endpoint for m in metrics})
    summaries = [summarize(metrics, label) for label in endpoint_labels]
    summaries = [s for s in summaries if s]

    cycles_ok = 0
    cycles_fail = 0
    cycle_times: list[float] = []

    print("=== Устройства ===")
    for item in results:
        if isinstance(item, Exception):
            print(f"  FAIL ? — {item}")
            cycles_fail += 1
            continue
        cid, cycle_ms, err = item
        if err:
            print(f"  FAIL {cid} — {err}")
            cycles_fail += 1
        else:
            print(f"  OK   {cid} — полный цикл {cycle_ms:.0f} ms")
            cycles_ok += 1
            cycle_times.append(cycle_ms)

    print("\n=== Время ответа сервера по эндпоинтам (все запросы) ===")
    print(f"{'Эндпоинт':<48} {'n':>4} {'avg':>8} {'med':>8} {'p95':>8} {'max':>8}")
    for s in summaries:
        print(
            f"{s['endpoint']:<48} {s['count']:>4} "
            f"{s['avg_ms']:>7.0f}ms {s['median_ms']:>7.0f}ms "
            f"{s['p95_ms']:>7.0f}ms {s['max_ms']:>7.0f}ms"
        )

    if cycle_times:
        print("\n=== Полный цикл DDI на устройство ===")
        print(f"  Успешно: {cycles_ok}/{len(devices)}")
        print(f"  Среднее: {statistics.mean(cycle_times):.0f} ms")
        print(f"  p95:     {percentile(cycle_times, 95):.0f} ms")
        print(f"  Макс:    {max(cycle_times):.0f} ms")

    print(f"\n  Общее wall-clock (параллельно): {wall_ms:.0f} ms")

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    out_path = RESULTS_DIR / f"results_{stamp}.json"
    out_path.write_text(
        json.dumps(
            {
                "timestamp": stamp,
                "device_count": len(devices),
                "wall_clock_ms": round(wall_ms, 2),
                "cycles_ok": cycles_ok,
                "cycles_fail": cycles_fail,
                "endpoint_summaries": summaries,
                "cycle_times_ms": [round(x, 2) for x in cycle_times],
                "requests": [asdict(m) for m in metrics],
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    print(f"  Детали: {out_path}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Нагрузочный тест DDI (N устройств)")
    sub = parser.add_subparsers(dest="command", required=True)

    p_prepare = sub.add_parser("prepare", help="Создать N устройств и назначить DS")
    p_prepare.add_argument("--count", type=int, default=20)
    p_prepare.add_argument("--ota-base", default=DEFAULT_OTA_BASE)
    p_prepare.add_argument("--user", default=DEFAULT_USER)
    p_prepare.add_argument("--password", default=DEFAULT_PASSWORD)
    p_prepare.add_argument(
        "--device-prefix",
        default=DEVICE_PREFIX,
        help="Префикс controller_id (load-device-01, ...). Смените, если старые заняты в БД.",
    )

    p_run = sub.add_parser("run", help="Параллельный прогон DDI")
    p_run.add_argument("--count", type=int, default=None, help="Меньше, чем в state (по умолчанию все)")
    p_run.add_argument("--ota-base", default=None, help="Переопределить URL (иначе из state.json)")

    args = parser.parse_args()

    if args.command == "prepare":
        mgmt = f"{args.ota_base.rstrip('/')}/management/v1"
        prepare_devices(
            args.count,
            args.ota_base.rstrip("/"),
            mgmt,
            args.user,
            args.password,
            args.device_prefix.strip(),
        )
    elif args.command == "run":
        asyncio.run(run_load_test(args.count, args.ota_base))


if __name__ == "__main__":
    main()