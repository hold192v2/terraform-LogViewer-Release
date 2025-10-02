#!/bin/bash
# setup.sh - Автоматическая установка и настройка проекта

set -e  # Выход при любой ошибке

echo "=========================================="
echo "🚀 Terraform LogViewer - Установка"
echo "=========================================="

# Проверка Python
if ! command -v python3 &> /dev/null; then
    echo "❌ Python3 не найден. Установите Python 3.11+ и повторите попытку."
    exit 1
fi

PYTHON_VERSION=$(python3 -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')
echo "✅ Python версия: $PYTHON_VERSION"

# Проверка минимальной версии Python
if ! python3 -c 'import sys; exit(0 if sys.version_info >= (3, 11) else 1)'; then
    echo "⚠️  Рекомендуется Python 3.11+. Текущая версия: $PYTHON_VERSION"
fi

# Создание виртуального окружения
echo "🔧 Создание виртуального окружения..."
if [ ! -d "venv" ]; then
    python3 -m venv venv
    echo "✅ Виртуальное окружение создано"
else
    echo "✅ Виртуальное окружение уже существует"
fi

# Активация виртуального окружения
echo "🔧 Активация виртуального окружения..."
source venv/bin/activate

# Обновление pip
echo "🔧 Обновление pip..."
pip install --upgrade pip

# Установка зависимостей
echo "📦 Установка зависимостей..."
if [ -f "requirements.txt" ]; then
    pip install -r requirements.txt
    echo "✅ Зависимости установлены"
else
    echo "❌ Файл requirements.txt не найден"
    exit 1
fi

# Создание необходимых директорий
echo "📁 Создание директорий..."
mkdir -p logs data config
echo "✅ Директории созданы: logs/, data/, config/"

# Компиляция protobuf
echo "🔧 Компиляция protobuf схем..."
if [ -f "terraform_log_plugin.proto" ]; then
    python -m grpc_tools.protoc \
        --proto_path=. \
        --python_out=. \
        --grpc_python_out=. \
        terraform_log_plugin.proto
    echo "✅ Protobuf скомпилирован"
else
    echo "⚠️  Файл terraform_log_plugin.proto не найден"
fi

# Создание конфигурационного файла
echo "⚙️  Создание конфигурации..."
cat > config/app.conf << EOF
# Terraform LogViewer Configuration
[database]
path = ./data/terraform_logs.db
auto_create = true

[logging]
level = INFO
directory = ./logs
auto_process = true

[services]
streamlit_port = 8501
fastapi_port = 8000
grpc_port = 50051

[features]
enable_plugins = true
auto_open_browser = true
EOF
echo "✅ Конфигурация создана: config/app.conf"

# Проверка установки
echo "🧪 Проверка установки..."
python -c "
import streamlit
import fastapi
import grpc
import pandas
import plotly
print('✅ Все основные пакеты установлены успешно')
"

# Информация о запуске
echo ""
echo "=========================================="
echo "✅ УСТАНОВКА ЗАВЕРШЕНА УСПЕШНО!"
echo "=========================================="
echo ""
echo "🚀 Для запуска используйте:"
echo "   ./start.sh                    # Быстрый запуск"
echo "   python run.py                 # Запуск с параметрами по умолчанию"
echo "   python run.py --help          # Справка по параметрам"
echo ""
echo "📁 Поместите JSON файлы логов Terraform в директорию logs/"
echo "🌐 После запуска откройте: http://localhost:8501"
echo ""
echo "📖 Подробная документация: README.md"
echo "=========================================="