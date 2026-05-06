FROM python:3.11-slim

# Устанавливаем рабочую директорию
WORKDIR /app

# Отключаем кеш питона для экономии места и запрещаем компилировать .pyc файлы
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

# Копируем зависимости
COPY requirements.txt .

# Устанавливаем библиотеки
RUN pip install --no-cache-dir -r requirements.txt

# Копируем весь остальной код
COPY . .

# Команда для запуска бота
CMD ["python", "main.py"]
