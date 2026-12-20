#!/usr/bin/env python3
"""
Подготовка демо для теста «устройство в контейнере»:
  - пользователь (если нужно) не создаётся — используйте tests/create_user.py
  - target + auto_confirm
  - software module + artifact
  - distribution set + назначение на target
  - файл tests/device/.env для docker compose

Запуск из корня проекта:
  python tests/scripts/prepare_demo.py
"""
from __future__ import annotations

import io
import secrets
import sys
import time
from pathlib import Path

try:
    import httpx
except ImportError:
    print("Нужен пакет httpx: pip install httpx")
    sys.exit(1)

ROOT = Path(__file__).resolve().parents[2]
DEVICE_ENV = ROOT / "tests" / "device" / ".env"

MANAGEMENT_BASE = "http://127.0.0.1:8000/management/v1"
CONTROLLER_ID = "demo-device-01"
TARGET_NAME = "Demo device (container)"
USERNAME = "admin"
PASSWORD = "admin"


def login(client: httpx.Client) -> str:
    response = client.post(
        f"{MANAGEMENT_BASE}/auth/login",
        json={"username": USERNAME, "password": PASSWORD},
    )
    if response.status_code == 401:
        print(
            "Не удалось войти. Создайте пользователя:\n"
            f"  python tests/create_user.py {USERNAME} {PASSWORD} write"
        )
        sys.exit(1)
    response.raise_for_status()
    return response.json()["access_token"]


def main() -> None:
    device_token = secrets.token_urlsafe(32)
    headers: dict[str, str] = {}
    demo_version = f"demo-{int(time.time())}"

    with httpx.Client(timeout=120) as client:
        # health
        try:
            httpx.get("http://127.0.0.1:8000/", timeout=5).raise_for_status()
        except httpx.HTTPError:
            print("OTA-сервер не отвечает на http://127.0.0.1:8000/")
            print("Запустите: uvicorn app.main:app --reload --host 0.0.0.0 --port 8000")
            sys.exit(1)

        headers["Authorization"] = f"Bearer {login(client)}"

        # target (пересоздаём при повторном запуске — обновляем токен через delete+create не делаем, только create)
        existing = client.get(
            f"{MANAGEMENT_BASE}/targets/{CONTROLLER_ID}",
            headers=headers,
        )
        if existing.status_code == 200:
            print(f"Target {CONTROLLER_ID} уже есть — обновляю security token...")
            regen = client.post(
                f"{MANAGEMENT_BASE}/targets/{CONTROLLER_ID}/regenerate_token",
                headers=headers,
            )
            if regen.status_code == 200:
                device_token = regen.json().get("security_token", device_token)
            else:
                print("Не удалось обновить токен; удалите target вручную или используйте новый controller_id")
        else:
            created = client.post(
                f"{MANAGEMENT_BASE}/targets",
                headers=headers,
                json={
                    "controller_id": CONTROLLER_ID,
                    "name": TARGET_NAME,
                    "description": "Тестовое устройство для Docker",
                    "security_token": device_token,
                },
            )
            created.raise_for_status()
            device_token = created.json()["security_token"]

        client.patch(
            f"{MANAGEMENT_BASE}/targets/{CONTROLLER_ID}/auto_confirm",
            headers=headers,
            json={"auto_confirm": True},
        ).raise_for_status()

        # Новая версия SM/DS на каждый запуск — старые могут быть locked после прошлого теста
        sm = client.post(
            f"{MANAGEMENT_BASE}/software_modules",
            headers=headers,
            json={
                "name": "demo-firmware",
                "version": demo_version,
                "description": "Демо-прошивка для контейнера",
            },
        )
        sm.raise_for_status()
        software_id = sm.json()["id"]

        firmware = f"DEMO_FIRMWARE_{demo_version}\n".encode()
        upload = client.post(
            f"{MANAGEMENT_BASE}/software_modules/{software_id}/artifacts",
            headers=headers,
            files={"file": ("firmware.bin", io.BytesIO(firmware), "application/octet-stream")},
        )
        upload.raise_for_status()

        # distribution set
        ds = client.post(
            f"{MANAGEMENT_BASE}/distribution_sets",
            headers=headers,
            json={
                "name": "demo-ds",
                "version": demo_version,
                "description": "Демо DS для теста устройства",
            },
        )
        ds.raise_for_status()
        distribution_id = ds.json()["id"]

        client.put(
            f"{MANAGEMENT_BASE}/distribution_sets/{distribution_id}/assigned_software_modules",
            headers=headers,
            json={"software_module_id": software_id},
        ).raise_for_status()

        if existing.status_code == 200 and existing.json().get("assigned_distribution_set_id"):
            print("Снимаю предыдущее назначение DS...")
            client.delete(
                f"{MANAGEMENT_BASE}/targets/{CONTROLLER_ID}/assigned_distribution_set",
                headers=headers,
            ).raise_for_status()

        assign = client.put(
            f"{MANAGEMENT_BASE}/targets/{CONTROLLER_ID}/assigned_distribution_set",
            headers=headers,
            json={"distribution_id": distribution_id},
        )
        assign.raise_for_status()

    DEVICE_ENV.parent.mkdir(parents=True, exist_ok=True)
    DEVICE_ENV.write_text(
        "\n".join(
            [
                "OTA_SERVER_URL=http://host.docker.internal:8000",
                f"CONTROLLER_ID={CONTROLLER_ID}",
                f"DEVICE_TOKEN={device_token}",
                "POLL_INTERVAL_SEC=10",
                "",
            ]
        ),
        encoding="utf-8",
    )

    print()
    print("=== Демо подготовлено ===")
    print(f"  Target:     {CONTROLLER_ID}")
    print(f"  DS version: {demo_version}")
    print(f"  Token:      {device_token}")
    print(f"  Config:     {DEVICE_ENV}")
    print()
    print("Дальше в отдельном терминале:")
    print("  docker compose -f tests/docker-compose.yml up --build device")
    print()
    print("В UI (http://localhost:5173) откройте «Устройства» — статус должен стать in_sync.")


if __name__ == "__main__":
    main()