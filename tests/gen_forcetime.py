from datetime import datetime, timezone, timedelta

# Текущее время в UTC
now = datetime.now(timezone.utc)

# Прибавляем 1 минуту
future = now + timedelta(minutes=2)

# Форматируем в ISO 8601 с микросекундами и заменяем +00:00 на Z
future_str = future.isoformat(timespec='microseconds').replace('+00:00', 'Z')

print(future_str)