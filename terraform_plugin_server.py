"""
Terraform LogViewer - gRPC Plugin Server
gRPC-сервер для расширенной обработки логов Terraform
Хакатон Т1 - Контрольная точка #3: Расширяемость и плагины

Функции плагина:
- Фильтрация по регулярным выражениям
- Агрегация статистики
- Экспорт в различные форматы

Требования:
pip install grpcio grpcio-tools pandas openpyxl

Компиляция protobuf:
python -m grpc_tools.protoc --python_out=. --grpc_python_out=. --proto_path=. terraform_log_plugin.proto

Запуск:
python terraform_plugin_server.py
"""

import grpc
from concurrent import futures
import time
import re
import json
import pandas as pd
import io
from typing import List, Dict

# Импорт сгенерированных protobuf файлов
import terraform_log_plugin_pb2
import terraform_log_plugin_pb2_grpc

class TerraformLogProcessor(terraform_log_plugin_pb2_grpc.TerraformLogProcessorServicer):
    """
    Реализация gRPC сервиса для обработки логов Terraform
    """
    
    def FilterByPattern(self, request, context):
        """
        Фильтрация логов по регулярному выражению
        """
        try:
            print(f"🔍 Получен запрос фильтрации: pattern='{request.pattern}', field='{request.filter_field}'")
            print(f"📊 Количество логов для обработки: {len(request.logs)}")
            
            filtered_logs = []
            pattern = request.pattern
            field = request.filter_field or "message"
            
            # Компилируем регулярное выражение
            flags = 0 if request.case_sensitive else re.IGNORECASE
            try:
                regex = re.compile(pattern, flags)
            except re.error as e:
                return terraform_log_plugin_pb2.FilterResponse(
                    filtered_logs=[],
                    total_matched=0,
                    status="ERROR",
                    error_message=f"Неверное регулярное выражение: {e}"
                )
            
            # Фильтруем записи
            for log_entry in request.logs:
                field_value = getattr(log_entry, field, "")
                if regex.search(field_value):
                    filtered_logs.append(log_entry)
            
            print(f"✅ Отфильтровано записей: {len(filtered_logs)}")
            
            return terraform_log_plugin_pb2.FilterResponse(
                filtered_logs=filtered_logs,
                total_matched=len(filtered_logs),
                status="SUCCESS",
                error_message=""
            )
            
        except Exception as e:
            print(f"❌ Ошибка фильтрации: {e}")
            return terraform_log_plugin_pb2.FilterResponse(
                filtered_logs=[],
                total_matched=0,
                status="ERROR",
                error_message=str(e)
            )
    
    def GetStatistics(self, request, context):
        """
        Получение статистики по логам
        """
        try:
            print(f"📈 Получен запрос статистики для {len(request.logs)} записей")
            
            statistics = {}
            
            # Группировка по указанным полям
            for field in request.group_by_fields or ["level"]:
                field_stats = {}
                
                for log_entry in request.logs:
                    field_value = getattr(log_entry, field, "UNKNOWN")
                    if field_value in field_stats:
                        field_stats[field_value] += 1
                    else:
                        field_stats[field_value] = 1
                
                # Добавляем в общую статистику с префиксом поля
                for key, count in field_stats.items():
                    statistics[f"{field}_{key}"] = count
            
            # Общие метрики
            statistics["total_records"] = len(request.logs)
            statistics["unique_tf_req_ids"] = len(set(log.tf_req_id for log in request.logs if log.tf_req_id))
            
            print(f"✅ Сгенерирована статистика: {len(statistics)} метрик")
            
            return terraform_log_plugin_pb2.StatisticsResponse(
                statistics=statistics,
                status="SUCCESS"
            )
            
        except Exception as e:
            print(f"❌ Ошибка статистики: {e}")
            return terraform_log_plugin_pb2.StatisticsResponse(
                statistics={},
                status="ERROR"
            )
    
    def ExportLogs(self, request, context):
        """
        Экспорт логов в различные форматы
        """
        try:
            print(f"💾 Экспорт {len(request.logs)} записей в формат {request.format}")
            
            # Преобразуем protobuf логи в pandas DataFrame
            data = []
            for log_entry in request.logs:
                data.append({
                    'line_number': log_entry.line_number,
                    'timestamp': log_entry.timestamp,
                    'level': log_entry.level,
                    'section': log_entry.section,
                    'tf_req_id': log_entry.tf_req_id,
                    'tf_resource_type': log_entry.tf_resource_type,
                    'message': log_entry.message,
                    'module': log_entry.module,
                    'record_type': log_entry.record_type
                })
            
            df = pd.DataFrame(data)
            
            # Экспорт в зависимости от формата
            if request.format.lower() == "json":
                content = df.to_json(orient='records', indent=2).encode('utf-8')
                content_type = "application/json"
                filename = request.filename or "terraform_logs.json"
                
            elif request.format.lower() == "csv":
                content = df.to_csv(index=False).encode('utf-8')
                content_type = "text/csv"
                filename = request.filename or "terraform_logs.csv"
                
            elif request.format.lower() == "xlsx":
                buffer = io.BytesIO()
                with pd.ExcelWriter(buffer, engine='openpyxl') as writer:
                    df.to_excel(writer, index=False, sheet_name='Terraform_Logs')
                content = buffer.getvalue()
                content_type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                filename = request.filename or "terraform_logs.xlsx"
                
            else:
                raise ValueError(f"Неподдерживаемый формат: {request.format}")
            
            print(f"✅ Экспорт завершен: {filename}, размер: {len(content)} байт")
            
            return terraform_log_plugin_pb2.ExportResponse(
                file_content=content,
                filename=filename,
                content_type=content_type,
                status="SUCCESS"
            )
            
        except Exception as e:
            print(f"❌ Ошибка экспорта: {e}")
            return terraform_log_plugin_pb2.ExportResponse(
                file_content=b"",
                filename="",
                content_type="",
                status=f"ERROR: {e}"
            )

def serve():
    """Запуск gRPC сервера"""
    print("🚀 Запуск Terraform LogViewer gRPC Plugin Server")
    print("=" * 60)
    
    # Создаем сервер
    server = grpc.server(futures.ThreadPoolExecutor(max_workers=10))
    terraform_log_plugin_pb2_grpc.add_TerraformLogProcessorServicer_to_server(
        TerraformLogProcessor(), server
    )
    
    # Настраиваем адрес и порт
    listen_addr = '[::]:50051'
    server.add_insecure_port(listen_addr)
    
    # Запускаем сервер
    server.start()
    print(f"✅ gRPC сервер запущен на {listen_addr}")
    print("📋 Доступные методы:")
    print("   • FilterByPattern - фильтрация по regex")
    print("   • GetStatistics - агрегация статистики")
    print("   • ExportLogs - экспорт в JSON/CSV/XLSX")
    print()
    print("🔄 Ожидание запросов...")
    print("Для остановки нажмите Ctrl+C")
    
    try:
        while True:
            time.sleep(86400)  # Спим сутки
    except KeyboardInterrupt:
        print("\n🛑 Получен сигнал остановки")
        server.stop(0)
        print("✅ gRPC сервер остановлен")

if __name__ == '__main__':
    serve()