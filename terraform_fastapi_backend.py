"""
Terraform LogViewer - FastAPI Backend с gRPC интеграцией
REST API сервер с поддержкой gRPC плагинов
Хакатон Т1 - Контрольная точка #3: Расширяемость и плагины

Новые эндпоинты:
- POST /api/plugin/filter - фильтрация через gRPC плагин
- POST /api/plugin/statistics - статистика через плагин
- POST /api/plugin/export - экспорт через плагин

Требования:
pip install fastapi uvicorn grpcio grpcio-tools

Запуск:
uvicorn terraform_fastapi_backend:app --reload --host 0.0.0.0 --port 8000
"""

from fastapi import FastAPI, HTTPException, Response
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import sqlite3
import pandas as pd
import grpc
from typing import List, Optional, Dict, Any
import json

# Импорт gRPC клиента
import terraform_log_plugin_pb2
import terraform_log_plugin_pb2_grpc

app = FastAPI(
    title="Terraform LogViewer API",
    description="REST API для работы с логами Terraform + gRPC плагины",
    version="3.0.0"
)

# CORS middleware для работы со Streamlit
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Модели данных
class SearchRequest(BaseModel):
    tf_resource_type: Optional[str] = None
    timestamp_from: Optional[str] = None
    timestamp_to: Optional[str] = None
    level: Optional[str] = None
    section: Optional[str] = None
    fulltext: Optional[str] = None
    tf_req_id: Optional[str] = None
    limit: int = 100
    offset: int = 0

class PluginFilterRequest(BaseModel):
    pattern: str
    filter_field: str = "message"
    case_sensitive: bool = False
    search_params: Optional[SearchRequest] = None

class PluginStatisticsRequest(BaseModel):
    group_by_fields: List[str] = ["level", "section"]
    search_params: Optional[SearchRequest] = None

class PluginExportRequest(BaseModel):
    format: str = "json"  # json, csv, xlsx
    filename: Optional[str] = None
    search_params: Optional[SearchRequest] = None

class TerraformLogAPI:
    """Класс для работы с базой данных логов"""
    
    def __init__(self, db_path: str = r"C:\Users\kiril\OneDrive\Рабочий стол\Parser\terraform_logs.db"):
        self.db_path = db_path
    
    def get_connection(self):
        """Получение соединения с БД"""
        return sqlite3.connect(self.db_path, check_same_thread=False)
    
    def search_logs(self, params: SearchRequest) -> List[Dict[str, Any]]:
        """Поиск логов по параметрам"""
        try:
            conn = self.get_connection()
            
            # Базовый запрос
            query = "SELECT * FROM terraform_logs WHERE 1=1"
            query_params = []
            
            # Добавляем условия поиска
            if params.tf_resource_type:
                query += " AND tf_resource_type = ?"
                query_params.append(params.tf_resource_type)
            
            if params.timestamp_from:
                query += " AND timestamp >= ?"
                query_params.append(params.timestamp_from)
                
            if params.timestamp_to:
                query += " AND timestamp <= ?"
                query_params.append(params.timestamp_to)
                
            if params.level:
                query += " AND level = ?"
                query_params.append(params.level)
                
            if params.section:
                query += " AND section = ?"
                query_params.append(params.section)
                
            if params.fulltext:
                query += " AND message LIKE ?"
                query_params.append(f"%{params.fulltext}%")
                
            if params.tf_req_id:
                query += " AND tf_req_id = ?"
                query_params.append(params.tf_req_id)
            
            query += f" ORDER BY line_number LIMIT {params.limit} OFFSET {params.offset}"
            
            df = pd.read_sql_query(query, conn, params=query_params)
            conn.close()
            
            return df.to_dict('records')
            
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Ошибка поиска в БД: {str(e)}")

# Инициализация API
log_api = TerraformLogAPI()

