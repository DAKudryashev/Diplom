"""
Клиент DDI (аналог hawkBit update client).

- GET /controller/{id} — опрос сервера (heartbeat, last_target_query) и получение
  нового action только в статусах pending / waiting_for_confirmation.
- GET /controller/{id}/deployment_base/{action_id} — детали уже начатого action
  (в т.ч. если статус running).
- Скачивание артефактов — пока action ещё pending, затем feedback running → finished.
"""
from __future__ import annotations

import hashlib
import io
import os
import sys
import time
import zipfile

import httpx


def env(name: str, default: str | None = None) -> str:
    value = os.environ.get(name, default)
    if value is None or value == "":
        print(f"[device] Ошибка: не задана переменная окружения {name}", file=sys.stderr)
        sys.exit(1)
    return value


def log(message: str) -> None:
    print(f"[device] {message}", flush=True)


class OtaDeviceClient:
    def __init__(self) -> None:
        self.base_url = env("OTA_SERVER_URL").rstrip("/")
        self.controller_id = env("CONTROLLER_ID")
        self.token = env("DEVICE_TOKEN")
        self.poll_interval = int(os.environ.get("POLL_INTERVAL_SEC", "10"))
        self.headers = {"Authorization": f"Bearer {self.token}"}
        self.controller_base = f"{self.base_url}/ddi/v1/controller/{self.controller_id}"
        self._current_action_id: int | None = None

    def _url(self, path: str) -> str:
        if path.startswith("http://") or path.startswith("https://"):
            return path
        return f"{self.base_url}{path}"

    def wait_for_server(self, attempts: int = 30) -> None:
        log(f"Проверяю доступность сервера: {self.base_url}")
        for attempt in range(1, attempts + 1):
            try:
                response = httpx.get(f"{self.base_url}/", timeout=5)
                if response.status_code == 200:
                    log("Сервер доступен")
                    return
            except httpx.HTTPError:
                pass
            log(f"Сервер недоступен, повтор {attempt}/{attempts}...")
            time.sleep(2)
        log("Сервер не отвечает. Запустите OTA-сервер (uvicorn) на хосте.")
        sys.exit(1)

    def heartbeat_poll(self) -> dict | None:
        """
        Опрос контроллера. На сервере обновляется last_target_query даже при 204.
        Тело ответа — только для pending / waiting_for_confirmation.
        """
        response = httpx.get(self.controller_base, headers=self.headers, timeout=60)
        if response.status_code == 204:
            return None
        response.raise_for_status()
        return response.json()

    def get_deployment(self, action_id: int) -> dict:
        url = f"{self.controller_base}/deployment_base/{action_id}"
        response = httpx.get(url, headers=self.headers, timeout=60)
        response.raise_for_status()
        return response.json()

    def confirm_action(self, action_id: int) -> None:
        url = f"{self.controller_base}/confirmation_base/{action_id}/feedback"
        response = httpx.post(
            url,
            json={"confirmation": "confirmed"},
            headers=self.headers,
            timeout=30,
        )
        response.raise_for_status()
        log(f"Action {action_id}: подтверждение (confirmed)")

    def send_feedback(
        self,
        action_id: int,
        status: str,
        *,
        progress: int | None = None,
        message: str | None = None,
    ) -> None:
        url = f"{self.controller_base}/deployment_base/{action_id}/feedback"
        payload: dict = {"status": status}
        if progress is not None:
            payload["progress"] = progress
        if message is not None:
            payload["message"] = message
        response = httpx.post(url, json=payload, headers=self.headers, timeout=30)
        response.raise_for_status()
        log(f"Action {action_id}: feedback -> {status}")

    def download_artifact_payload(self, download_path: str, filename: str) -> bytes:
        """
        Сервер отдаёт ZIP: {filename} + {filename}.sig (см. ArtifactService._build_download_response).
        SHA256 в DDI относится к исходному файлу, не к архиву.
        """
        response = httpx.get(
            self._url(download_path),
            headers=self.headers,
            timeout=120,
            follow_redirects=True,
        )
        response.raise_for_status()
        raw = response.content

        if raw[:2] == b"PK" or "zip" in response.headers.get("content-type", "").lower():
            with zipfile.ZipFile(io.BytesIO(raw)) as archive:
                names = archive.namelist()
                if filename not in names:
                    raise ValueError(
                        f"В архиве нет {filename!r}, содержимое: {names}"
                    )
                return archive.read(filename)

        return raw

    def _download_all(self, action_id: int, deployment: dict) -> bool:
        for module in deployment.get("software_modules", []):
            log(f"Модуль: {module['name']} v{module['version']} ({module['type']})")
            for artifact in module.get("artifacts", []):
                filename = artifact["filename"]
                expected_sha = artifact["sha256"]
                log(f"  Скачиваю {filename} ({artifact['size']} байт)...")
                try:
                    content = self.download_artifact_payload(
                        artifact["download_url"],
                        filename,
                    )
                except httpx.HTTPError as exc:
                    log(f"  Ошибка скачивания {filename}: {exc}")
                    self.send_feedback(
                        action_id,
                        "error",
                        message=f"Download failed: {filename}",
                    )
                    return False
                actual_sha = hashlib.sha256(content).hexdigest()
                if actual_sha != expected_sha:
                    log(f"  SHA256 не совпал: ожидалось {expected_sha}, получено {actual_sha}")
                    self.send_feedback(
                        action_id,
                        "error",
                        message=f"SHA256 mismatch for {filename}",
                    )
                    return False
                log(f"  OK: {filename}")
        return True

    def execute_deployment(self, action: dict) -> None:
        action_id = action["action_id"]
        status = action["status"]
        deployment = action["deployment"]

        log(
            f"Обновление action_id={action_id}, status={status}, "
            f"DS={deployment['distribution_set_name']} v{deployment['distribution_set_version']}"
        )

        self._current_action_id = action_id
        try:
            if status == "waiting_for_confirmation":
                self.confirm_action(action_id)
                action = self.get_deployment(action_id)
                status = action["status"]
                deployment = action["deployment"]

            if status == "running":
                log("Action уже running — продолжаю по deployment_base (скачивание/feedback)")
            elif status != "pending":
                log(f"Статус {status} — установку не выполняю")
                return

            # Скачивание пока action ещё pending (или running — сервер разрешает оба)
            if not self._download_all(action_id, deployment):
                return

            self.send_feedback(action_id, "running", progress=90)
            self.send_feedback(action_id, "finished", progress=100)
            log(f"Action {action_id}: установка завершена")
        finally:
            self._current_action_id = None

    def run_forever(self) -> None:
        self.wait_for_server()
        log(
            f"Старт controller_id={self.controller_id}, интервал опроса {self.poll_interval} с"
        )
        while True:
            try:
                if self._current_action_id is not None:
                    action = self.get_deployment(self._current_action_id)
                    self.execute_deployment(action)
                else:
                    action = self.heartbeat_poll()
                    if action is None:
                        log("Опрос (heartbeat): новых action нет (204)")
                    else:
                        self.execute_deployment(action)
            except httpx.HTTPStatusError as exc:
                log(f"HTTP ошибка: {exc.response.status_code} {exc.response.text}")
            except httpx.HTTPError as exc:
                log(f"Сетевая ошибка: {exc}")
            time.sleep(self.poll_interval)


if __name__ == "__main__":
    OtaDeviceClient().run_forever()
