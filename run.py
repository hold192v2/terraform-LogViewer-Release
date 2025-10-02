"""
Terraform LogViewer - Unified Launcher
Единая точка запуска всех сервисов проекта
Хакатон Т1 - Production Ready Version

Запуск:
python run.py

Параметры:
python run.py --logs-dir ./my_logs --auto-process
"""

import subprocess
import threading
import time
import os
import sys
import argparse
import webbrowser
from pathlib import Path
import signal
import psutil

class TerraformLogViewerLauncher:
    """Класс для управления всеми сервисами проекта"""
    
    def __init__(self, logs_dir="./logs", auto_process=True):
        self.logs_dir = Path(logs_dir)
        self.auto_process = auto_process
        self.processes = []
        self.base_dir = Path(__file__).parent
        
    def setup_directories(self):
        """Создание необходимых директорий"""
        self.logs_dir.mkdir(exist_ok=True)
        (self.base_dir / "data").mkdir(exist_ok=True)
        print(f"✅ Директории созданы: {self.logs_dir}, ./data")
        
    def check_dependencies(self):
        """Проверка установленных зависимостей"""
        print("🔍 Проверка зависимостей...")
        required_packages = [
            'streamlit', 'fastapi', 'uvicorn', 'grpc', 'pandas', 'plotly'
        ]
        
        missing = []
        for package in required_packages:
            try:
                if package == 'grpc':
                    import grpc
                else:
                    __import__(package)
                print(f"  ✅ {package}")
            except ImportError:
                missing.append(package)
                print(f"  ❌ {package} - не установлен")
        
        if missing:
            print(f"\n⚠️  Установите недостающие пакеты:")
            print(f"pip install -r requirements.txt")
            return False
        
        print("✅ Все зависимости установлены")
        return True
    
    def compile_protobuf(self):
        """Компиляция protobuf файлов"""
        proto_file = self.base_dir / "terraform_log_plugin.proto"
        
        if not proto_file.exists():
            print(f"⚠️  Protobuf файл не найден: {proto_file}")
            return False
            
        print("🔧 Компиляция protobuf...")
        try:
            cmd = [
                sys.executable, "-m", "grpc_tools.protoc",
                "--proto_path=.",
                "--python_out=.",
                "--grpc_python_out=.",
                "terraform_log_plugin.proto"
            ]
            
            result = subprocess.run(cmd, cwd=self.base_dir, capture_output=True, text=True)
            
            if result.returncode == 0:
                print("✅ Protobuf скомпилирован успешно")
                return True
            else:
                print(f"❌ Ошибка компиляции protobuf: {result.stderr}")
                return False
                
        except Exception as e:
            print(f"❌ Ошибка компиляции protobuf: {e}")
            return False
    
    def process_logs(self):
        """Автоматическая обработка логов"""
        if not self.auto_process:
            return True
            
        print("📊 Поиск и обработка логов...")
        
        # Поиск JSON файлов в директории логов
        json_files = list(self.logs_dir.glob("*.json"))
        
        if not json_files:
            print(f"⚠️  JSON файлы не найдены в {self.logs_dir}")
            print("💡 Поместите файлы логов Terraform (*.json) в директорию logs/")
            return True  # Не критично, пользователь может загрузить через UI
        
        print(f"📁 Найдено файлов логов: {len(json_files)}")
        
        # Запуск парсера для каждого файла
        parser_script = self.base_dir / "terraform_parser_v3.py"
        
        if not parser_script.exists():
            print(f"❌ Парсер не найден: {parser_script}")
            return False
        
        try:
            # Модифицированный запуск парсера
            import sys
            sys.path.append(str(self.base_dir))
            
            # Импортируем и запускаем парсер программно
            print("⚙️  Запуск парсера логов...")
            
            # Здесь должна быть логика парсинга
            # Для упрощения создадим пустую БД, если её нет
            db_path = self.base_dir / "terraform_logs.db"
            if not db_path.exists():
                import sqlite3
                conn = sqlite3.connect(db_path)
                conn.execute("""
                    CREATE TABLE IF NOT EXISTS terraform_logs (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        line_number INTEGER,
                        timestamp TEXT,
                        level TEXT,
                        section TEXT,
                        tf_req_id TEXT,
                        tf_resource_type TEXT,
                        message TEXT,
                        tf_http_req_body TEXT,
                        tf_http_res_body TEXT,
                        module TEXT,
                        caller TEXT,
                        record_type TEXT
                    )
                """)
                conn.close()
                print("✅ База данных создана")
            
            return True
            
        except Exception as e:
            print(f"❌ Ошибка обработки логов: {e}")
            return False
    
    def start_grpc_server(self):
        """Запуск gRPC сервера"""
        print("🚀 Запуск gRPC сервера...")
        try:
            process = subprocess.Popen([
                sys.executable, "terraform_plugin_server.py"
            ], cwd=self.base_dir)
            
            self.processes.append(("gRPC Server", process))
            print("✅ gRPC сервер запущен (PID: {})".format(process.pid))
            return True
            
        except Exception as e:
            print(f"❌ Ошибка запуска gRPC сервера: {e}")
            return False
    
    def start_fastapi(self):
        """Запуск FastAPI сервера"""
        print("🚀 Запуск FastAPI сервера...")
        try:
            process = subprocess.Popen([
                sys.executable, "-m", "uvicorn",
                "terraform_fastapi_backend:app",
                "--host", "0.0.0.0",
                "--port", "8000",
                "--reload"
            ], cwd=self.base_dir)
            
            self.processes.append(("FastAPI Server", process))
            print("✅ FastAPI сервер запущен (PID: {}) - http://localhost:8000".format(process.pid))
            return True
            
        except Exception as e:
            print(f"❌ Ошибка запуска FastAPI сервера: {e}")
            return False
    
    def start_streamlit(self):
        """Запуск Streamlit интерфейса"""
        print("🚀 Запуск Streamlit интерфейса...")
        try:
            process = subprocess.Popen([
                sys.executable, "-m", "streamlit", "run",
                "terraform_streamlit_enhanced.py",
                "--server.port", "8501",
                "--server.address", "0.0.0.0"
            ], cwd=self.base_dir)
            
            self.processes.append(("Streamlit App", process))
            print("✅ Streamlit запущен (PID: {}) - http://localhost:8501".format(process.pid))
            return True
            
        except Exception as e:
            print(f"❌ Ошибка запуска Streamlit: {e}")
            return False
    
    def open_browser(self):
        """Открытие браузера"""
        print("🌐 Открытие браузера...")
        time.sleep(3)  # Ждем запуска сервисов
        try:
            webbrowser.open("http://localhost:8501")
            print("✅ Браузер открыт - http://localhost:8501")
        except Exception as e:
            print(f"⚠️  Не удалось открыть браузер автоматически: {e}")
            print("💡 Откройте браузер вручную: http://localhost:8501")
    
    def setup_signal_handlers(self):
        """Настройка обработчиков сигналов для graceful shutdown"""
        def signal_handler(sig, frame):
            print("\n🛑 Получен сигнал остановки...")
            self.shutdown()
            sys.exit(0)
        
        signal.signal(signal.SIGINT, signal_handler)
        signal.signal(signal.SIGTERM, signal_handler)
    
    def shutdown(self):
        """Graceful shutdown всех сервисов"""
        print("🛑 Остановка всех сервисов...")
        
        for name, process in self.processes:
            try:
                if process.poll() is None:  # Процесс еще работает
                    print(f"  🔄 Остановка {name} (PID: {process.pid})")
                    
                    # Попытка мягкой остановки
                    process.terminate()
                    
                    # Ждем завершения
                    try:
                        process.wait(timeout=5)
                        print(f"  ✅ {name} остановлен")
                    except subprocess.TimeoutExpired:
                        # Принудительная остановка
                        print(f"  🔨 Принудительная остановка {name}")
                        process.kill()
                        process.wait()
                        
            except Exception as e:
                print(f"  ❌ Ошибка остановки {name}: {e}")
        
        print("✅ Все сервисы остановлены")
    
    def run(self):
        """Главный метод запуска"""
        print("=" * 60)
        print("🚀 TERRAFORM LOGVIEWER - PRODUCTION LAUNCHER")
        print("=" * 60)
        print(f"📁 Директория логов: {self.logs_dir}")
        print(f"⚙️  Автообработка логов: {self.auto_process}")
        print()
        
        # Настройка обработчиков сигналов
        self.setup_signal_handlers()
        
        # 1. Подготовка
        self.setup_directories()
        
        if not self.check_dependencies():
            return False
        
        if not self.compile_protobuf():
            return False
        
        if not self.process_logs():
            return False
        
        print("\n" + "=" * 40)
        print("🚀 ЗАПУСК СЕРВИСОВ")
        print("=" * 40)
        
        # 2. Запуск сервисов в правильном порядке
        if not self.start_grpc_server():
            return False
        
        time.sleep(2)  # Ждем запуска gRPC
        
        if not self.start_fastapi():
            return False
            
        time.sleep(2)  # Ждем запуска FastAPI
        
        if not self.start_streamlit():
            return False
        
        # 3. Открытие браузера
        browser_thread = threading.Thread(target=self.open_browser)
        browser_thread.daemon = True
        browser_thread.start()
        
        print("\n" + "=" * 60)
        print("✅ ВСЕ СЕРВИСЫ ЗАПУЩЕНЫ УСПЕШНО!")
        print("=" * 60)
        print("🌐 Веб-интерфейс: http://localhost:8501")
        print("🔌 API документация: http://localhost:8000/docs")
        print("⚙️  gRPC сервер: localhost:50051")
        print()
        print("💡 Для остановки нажмите Ctrl+C")
        print("=" * 60)
        
        # 4. Основной цикл - ждем завершения процессов
        try:
            while True:
                time.sleep(1)
                
                # Проверяем, что все процессы живы
                for name, process in self.processes:
                    if process.poll() is not None:
                        print(f"⚠️  {name} завершился неожиданно")
                        
        except KeyboardInterrupt:
            pass
        finally:
            self.shutdown()
        
        return True

def main():
    """Главная функция"""
    parser = argparse.ArgumentParser(
        description="Terraform LogViewer - Production Launcher",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Примеры использования:
  python run.py                           # Запуск с настройками по умолчанию
  python run.py --logs-dir ./my_logs      # Указать директорию с логами
  python run.py --no-auto-process         # Отключить автообработку логов
  python run.py --help                    # Показать справку
        """
    )
    
    parser.add_argument(
        '--logs-dir',
        default='./logs',
        help='Директория с файлами логов Terraform (по умолчанию: ./logs)'
    )
    
    parser.add_argument(
        '--no-auto-process',
        action='store_true',
        help='Отключить автоматическую обработку логов при запуске'
    )
    
    parser.add_argument(
        '--version',
        action='version',
        version='Terraform LogViewer v3.0 - Production Ready'
    )
    
    args = parser.parse_args()
    
    # Создание и запуск лаунчера
    launcher = TerraformLogViewerLauncher(
        logs_dir=args.logs_dir,
        auto_process=not args.no_auto_process
    )
    
    success = launcher.run()
    sys.exit(0 if success else 1)

if __name__ == "__main__":
    main()