class GRPCClient:
    """gRPC клиент для взаимодействия с плагинами"""
    
    def __init__(self, server_address='localhost:50051'):
        self.server_address = server_address
    
    def get_channel(self):
        """Получение gRPC канала"""
        return grpc.insecure_channel(self.server_address)
    
    def create_log_entry(self, log_dict: Dict[str, Any]) -> terraform_log_plugin_pb2.LogEntry:
        """Создание protobuf LogEntry из словаря"""
        return terraform_log_plugin_pb2.LogEntry(
            line_number=log_dict.get('line_number', 0),
            timestamp=log_dict.get('timestamp', ''),
            level=log_dict.get('level', ''),
            section=log_dict.get('section', ''),
            tf_req_id=log_dict.get('tf_req_id', ''),
            tf_resource_type=log_dict.get('tf_resource_type', ''),
            message=log_dict.get('message', ''),
            tf_http_req_body=log_dict.get('tf_http_req_body', ''),
            tf_http_res_body=log_dict.get('tf_http_res_body', ''),
            module=log_dict.get('module', ''),
            caller=log_dict.get('caller', ''),
            record_type=log_dict.get('record_type', '')
        )
    
    def filter_logs(self, logs: List[Dict[str, Any]], pattern: str, 
                   filter_field: str = "message", case_sensitive: bool = False):
        """Фильтрация логов через gRPC плагин"""
        try:
            with self.get_channel() as channel:
                stub = terraform_log_plugin_pb2_grpc.TerraformLogProcessorStub(channel)
                
                # Преобразуем логи в protobuf формат
                log_entries = [self.create_log_entry(log) for log in logs]
                
                request = terraform_log_plugin_pb2.FilterRequest(
                    logs=log_entries,
                    pattern=pattern,
                    filter_field=filter_field,
                    case_sensitive=case_sensitive
                )
                
                response = stub.FilterByPattern(request)
                
                if response.status == "ERROR":
                    raise HTTPException(status_code=400, detail=response.error_message)
                
                # Преобразуем обратно в словари
                filtered_logs = []
                for log_entry in response.filtered_logs:
                    filtered_logs.append({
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
                
                return {
                    'filtered_logs': filtered_logs,
                    'total_matched': response.total_matched,
                    'status': response.status
                }
                
        except grpc.RpcError as e:
            raise HTTPException(
                status_code=503, 
                detail=f"gRPC плагин недоступен: {e.details()}"
            )
    
    def get_statistics(self, logs: List[Dict[str, Any]], group_by_fields: List[str]):
        """Получение статистики через gRPC плагин"""
        try:
            with self.get_channel() as channel:
                stub = terraform_log_plugin_pb2_grpc.TerraformLogProcessorStub(channel)
                
                log_entries = [self.create_log_entry(log) for log in logs]
                
                request = terraform_log_plugin_pb2.StatisticsRequest(
                    logs=log_entries,
                    group_by_fields=group_by_fields
                )
                
                response = stub.GetStatistics(request)
                
                return {
                    'statistics': dict(response.statistics),
                    'status': response.status
                }
                
        except grpc.RpcError as e:
            raise HTTPException(
                status_code=503, 
                detail=f"gRPC плагин недоступен: {e.details()}"
            )
    
    def export_logs(self, logs: List[Dict[str, Any]], format: str, filename: Optional[str] = None):
        """Экспорт логов через gRPC плагин"""
        try:
            with self.get_channel() as channel:
                stub = terraform_log_plugin_pb2_grpc.TerraformLogProcessorStub(channel)
                
                log_entries = [self.create_log_entry(log) for log in logs]
                
                request = terraform_log_plugin_pb2.ExportRequest(
                    logs=log_entries,
                    format=format,
                    filename=filename or f"terraform_logs.{format}"
                )
                
                response = stub.ExportLogs(request)
                
                if "ERROR" in response.status:
                    raise HTTPException(status_code=400, detail=response.status)
                
                return {
                    'file_content': response.file_content,
                    'filename': response.filename,
                    'content_type': response.content_type,
                    'status': response.status
                }
                
        except grpc.RpcError as e:
            raise HTTPException(
                status_code=503, 
                detail=f"gRPC плагин недоступен: {e.details()}"
            )

# Инициализация gRPC клиента
grpc_client = GRPCClient()

# ===============================
# REST API Endpoints
# ===============================

@app.get("/")
async def root():
    """Корневой эндпоинт"""
    return {
        "message": "Terraform LogViewer API v3.0",
        "features": ["SQLite storage", "gRPC plugins", "Advanced filtering"],
        "endpoints": ["/docs", "/api/search", "/api/plugin/*"]
    }

@app.post("/api/search")
async def search_logs(request: SearchRequest):
    """Базовый поиск логов"""
    try:
        logs = log_api.search_logs(request)
        return {
            "logs": logs,
            "count": len(logs),
            "status": "success"
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/plugin/filter")
async def plugin_filter_logs(request: PluginFilterRequest):
    """
    Фильтрация логов через gRPC плагин
    
    Пример использования:
    curl -X POST http://localhost:8000/api/plugin/filter \
         -H "Content-Type: application/json" \
         -d '{"pattern": "error.*timeout", "filter_field": "message"}'
    """
    try:
        # Получаем логи из БД (с учетом базовых фильтров если есть)
        search_params = request.search_params or SearchRequest()
        logs = log_api.search_logs(search_params)
        
        if not logs:
            return {"filtered_logs": [], "total_matched": 0, "status": "success"}
        
        # Фильтруем через gRPC плагин
        result = grpc_client.filter_logs(
            logs=logs,
            pattern=request.pattern,
            filter_field=request.filter_field,
            case_sensitive=request.case_sensitive
        )
        
        return result
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/plugin/statistics")
async def plugin_get_statistics(request: PluginStatisticsRequest):
    """
    Получение статистики через gRPC плагин
    
    Пример использования:
    curl -X POST http://localhost:8000/api/plugin/statistics \
         -H "Content-Type: application/json" \
         -d '{"group_by_fields": ["level", "section"]}'
    """
    try:
        # Получаем логи из БД
        search_params = request.search_params or SearchRequest(limit=10000)
        logs = log_api.search_logs(search_params)
        
        if not logs:
            return {"statistics": {}, "status": "success"}
        
        # Получаем статистику через gRPC плагин
        result = grpc_client.get_statistics(
            logs=logs,
            group_by_fields=request.group_by_fields
        )
        
        return result
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/plugin/export")
async def plugin_export_logs(request: PluginExportRequest):
    """
    Экспорт логов через gRPC плагин
    
    Пример использования:
    curl -X POST http://localhost:8000/api/plugin/export \
         -H "Content-Type: application/json" \
         -d '{"format": "csv", "filename": "filtered_logs.csv"}' \
         --output exported_logs.csv
    """
    try:
        # Получаем логи из БД
        search_params = request.search_params or SearchRequest(limit=10000)
        logs = log_api.search_logs(search_params)
        
        if not logs:
            raise HTTPException(status_code=404, detail="Нет данных для экспорта")
        
        # Экспортируем через gRPC плагин
        result = grpc_client.export_logs(
            logs=logs,
            format=request.format,
            filename=request.filename
        )
        
        # Возвращаем файл
        return Response(
            content=result['file_content'],
            media_type=result['content_type'],
            headers={"Content-Disposition": f"attachment; filename={result['filename']}"}
        )
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/plugin/status")
async def plugin_status():
    """Проверка статуса gRPC плагина"""
    try:
        # Пробуем подключиться к плагину
        with grpc_client.get_channel() as channel:
            # Простой тест соединения
            stub = terraform_log_plugin_pb2_grpc.TerraformLogProcessorStub(channel)
            
            # Тестовый запрос статистики с пустыми данными
            request = terraform_log_plugin_pb2.StatisticsRequest(logs=[], group_by_fields=[])
            response = stub.GetStatistics(request)
            
            return {
                "plugin_status": "available",
                "server_address": grpc_client.server_address,
                "test_response": response.status
            }
            
    except grpc.RpcError as e:
        return {
            "plugin_status": "unavailable",
            "server_address": grpc_client.server_address,
            "error": e.details()
        }

if __name__ == "__main__":
    import uvicorn
    print("🚀 Запуск Terraform LogViewer FastAPI Backend с gRPC поддержкой")
    print("📋 Доступные эндпоинты:")
    print("   • GET  / - информация об API")
    print("   • POST /api/search - базовый поиск")
    print("   • POST /api/plugin/filter - фильтрация через gRPC")
    print("   • POST /api/plugin/statistics - статистика через gRPC")
    print("   • POST /api/plugin/export - экспорт через gRPC")
    print("   • GET  /api/plugin/status - статус gRPC плагина")
    print("   • GET  /docs - Swagger UI документация")
    print()
    uvicorn.run(app, host="0.0.0.0", port=8000)