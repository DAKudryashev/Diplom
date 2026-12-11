# OTA Server — сервис безопасного обновления IoT-устройств

Сервер централизованной доставки обновлений на встраиваемые устройства: управление парком
устройств, версиями программного обеспечения и кампаниями поэтапной раскатки. Проект
разработан как учебный аналог [Eclipse HawkBit](https://github.com/eclipse-hawkbit/hawkbit)
и повторяет его ключевые понятия и разделение API на Management и DDI.

[![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.135-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1?logo=postgresql&logoColor=white)](https://www.postgresql.org/)
[![Vue.js](https://img.shields.io/badge/Vue-3-4FC08D?logo=vue.js&logoColor=white)](https://vuejs.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

---

## Содержание

- [Зачем это нужно](#зачем-это-нужно)
- [Возможности](#возможности)
- [Архитектура](#архитектура)
- [Модель данных](#модель-данных)
- [Жизненный цикл обновления](#жизненный-цикл-обновления)
- [Кампании обновлений (Rollout)](#кампании-обновлений-rollout)
- [Безопасность](#безопасность)
- [Быстрый старт](#быстрый-старт)
- [Конфигурация](#конфигурация)
- [API](#api)
- [Пример: полный цикл обновления](#пример-полный-цикл-обновления)
- [Симулятор устройства](#симулятор-устройства)
- [Структура проекта](#структура-проекта)
- [Нагрузочное тестирование](#нагрузочное-тестирование)
- [Разработка](#разработка)
- [Ограничения и план развития](#ограничения-и-план-развития)
- [Лицензия](#лицензия)

---

## Зачем это нужно

Обновление прошивки «вручную» плохо масштабируется: устройства распределены по площадкам,
связь с ними нестабильна, а ошибка в прошивке может вывести из строя сразу весь парк.
OTA-сервер решает три задачи:

1. **Хранение и версионирование ПО.** Артефакты (образы, конфигурации, скрипты) складываются
   в хранилище, объединяются в программные модули и дистрибутивы, подписываются электронной
   подписью.
2. **Доставка на устройства.** Устройство само опрашивает сервер по HTTP (pull-модель), получает
   назначенное обновление, скачивает файлы, проверяет их целостность и подпись и сообщает
   о результате.
3. **Управляемая раскатка.** Обновление выдаётся не всем сразу, а группами с порогами успеха
   и ошибок: если доля сбоев превышает допустимую, кампания останавливается.

Pull-модель (устройство инициирует соединение) выбрана осознанно: она не требует постоянного
соединения и проброса портов на стороне устройства, устойчива к разрывам связи и подходит для
устройств за NAT.

## Возможности

### Управление парком устройств

- Регистрация устройств (Target) с бизнес-идентификатором `controller_id`.
- Типы устройств (Target Type) и проверка совместимости с типами дистрибутивов.
- Статус устройства: `unknown`, `registered`, `in_sync`, `pending`, `error`.
- Автоподтверждение обновлений (`auto_confirm`) и его смена на лету.
- Метаданные «ключ — значение» для произвольных атрибутов устройства.
- Мягкое (`soft=true`) и полное удаление, история действий (Actions).
- Перевыпуск токена устройства с мгновенным отзывом старого.

### Управление программным обеспечением

- Типы программных модулей (Software Type) с ограничением `max_assignments`.
- Программные модули (Software Module) с версиями и привязкой артефактов.
- Загрузка артефактов в S3-совместимое хранилище или на локальный диск.
- Контроль целостности: SHA-256 и подпись Ed25519 для каждого файла.
- Дистрибутивы (Distribution Set) как набор модулей, типы дистрибутивов с обязательными
  и опциональными модулями.
- Блокировка дистрибутивов и модулей после назначения на устройство или кампанию —
  защита от подмены уже раскатываемой версии.

### Кампании обновлений (Rollout)

- Автоматическая разбивка устройств на группы по количеству групп или по размеру группы.
- Пороги успеха и ошибок, автоматический переход к следующей группе.
- Пауза, возобновление и ручной запуск следующей группы.
- Отложенное обновление (`forcetime`) и окно обслуживания (`maintenance_window`).
- Статистика по каждой группе: успешно, с ошибкой, отменено.

### Безопасность

- JWT-аутентификация пользователей с access- и refresh-токенами.
- Роли `read` и `write` с проверкой на каждом эндпоинте.
- Отдельная аутентификация устройств по токену, хешированному в БД (PBKDF2-SHA256).
- Электронная подпись артефактов (Ed25519) и проверка на стороне устройства.
- Скрытие чужих ресурсов: обращение к чужому `controller_id` возвращает `404`, а не `403`.

### Веб-интерфейс

Одностраничное приложение на Vue 3 (Naive UI): вход, устройства, программные модули,
дистрибутивы и кампании. Автоматическое обновление access-токена при `401`.

## Архитектура

```mermaid
flowchart LR
    UI["Веб-интерфейс<br/>Vue 3 + Naive UI"] -->|"JWT (Bearer)"| MGMT["Management API<br/>/management/v1"]
    DEV["Устройство<br/>DDI-клиент"] -->|"Токен устройства"| DDI["DDI API<br/>/ddi/v1"]

    MGMT --> SVC["Сервисный слой<br/>валидация и бизнес-правила"]
    DDI --> SVC

    SVC --> REPO["Репозитории<br/>запросы SQLAlchemy"]
    REPO --> DB[(PostgreSQL)]
    SVC --> ST["Хранилище артефактов<br/>S3 / локальный диск"]
    SVC --> SIG["Подпись Ed25519"]

    SCH["Планировщик APScheduler"] --> DB
    MGMT --> BG["Фоновые задачи Rollout"]
    DDI --> BG
    BG --> DB
```

Приложение состоит из двух независимых FastAPI-подприложений, смонтированных в одно:

| Подприложение | Префикс | Назначение | Аутентификация |
|---|---|---|---|
| Management API | `/management/v1` | CRUD-операции оператора: устройства, ПО, дистрибутивы, кампании | JWT (access-токен), роли `read`/`write` |
| DDI API | `/ddi/v1` | Обмен с устройствами: опрос, скачивание, фидбек, подтверждение, отмена | Токен устройства |

Разделение повторяет архитектуру HawkBit: у оператора и у устройства разные сценарии,
разные права и разная частота запросов, поэтому их API разделены по префиксу и по способу
аутентификации.

Внутри каждого подприложения используется слоистая структура:

| Слой | Каталог | Ответственность |
|---|---|---|
| HTTP | `app/api` | Роутеры, зависимости, коды ответов, схемы запросов/ответов |
| Бизнес-логика | `app/services` | Правила, проверки совместимости, блокировки, транзакции |
| Доступ к данным | `app/repositories` | Запросы SQLAlchemy, загрузка связей через `selectinload` |
| Модели | `app/models` | ORM-сущности и перечисления статусов |
| Схемы | `app/schemas` | Pydantic-модели контрактов API |
| Инфраструктура | `app/core`, `app/db`, `app/tasks` | Конфигурация, безопасность, подпись, сессии, фоновые задачи |

Фоновые задачи запускаются двумя способами: `BackgroundTasks` FastAPI для подготовки и запуска
групп Rollout (сразу после ответа клиенту) и `APScheduler` для периодических работ — перевода
отложенных действий в принудительные и очистки просроченных refresh-токенов.

### Технологический стек

| Компонент | Технология |
|---|---|
| Язык и рантайм | Python 3.12 |
| Веб-фреймворк | FastAPI 0.135, Starlette, Uvicorn |
| ORM и БД | SQLAlchemy 2.0 (async), asyncpg, PostgreSQL |
| Миграции | Alembic |
| Валидация и настройки | Pydantic v2, pydantic-settings |
| Аутентификация | python-jose (HS256), passlib (PBKDF2-SHA256) |
| Подпись артефактов | cryptography (Ed25519) |
| Хранилище | boto3 / S3-совместимое (Cloud.ru) или локальный диск, aiofiles |
| Планировщик | APScheduler 3 |
| Фронтенд | Vue 3, Vue Router, Naive UI, Axios, Vite |
| Симулятор устройства | Python, httpx, Docker |

## Модель данных

```mermaid
erDiagram
    TARGET_TYPE ||--o{ TARGET : "типизирует"
    TARGET_TYPE }o--o{ DISTRIBUTION_TYPE : "совместим с"
    TARGET ||--o{ ACTION : "получает"
    DISTRIBUTION_SET ||--o{ ACTION : "устанавливается"
    DISTRIBUTION_SET }o--o{ SOFTWARE_MODULE : "состоит из"
    DISTRIBUTION_TYPE ||--o{ DISTRIBUTION_SET : "типизирует"
    SOFTWARE_TYPE ||--o{ SOFTWARE_MODULE : "типизирует"
    SOFTWARE_MODULE ||--o{ ARTIFACT : "содержит"
    ROLLOUT ||--|| DISTRIBUTION_SET : "раскатывает"
    ROLLOUT ||--o{ ROLLOUT_GROUP : "делится на"
    ROLLOUT_GROUP }o--o{ TARGET : "включает"
    ROLLOUT_GROUP ||--o{ ACTION : "порождает"
    TARGET ||--o{ TARGET_METADATA : "имеет"
    DISTRIBUTION_SET ||--o{ DISTRIBUTION_METADATA : "имеет"
```

| Сущность | Назначение |
|---|---|
| `Target` | Устройство: `controller_id` (уникальный), токен, типы, назначенный и установленный дистрибутив, статус |
| `TargetType` | Класс устройств; задаёт список совместимых типов дистрибутивов |
| `SoftwareModule` | Версионированная единица ПО (прошивка, приложение, конфигурация) |
| `SoftwareType` | Тип модуля и лимит `max_assignments` на один дистрибутив |
| `Artifact` | Файл модуля: имя, размер, SHA-256, путь в хранилище, путь подписи |
| `DistributionSet` | Набор модулей, который устанавливается на устройство целиком |
| `DistributionType` | Тип дистрибутива и связи с типами модулей (`is_mandatory`) |
| `Action` | Задание на установку дистрибутива на устройство: статус, прогресс, фидбек |
| `Rollout` | Кампания раскатки дистрибутива на отфильтрованную группу устройств |
| `RolloutGroup` | Этап кампании с собственной статистикой и порогами |
| `User`, `UserRefreshToken` | Пользователи Management API и их refresh-токены |
| `TargetMetadata`, `DistributionMetadata` | Произвольные атрибуты «ключ — значение» |

### Статусы

| Объект | Значения |
|---|---|
| Target | `unknown` — ещё не выходил на связь или назначение снято; `registered` — зарегистрирован; `pending` — обновление назначено, но не завершено; `in_sync` — назначенный дистрибутив установлен; `error` — ошибка установки |
| Action | `pending` — готово к выполнению; `waiting_for_confirmation` — ждёт решения; `running` — установка идёт; `finished`, `error`, `cancelled` — конечные |
| Rollout | `creating` — готовятся группы; `ready` — можно запускать; `running`; `paused`; `finished`; `error` |
| RolloutGroup | `creating`, `ready`, `running`, `finished`, `error` |

Статусы Action меняются только обработчиками DDI API: у оператора нет эндпоинта для прямой
смены статуса — Management API предоставляет действия только для чтения.

## Жизненный цикл обновления

1. Оператор создаёт программный модуль и загружает артефакт. Сервер считает SHA-256,
   подписывает файл приватным ключом Ed25519 и сохраняет подпись рядом с файлом.
2. Модуль добавляется в дистрибутив; дистрибутив получает тип (при необходимости).
3. Дистрибутив назначается на устройство напрямую или через кампанию Rollout. Создаётся
   `Action`; дистрибутив и его модули блокируются от изменений.
4. Устройство периодически опрашивает `GET /ddi/v1/controller/{controller_id}`. Пока действий
   нет, сервер отвечает `204 No Content` и обновляет время последнего опроса.
5. Получив действие, устройство скачивает артефакты: сервер отдаёт ZIP-архив с файлом
   и файлом подписи `.sig`.
6. Устройство проверяет SHA-256 и подпись, при необходимости подтверждает действие,
   отправляет `feedback` со статусом `running`, затем `finished` или `error`.
7. Сервер обновляет статус действия и устройства, а для кампании — счётчики группы. Когда все
   устройства группы завершили работу, проверяются пороги и принимается решение о следующей
   группе.

```mermaid
sequenceDiagram
    autonumber
    participant D as Устройство
    participant S as OTA-сервер
    participant DB as PostgreSQL
    participant ST as Хранилище

    D->>S: GET /ddi/v1/controller/{id}
    S->>DB: обновить last_target_query_date
    S->>DB: найти Action (PENDING / WAITING_FOR_CONFIRMATION)
    S-->>D: 200 Action + deployment (или 204)
    D->>S: GET .../software_modules/{sm}/artifacts/{artifact}
    S->>ST: прочитать файл и подпись
    S-->>D: ZIP (файл + .sig)
    D->>D: проверить SHA-256 и подпись
    D->>S: POST .../deployment_base/{action_id}/feedback {"status":"running"}
    S->>DB: Action → RUNNING
    D->>S: POST .../feedback {"status":"finished"}
    S->>DB: Action → FINISHED, Target → IN_SYNC
    S->>DB: счётчики RolloutGroup, проверка порогов
```

## Кампании обновлений (Rollout)

Кампания создаётся для конкретного дистрибутива и списка устройств, заданного упрощённым
фильтром. Группы формируются в фоновой задаче, поэтому сразу после создания кампания имеет
статус `creating`, а после подготовки — `ready`.

Параметры группировки:

- `group_size` — фиксированный размер группы; количество групп вычисляется как
  `ceil(всего / group_size)`.
- `amount_groups` — фиксированное количество групп; остаток распределяется по первым группам.

Пороги проверяются по статистике группы:

```text
success_rate = success_count / total_targets * 100
error_rate   = error_count   / total_targets * 100

если error_rate > error_threshold        → группа и кампания в ERROR
иначе если success_rate >= success_threshold → группа FINISHED, запуск следующей
иначе (все завершились, но успеха мало)  → группа и кампания в ERROR
```

Дополнительно порог ошибок проверяется **при создании действий**: если часть устройств
несовместима с дистрибутивом и доля ошибок уже превысила `error_threshold`, группа
не запускается, а кампания переходит в `ERROR`.

| Поле | По умолчанию | Смысл |
|---|---|---|
| `success_threshold` | `100` | Минимальный процент успеха для перехода к следующей группе |
| `error_threshold` | `0` | Допустимый процент ошибок; превышение останавливает кампанию |
| `forcetime` | `null` | Момент, после которого `soft`-обновление становится принудительным |
| `maintenance_window_start` / `_duration` | `null` | Окно, в которое устройству разрешено обновляться |

Управление кампанией: `POST /rollouts/{id}/start`, `/pause`, `/resume`,
`/trigger_next_group`. Пауза не отменяет уже выданные действия — она запрещает запуск новых
групп; возобновление перепроверяет незавершённые группы и при необходимости продолжает
раскатку.

## Безопасность

### Пользователи Management API

- Пароли хранятся как PBKDF2-SHA256 (passlib), в открытом виде не сохраняются.
- Access-токен — JWT (HS256), живёт 15 минут, содержит `sub` (id пользователя) и `role`.
- Refresh-токен — случайная строка (64 байта), живёт 7 дней и хранится в БД. При новом входе
  все предыдущие refresh-токены пользователя отзываются; просроченные удаляются ежедневной
  задачей.
- Роли: `write` — полный доступ; `read` — только методы `GET`. Проверка выполняется
  зависимостями FastAPI на каждом эндпоинте.

### Устройства

- Каждому устройству выдаётся токен (43 символа URL-safe base64). В БД хранится только
  PBKDF2-хеш.
- Токен возвращается лишь в ответах на создание устройства и перевыпуск токена; в остальных
  ответах его нет.
- Устройство передаёт токен в заголовке `Authorization: Bearer <token>` (в Swagger схема
  подписана как `TargetToken`).
- Обращение к чужому `controller_id` с валидным токеном возвращает `404 Not Found` —
  устройство не может узнать о существовании других контроллеров.
- Скачивание артефакта разрешено, только если дистрибутив назначен устройству и существует
  активное действие в статусе `pending` или `running`.

### Подпись артефактов

Файл подписывается приватным ключом Ed25519 при загрузке; подпись хранится как отдельный
объект `<artifact_id><ext>.sig`. Устройство получает файл и подпись одним ZIP-архивом, что
делает доставку атомарной: нельзя получить файл без подписи.

Проверка на стороне устройства:

```python
from pathlib import Path
from cryptography.hazmat.primitives import serialization

public_key = serialization.load_pem_public_key(Path("public.pem").read_bytes())
public_key.verify(signature, file_bytes)  # InvalidSignature, если файл изменён
```

SHA-256 дополнительно проверяется до распаковки: он приходит в ответе DDI и относится
к исходному файлу, а не к ZIP-архиву.

### Что важно помнить при эксплуатации

- `JWT_SECRET_KEY`, ключи подписи и доступы к S3 хранятся только в `.env` и каталоге
  `app/core/secrets/`; оба места исключены из Git.
- В продакшене сервер должен работать за HTTPS: токены и артефакты передаются по сети.
- CORS в Management API ограничен адресом dev-сервера Vite (`localhost:5173`).

## Быстрый старт

### Требования

- Python 3.12;
- PostgreSQL 14+ (локально или в Docker);
- Node.js 20+ и npm — для веб-интерфейса;
- Docker — опционально, только для симулятора устройства.

### 1. Клонирование и окружение

```bash
git clone https://github.com/DAKudryashev/Diplom.git
cd Diplom

python -m venv .venv
# Windows
.venv\Scripts\activate
# Linux / macOS
source .venv/bin/activate

pip install -r requirements.txt
```

> Каталог проекта должен называться `Diplom`: корень проекта ищется по этому имени
> (`app/core/config.py`), и при другом имени приложение не запустится.

### 2. Настройка окружения

```bash
# Windows
copy .env.example .env
# Linux / macOS
cp .env.example .env
```

Заполните как минимум `DATABASE_URL` и `JWT_SECRET_KEY` (см. [Конфигурация](#конфигурация)).
Секрет JWT можно сгенерировать командой:

```bash
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

### 3. База данных и миграции

```bash
createdb diplom        # или CREATE DATABASE diplom; в psql/pgAdmin
alembic upgrade head
```

### 4. Ключи подписи

Ключи Ed25519 генерируются скриптом; запускать его нужно из каталога `app/core`, чтобы файлы
попали в путь, указанный в конфигурации:

```bash
cd app/core
python generate_keys.py
cd ../..
```

В результате появятся `app/core/secrets/private.pem` и `app/core/secrets/public.pem`.
Публичный ключ передаётся устройствам для проверки подписи, приватный не покидает сервер.

### 5. Первый пользователь

```bash
python tests/create_user.py admin admin write
```

Пароль `admin` — только для локальной разработки, замените его.

### 6. Запуск сервера

```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Проверка:

```bash
curl http://127.0.0.1:8000/
# {"message":"OTA Server is running"}
```

Документация:

- Management API — <http://127.0.0.1:8000/management/v1/docs>
- DDI API — <http://127.0.0.1:8000/ddi/v1/docs>

### 7. Веб-интерфейс

```bash
cd frontend
npm install
npm run dev
```

Приложение откроется на <http://localhost:5173>. Базовый адрес API по умолчанию —
`http://localhost:8000/management/v1`; переопределяется переменной `VITE_API_BASE_URL`.

### 8. Демонстрационное устройство

Скрипт создаёт устройство, программный модуль, артефакт и дистрибутив, назначает дистрибутив
и готовит `device/.env`:

```bash
python scripts/prepare_demo.py
```

Затем в отдельном терминале:

```bash
docker compose up --build device
# или на Windows:
scripts\run_device.cmd
```

Симулятор опрашивает сервер, скачивает архив, проверяет SHA-256 и отправляет фидбеки.
Статус устройства в интерфейсе меняется на `in_sync`.

## Конфигурация

Переменные читаются из `.env` в корне проекта (регистр имён не важен).

| Переменная | Обязательна | По умолчанию | Описание |
|---|---|---|---|
| `DATABASE_URL` | да | — | Строка подключения с async-драйвером, например `postgresql+asyncpg://postgres:postgres@localhost:5432/diplom` |
| `STORAGE_KIND` | нет | `s3` | Тип хранилища: `s3` или `local` |
| `S3_ENDPOINT_URL` | да* | — | Endpoint S3-совместимого хранилища |
| `S3_BUCKET_NAME` | да* | — | Имя бакета |
| `S3_ACCESS_KEY` | да* | — | Access key |
| `S3_SECRET_KEY` | да* | — | Secret key |
| `S3_REGION` | да* | — | Регион, например `ru-central-1` |
| `JWT_SECRET_KEY` | да | — | Секрет подписи JWT |
| `SIGNATURE_PRIVATE_KEY_PATH` | нет | `app/core/secrets/private.pem` | Приватный ключ Ed25519 |
| `SIGNATURE_PUBLIC_KEY_PATH` | нет | `app/core/secrets/public.pem` | Публичный ключ Ed25519 |

\* Поля S3 объявлены обязательными в настройках, поэтому при `STORAGE_KIND=local` их всё равно
нужно задать — можно заглушками. Это известное ограничение, см.
[Ограничения](#ограничения-и-план-развития).

Зашитые в код константы:

| Константа | Значение |
|---|---|
| Время жизни access-токена | 15 минут |
| Время жизни refresh-токена | 7 дней |
| Время жизни presigned URL S3 | 600 секунд |
| Путь локального хранилища | `data/artifacts` от корня проекта |
| Период задач планировщика | 1 минута (forcetime), 1 сутки (очистка токенов) |

## API

### Аутентификация

| Метод | Путь | Описание |
|---|---|---|
| `POST` | `/management/v1/auth/login` | Логин, возвращает `access_token` и `refresh_token` |
| `POST` | `/management/v1/auth/refresh` | Новый access-токен по refresh-токену |
| `POST` | `/management/v1/auth/logout` | Отзыв refresh-токена |

Запросы к ресурсам Management API требуют заголовок
`Authorization: Bearer <access_token>`; без него доступны только `/auth/login`,
`/auth/refresh` и `/auth/logout` (последний принимает refresh-токен в теле запроса).

### Management API

Базовый путь — `/management/v1`. Полный перечень с схемами — в Swagger
(`/management/v1/docs`); ниже — ресурсы и ключевые операции.

| Ресурс | Путь | Операции |
|---|---|---|
| Target | `/targets` | Создание, список, чтение/обновление/удаление по `controller_id` |
| | `/targets/{controller_id}/target_type` | Назначение и снятие типа |
| | `/targets/{controller_id}/assigned_distribution_set` | Назначение и снятие дистрибутива |
| | `/targets/{controller_id}/auto_confirm` | Чтение и переключение автоподтверждения |
| | `/targets/{controller_id}/actions` | История действий устройства |
| | `/targets/{controller_id}/metadata` | Метаданные «ключ — значение» |
| | `/targets/{controller_id}/regenerate_token` | Новый токен устройства |
| Target Type | `/target_types` | CRUD, блокировка/разблокировка, совместимые типы дистрибутивов |
| Software Module | `/software_modules` | CRUD, блокировка, артефакты, назначение типа |
| Software Type | `/software_type` | CRUD типов модулей |
| Distribution Set | `/distribution_sets` | CRUD, тип, состав модулей, метаданные, блокировка |
| Distribution Type | `/distribution_types` | CRUD, связи с типами модулей (обязательные/опциональные) |
| Action | `/actions` | Список и чтение действий |
| Rollout | `/rollouts` | CRUD, `start`, `pause`, `resume`, `trigger_next_group`, группы и их устройства |
| Artifact | `/software_modules/{software_id}/artifacts/{artifact_id}/file` | Скачивание ZIP (файл + подпись) |

### DDI API

Базовый путь — `/ddi/v1`, аутентификация — токен устройства.

| Метод | Путь | Назначение |
|---|---|---|
| `GET` | `/controller/{controller_id}` | Получить следующее действие или `204` |
| `GET` | `/controller/{controller_id}/deployment_base/{action_id}` | Детали действия (если локальное состояние утеряно) |
| `GET` | `/controller/{controller_id}/software_modules/{sm_id}/artifacts/{artifact_id}` | Скачать ZIP с артефактом и подписью |
| `POST` | `/controller/{controller_id}/deployment_base/{action_id}/feedback` | Фидбек `running`, `finished`, `error` |
| `GET` | `/controller/{controller_id}/confirmation_base/{action_id}` | Статус подтверждения |
| `POST` | `/controller/{controller_id}/confirmation_base/{action_id}/feedback` | Подтверждение (`confirmed`/`denied`) |
| `POST` | `/controller/{controller_id}/cancel_action/{action_id}` | Отмена действия устройством |

### Коды ответов

| Код | Когда возвращается |
|---|---|
| `200` | Успешная операция |
| `201` | Создан ресурс |
| `204` | Успешно, без тела (удаление, отсутствие действий при опросе) |
| `400` | Некорректное значение фидбека или подтверждения |
| `401` | Нет токена, он невалиден или истёк |
| `403` | Недостаточно прав (роль `read` для изменяющего запроса) |
| `404` | Ресурс не найден (в том числе «чужой» `controller_id`) |
| `409` | Конфликт: дубликат имени, заблокированный дистрибутив, неверный статус |
| `422` | Ошибка валидации схемы запроса |

## Пример: полный цикл обновления

Все команды выполняются из корня проекта. В примерах используется `curl`; для PowerShell
замените переменные окружения на `$env:TOKEN`.

```bash
BASE=http://127.0.0.1:8000
M=$BASE/management/v1
D=$BASE/ddi/v1

# 1. Логин
TOKEN=$(curl -s -X POST "$M/auth/login" \
  -H "Content-Type: application/json" \
  -d '{"username":"admin","password":"admin"}' | python -c "import sys,json;print(json.load(sys.stdin)['access_token'])")

# 2. Программный модуль
SM_ID=$(curl -s -X POST "$M/software_modules" \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"name":"firmware","version":"1.0.0","description":"Прошивка контроллера"}' \
  | python -c "import sys,json;print(json.load(sys.stdin)['id'])")

# 3. Загрузка артефакта (сервер посчитает SHA-256 и подпишет файл)
curl -s -X POST "$M/software_modules/$SM_ID/artifacts" \
  -H "Authorization: Bearer $TOKEN" \
  -F "file=@firmware.bin"

# 4. Дистрибутив и его состав
DS_ID=$(curl -s -X POST "$M/distribution_sets" \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"name":"firmware-ds","version":"1.0.0"}' \
  | python -c "import sys,json;print(json.load(sys.stdin)['id'])")

curl -s -X PUT "$M/distribution_sets/$DS_ID/assigned_software_modules" \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d "{\"software_module_id\":$SM_ID}"

# 5. Устройство: токен возвращается только здесь
curl -s -X POST "$M/targets" \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"controller_id":"device-001","name":"Device 001"}'
# → {"controller_id":"device-001", ..., "security_token":"<DEVICE_TOKEN>"}

# 6. Назначение дистрибутива (создаёт Action)
curl -s -X PUT "$M/targets/device-001/assigned_distribution_set" \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d "{\"distribution_id\":$DS_ID}"

# 7. Устройство опрашивает сервер (токен — из ответа шага 5)
DEVICE_TOKEN=<токен из шага 5>
curl -s "$D/controller/device-001" -H "Authorization: Bearer $DEVICE_TOKEN"

# 8. Скачивание и фидбек (id артефакта — из ответа шага 3, id действия — из шага 7)
curl -s -o artifact.zip "$D/controller/device-001/software_modules/$SM_ID/artifacts/1" \
  -H "Authorization: Bearer $DEVICE_TOKEN"

curl -s -X POST "$D/controller/device-001/deployment_base/1/feedback" \
  -H "Authorization: Bearer $DEVICE_TOKEN" -H "Content-Type: application/json" \
  -d '{"status":"running","progress":50}'

curl -s -X POST "$D/controller/device-001/deployment_base/1/feedback" \
  -H "Authorization: Bearer $DEVICE_TOKEN" -H "Content-Type: application/json" \
  -d '{"status":"finished","progress":100}'
```

Кампания вместо прямого назначения. Для неё нужен ещё не назначенный дистрибутив: прямое
назначение блокирует DS, а заблокированный дистрибутив нельзя использовать в кампании.

```bash
# Устройства выбираются упрощённым фильтром: controller_id==* |
# controller_id==device-001 | controller_id==device-*
curl -s -X POST "$M/rollouts" \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{
        "name":"firmware-rollout",
        "distribution_set_id":'"$DS_ID"',
        "target_filter_query":"controller_id==device-*",
        "amount_groups":2,
        "success_threshold":90,
        "error_threshold":10
      }'

# Группы готовятся в фоне: дождитесь статуса ready
curl -s -X POST "$M/rollouts/1/start" -H "Authorization: Bearer $TOKEN"
```

## Симулятор устройства

`device/simulator.py` — эталонный DDI-клиент, повторяющий логику update client:

- опрашивает `GET /controller/{id}`, обновляя heartbeat;
- при `waiting_for_confirmation` подтверждает действие и перечитывает его;
- скачивает ZIP, распаковывает файл, сверяет SHA-256;
- отправляет `running`, затем `finished` либо `error` с сообщением.

Конфигурация — `device/.env` (шаблон: `device/.env.example`):

| Переменная | Описание |
|---|---|
| `OTA_SERVER_URL` | Адрес сервера; из контейнера — `http://host.docker.internal:8000` |
| `CONTROLLER_ID` | Идентификатор устройства |
| `DEVICE_TOKEN` | Токен, полученный при создании устройства |
| `POLL_INTERVAL_SEC` | Интервал опроса, секунды |

Запуск без Docker:

```bash
python device/simulator.py
```

## Структура проекта

```text
Diplom/
├── app/
│   ├── main.py                     # точка входа, монтирование подприложений
│   ├── management_app.py           # Management API: роутеры, CORS, OpenAPI
│   ├── ddi_app.py                  # DDI API
│   ├── api/
│   │   ├── management/             # эндпоинты оператора
│   │   ├── direct_device_integration/  # эндпоинты устройства
│   │   └── responses.py            # переиспользуемые описания ответов
│   ├── core/                       # конфигурация, JWT, токены, подпись
│   ├── db/                         # engine, фабрика сессий, Base
│   ├── models/                     # ORM-сущности
│   ├── schemas/                    # Pydantic-контракты
│   ├── repositories/               # запросы к БД
│   ├── services/                   # бизнес-логика и валидации
│   └── tasks/                      # фоновые задачи и планировщик
├── alembic/                        # миграции
├── device/                         # симулятор устройства и Dockerfile
├── frontend/                       # Vue 3 + Vite
├── scripts/                        # демо-подготовка, нагрузочный тест, запуск
├── tests/                          # служебные скрипты (пользователь, секреты, forcetime)
├── data/                           # локальное хранилище артефактов
├── docker-compose.yml              # контейнер симулятора
├── alembic.ini
├── requirements.txt
└── .env.example
```

Каталог `load_test/` содержит состояние и результаты нагрузочных прогонов; файлы с токенами
устройств и отчётами исключены из Git.

## Нагрузочное тестирование

`scripts/load_test.py` прогоняет N устройств через полный DDI-цикл и сохраняет метрики
в `load_test/results_<timestamp>.json`:

```bash
# подготовка устройств, дистрибутива и назначений (сервер должен быть запущен)
python scripts/load_test.py prepare --count 20

# прогон и замер времени ответа по эндпоинтам
python scripts/load_test.py run --count 20
```

Пример результата для 10 одновременных устройств (Python 3.12, PostgreSQL):

| Эндпоинт | Среднее, мс | p95, мс |
|---|---|---|
| `GET /controller/{id}` | 2397 | 2854 |
| `GET /software_modules/{sm}/artifacts/{id}` | 2385 | 2989 |
| `POST /feedback` (`running`) | 376 | 624 |
| `POST /feedback` (`finished`) | 469 | 624 |

Полный цикл обновления одного устройства занимает около 5–7 секунд, 10 циклов прошли без
ошибок. Скачивание артефакта и опрос заметно медленнее фидбека — это следствие проверки
токена устройства перебором всех устройств (PBKDF2 на каждую запись), см.
[Ограничения](#ограничения-и-план-развития).

## Разработка

### Миграции

Схема БД версионируется через Alembic. После изменения моделей:

```bash
alembic revision --autogenerate -m "add new column"
alembic upgrade head
# откат на шаг назад
alembic downgrade -1
```

В `alembic/versions/` лежит текущая цепочка миграций; каталоги
`versions_before_DS_PK_change/` и `versions_before_SM_and_Artifact_PK_change/` — архив
ранних ревизий (до смены первичных ключей дистрибутивов, модулей и артефактов). Alembic
не читает вложенные каталоги, поэтому архив не применяется и оставлен только для истории.

### Как добавить эндпоинт

Порядок слоёв: Pydantic-схема в `app/schemas` → метод репозитория в `app/repositories` →
бизнес-правило в `app/services` → роутер в `app/api` с зависимостью `RequireRead` или
`RequireWrite` → описание ответов через `app/api/responses.py`.

Правила, которых придерживается кодовая база:

- аннотации типов и `Mapped`/`mapped_column` для всех полей моделей;
- связи загружаются заранее (`selectinload`) — ленивая загрузка в async-сессии приводит
  к `MissingGreenlet`;
- коды ошибок и тексты `detail` задаются в сервисе, роутер только вызывает сервис;
- токен устройства не попадает в ответы Management API, кроме ответов на создание устройства
  и перевыпуск токена (схема `TargetCreated`).

## Ограничения и план развития

Проект учебный, поэтому часть возможностей HawkBit реализована упрощённо. Ниже — осознанные
компромиссы:

- **Фильтр устройств в Rollout.** Поддерживаются только `controller_id==*`,
  `controller_id==<значение>` и `controller_id==<префикс>*`. Полноценный RSQL-парсер —
  в планах.
- **Поиск устройства по токену.** `authenticate_device` перебирает все неудалённые устройства
  и проверяет PBKDF2-хеш, то есть сложность O(N) на запрос. Решение — детерминированный
  хеш (например, SHA-256) или префикс токена с индексом.
- **Статус `registered`.** Значение объявлено в модели, но пока не выставляется: первый опрос
  лишь обновляет `last_target_query_date`.
- **Скачивание через сервер.** Артефакты стримятся через API; вспомогательный метод
  для presigned URL S3 реализован, но не используется.
- **Автоподтверждение `forced`.** `forcetime` переводит действие в `forced` на стороне сервера,
  но подтверждение всё равно запрашивается у устройства; клиент обязан подтвердить его сам.
- **Один процесс.** `BackgroundTasks` и `APScheduler` работают в процессе приложения, поэтому
  горизонтальное масштабирование без внешней очереди задач невозможно.
- **Нет саморегистрации устройств.** Устройство создаёт оператор, токен выдаётся один раз —
  это сделано намеренно, ради контроля над парком.
- **Нет автоматических тестов и CI.** Проверка выполнялась через Swagger, симулятор
  и нагрузочные прогоны.

Плановые улучшения: интеграционные тесты API и CI, полноценный RSQL, оптимизация
аутентификации устройств, presigned-редиректы, Docker Compose для всего стека, MQTT-коннектор.

## Лицензия

Проект распространяется по лицензии [MIT](LICENSE). Copyright (c) 2026 Кудряшев Дмитрий.

## Благодарности

- [Eclipse HawkBit](https://github.com/eclipse-hawkbit/hawkbit) — архитектура, понятия
  и дизайн API, которые легли в основу проекта.
- [FastAPI](https://fastapi.tiangolo.com/), [SQLAlchemy](https://www.sqlalchemy.org/),
  [Vue.js](https://vuejs.org/) и [Naive UI](https://www.naiveui.com/) — стек, на котором
  построен сервис.
