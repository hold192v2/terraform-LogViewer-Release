"""
Terraform LogViewer Parser v3.0 - С поддержкой SQLite
Парсер для логов Terraform с State Machine + Database интеграцией
Автор: [Ваша команда]
Дата: 02.10.2025

НОВЫЕ ВОЗМОЖНОСТИ в версии 3.0:
- Сохранение результатов парсинга в SQLite базу данных
- Индексы для быстрого поиска по всем ключевым полям
- API методы для многокритериального поиска
- Подготовка данных для веб-интерфейса
- Полнотекстовый поиск по сообщениям

Подготовка к контрольной точке #2: Поиск, фильтрация и визуализация
"""

import json
import re
import os
import sqlite3
from datetime import datetime
from typing import List, Dict, Any, Optional, Tuple
from enum import Enum
import csv

class TerraformState(Enum):
    """Состояния парсера для отслеживания секций Terraform"""
    INIT = "GENERAL"
    PLAN = "PLAN"
    APPLY = "APPLY"
    GENERAL = "GENERAL"

class TerraformLogParser:
    """
    Улучшенный парсер Terraform логов с SQLite интеграцией
    Версия 3.0: добавлена поддержка базы данных для быстрого поиска
    """
    
    def __init__(self):
        self.records: List[Dict[str, Any]] = []
        self.current_state = TerraformState.INIT
        self.state_transitions_log: List[Dict[str, Any]] = []
        self.db_connection: Optional[sqlite3.Connection] = None
        
        self.stats = {
            'total_records': 0,
            'json_records': 0,
            'text_records': 0,
            'plan_records': 0,
            'apply_records': 0,
            'general_records': 0,
            'with_req_id': 0,
            'heuristic_timestamp': 0,
            'heuristic_level': 0,
            'state_transitions': 0,
            'db_records_saved': 0,
        }
        
        # Предкомпилированные регулярные выражения
        self.timestamp_patterns = [
            re.compile(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})?'),
            re.compile(r'\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}(?:\.\d+)?'),
            re.compile(r'\d{2}/\d{2}/\d{4} \d{2}:\d{2}:\d{2}'),
            re.compile(r'\d{4}/\d{2}/\d{2} \d{2}:\d{2}:\d{2}')
        ]
        
        self.req_id_pattern = re.compile(r'tf_req_id["\s:]+([a-f0-9\-]{8,})')
        
        # State Machine паттерны
        self.state_patterns = {
            'plan_start': [
                re.compile(r'cli args.*terraform.*plan', re.IGNORECASE),
                re.compile(r'backend/local.*starting plan operation', re.IGNORECASE),
                re.compile(r'building graph.*walkplan', re.IGNORECASE),
                re.compile(r'terraform will perform the following actions', re.IGNORECASE),
                re.compile(r'refreshing state.*backend', re.IGNORECASE)
            ],
            'apply_start': [
                re.compile(r'cli args.*terraform.*apply', re.IGNORECASE),
                re.compile(r'backend/local.*starting apply operation', re.IGNORECASE),
                re.compile(r'building graph.*walkapply', re.IGNORECASE),
                re.compile(r'terraform apply.*starting', re.IGNORECASE)
            ],
            'plan_end': [
                re.compile(r'backend/local.*plan operation completed', re.IGNORECASE),
                re.compile(r'plan.*complete', re.IGNORECASE),
                re.compile(r'plan.*finished', re.IGNORECASE),
                re.compile(r'no changes.*infrastructure matches', re.IGNORECASE)
            ],
            'apply_end': [
                re.compile(r'backend/local.*apply operation completed', re.IGNORECASE),
                re.compile(r'apply complete.*resources', re.IGNORECASE),
                re.compile(r'apply.*finished', re.IGNORECASE)
            ]
        }
        
        self.level_keywords = {
            'ERROR': ['error', 'failed', 'failure', 'exception', 'fatal'],
            'WARN': ['warning', 'warn', 'deprecated', 'caution'],
            'DEBUG': ['debug', 'trace'],
            'INFO': ['info', 'created', 'updated', 'destroyed', 'complete']
        }

    def init_database(self, db_path: str = "terraform_logs.db") -> bool:
        """
        Инициализация SQLite базы данных с таблицами и индексами
        
        Args:
            db_path: Путь к файлу базы данных
            
        Returns:
            True если инициализация успешна
        """
        try:
            print(f"🗄️  Инициализация базы данных: {db_path}")
            
            # Удаляем старую БД если есть
            if os.path.exists(db_path):
                os.remove(db_path)
                print(f"🗑️  Удалена старая база данных")
            
            self.db_connection = sqlite3.connect(db_path)
            self.db_connection.row_factory = sqlite3.Row  # Для доступа к колонкам по имени
            
            cursor = self.db_connection.cursor()
            
            # Создаем основную таблицу логов
            cursor.execute('''
                CREATE TABLE terraform_logs (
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
                    record_type TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            
            # Создаем индексы для быстрого поиска
            indexes = [
                "CREATE INDEX idx_timestamp ON terraform_logs(timestamp)",
                "CREATE INDEX idx_tf_req_id ON terraform_logs(tf_req_id)",
                "CREATE INDEX idx_level ON terraform_logs(level)",
                "CREATE INDEX idx_section ON terraform_logs(section)",
                "CREATE INDEX idx_tf_resource_type ON terraform_logs(tf_resource_type)",
                "CREATE INDEX idx_module ON terraform_logs(module)",
                "CREATE INDEX idx_line_number ON terraform_logs(line_number)"
            ]
            
            for index_sql in indexes:
                cursor.execute(index_sql)
            
            # Создаем таблицу переходов состояний для анализа
            cursor.execute('''
                CREATE TABLE state_transitions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    line_number INTEGER,
                    from_state TEXT,
                    to_state TEXT,
                    trigger_message TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            
            cursor.execute("CREATE INDEX idx_state_line ON state_transitions(line_number)")
            
            self.db_connection.commit()
            print(f"✅ База данных инициализирована с индексами")
            return True
            
        except Exception as e:
            print(f"❌ Ошибка инициализации БД: {e}")
            return False

    def save_to_database(self) -> bool:
        """
        Сохранение всех распарсенных записей в SQLite
        
        Returns:
            True если сохранение успешно
        """
        if not self.db_connection:
            print("❌ База данных не инициализирована")
            return False
            
        try:
            print(f"💾 Сохранение {len(self.records)} записей в базу данных...")
            
            cursor = self.db_connection.cursor()
            
            # Подготавливаем данные для вставки
            records_data = []
            for record in self.records:
                record_tuple = (
                    record['line_number'],
                    record['timestamp'],
                    record['level'],
                    record['section'],
                    record.get('tf_req_id'),
                    record.get('tf_resource_type'),
                    record['message'],
                    record.get('tf_http_req_body'),
                    record.get('tf_http_res_body'),
                    record.get('module', ''),
                    record.get('caller', ''),
                    record['record_type']
                )
                records_data.append(record_tuple)
            
            # Массовая вставка записей
            cursor.executemany('''
                INSERT INTO terraform_logs (
                    line_number, timestamp, level, section, tf_req_id,
                    tf_resource_type, message, tf_http_req_body, tf_http_res_body,
                    module, caller, record_type
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', records_data)
            
            # Сохраняем переходы состояний
            transitions_data = []
            for transition in self.state_transitions_log:
                transition_tuple = (
                    transition['line_number'],
                    transition['from_state'],
                    transition['to_state'],
                    transition['trigger_message']
                )
                transitions_data.append(transition_tuple)
            
            cursor.executemany('''
                INSERT INTO state_transitions (
                    line_number, from_state, to_state, trigger_message
                ) VALUES (?, ?, ?, ?)
            ''', transitions_data)
            
            self.db_connection.commit()
            self.stats['db_records_saved'] = len(records_data)
            
            print(f"✅ Сохранено записей: {len(records_data)}")
            print(f"✅ Сохранено переходов состояний: {len(transitions_data)}")
            
            return True
            
        except Exception as e:
            print(f"❌ Ошибка сохранения в БД: {e}")
            return False

    def search_records(
        self,
        tf_resource_type: Optional[str] = None,
        timestamp_from: Optional[str] = None,
        timestamp_to: Optional[str] = None,
        level: Optional[str] = None,
        section: Optional[str] = None,
        fulltext: Optional[str] = None,
        tf_req_id: Optional[str] = None,
        limit: int = 100
    ) -> List[Dict[str, Any]]:
        """
        Многокритериальный поиск по базе данных
        
        Args:
            tf_resource_type: Тип ресурса Terraform
            timestamp_from: Начало временного диапазона
            timestamp_to: Конец временного диапазона
            level: Уровень логирования
            section: Секция (PLAN/APPLY/GENERAL)
            fulltext: Полнотекстовый поиск по сообщению
            tf_req_id: Идентификатор запроса
            limit: Максимальное количество результатов
            
        Returns:
            Список найденных записей
        """
        if not self.db_connection:
            print("❌ База данных не подключена")
            return []
        
        try:
            cursor = self.db_connection.cursor()
            
            # Строим SQL запрос динамически
            where_conditions = []
            params = []
            
            if tf_resource_type:
                where_conditions.append("tf_resource_type = ?")
                params.append(tf_resource_type)
                
            if timestamp_from:
                where_conditions.append("timestamp >= ?")
                params.append(timestamp_from)
                
            if timestamp_to:
                where_conditions.append("timestamp <= ?")
                params.append(timestamp_to)
                
            if level:
                where_conditions.append("level = ?")
                params.append(level)
                
            if section:
                where_conditions.append("section = ?")
                params.append(section)
                
            if fulltext:
                where_conditions.append("message LIKE ?")
                params.append(f"%{fulltext}%")
                
            if tf_req_id:
                where_conditions.append("tf_req_id = ?")
                params.append(tf_req_id)
            
            # Формируем финальный запрос
            base_query = "SELECT * FROM terraform_logs"
            if where_conditions:
                base_query += " WHERE " + " AND ".join(where_conditions)
            base_query += " ORDER BY line_number LIMIT ?"
            params.append(limit)
            
            print(f"🔍 SQL: {base_query}")
            print(f"🔍 Параметры: {params}")
            
            cursor.execute(base_query, params)
            rows = cursor.fetchall()
            
            # Конвертируем в список словарей
            results = []
            for row in rows:
                record = dict(row)
                results.append(record)
            
            print(f"✅ Найдено записей: {len(results)}")
            return results
            
        except Exception as e:
            print(f"❌ Ошибка поиска: {e}")
            return []

    def get_grouped_by_req_id(self, tf_req_id: str) -> List[Dict[str, Any]]:
        """
        Получить все записи с определенным tf_req_id (группировка запросов)
        
        Args:
            tf_req_id: Идентификатор запроса
            
        Returns:
            Список всех связанных записей
        """
        return self.search_records(tf_req_id=tf_req_id, limit=1000)

    def get_unique_resource_types(self) -> List[str]:
        """Получить список всех уникальных tf_resource_type для dropdown"""
        if not self.db_connection:
            return []
        
        try:
            cursor = self.db_connection.cursor()
            cursor.execute('''
                SELECT DISTINCT tf_resource_type 
                FROM terraform_logs 
                WHERE tf_resource_type IS NOT NULL 
                ORDER BY tf_resource_type
            ''')
            
            results = cursor.fetchall()
            return [row[0] for row in results]
            
        except Exception as e:
            print(f"❌ Ошибка получения типов ресурсов: {e}")
            return []

    def get_database_stats(self) -> Dict[str, Any]:
        """Получить статистику по базе данных"""
        if not self.db_connection:
            return {}
        
        try:
            cursor = self.db_connection.cursor()
            
            stats = {}
            
            # Общее количество записей
            cursor.execute("SELECT COUNT(*) FROM terraform_logs")
            stats['total_records'] = cursor.fetchone()[0]
            
            # Количество по секциям
            cursor.execute('''
                SELECT section, COUNT(*) 
                FROM terraform_logs 
                GROUP BY section
            ''')
            sections = cursor.fetchall()
            stats['sections'] = {section: count for section, count in sections}
            
            # Количество по уровням
            cursor.execute('''
                SELECT level, COUNT(*) 
                FROM terraform_logs 
                GROUP BY level
            ''')
            levels = cursor.fetchall()
            stats['levels'] = {level: count for level, count in levels}
            
            # Количество с tf_req_id
            cursor.execute('''
                SELECT COUNT(*) 
                FROM terraform_logs 
                WHERE tf_req_id IS NOT NULL
            ''')
            stats['with_req_id'] = cursor.fetchone()[0]
            
            # Временной диапазон
            cursor.execute('''
                SELECT MIN(timestamp), MAX(timestamp) 
                FROM terraform_logs
            ''')
            time_range = cursor.fetchone()
            stats['time_range'] = {
                'from': time_range[0],
                'to': time_range[1]
            }
            
            return stats
            
        except Exception as e:
            print(f"❌ Ошибка получения статистики БД: {e}")
            return {}

    # ===============================
    # Все остальные методы парсера остаются без изменений
    # ===============================

    def parse_file(self, filepath: str) -> List[Dict[str, Any]]:
        """Основной метод парсинга файла с State Machine"""
        print(f"🔄 Начинаем парсинг файла с State Machine: {filepath}")
        print(f"📊 Начальное состояние: {self.current_state.value}")
        
        if not os.path.exists(filepath):
            raise FileNotFoundError(f"Файл не найден: {filepath}")
        
        with open(filepath, 'r', encoding='utf-8') as f:
            line_number = 0
            for line in f:
                line_number += 1
                line = line.strip()
                
                if not line:
                    continue
                    
                try:
                    record = json.loads(line)
                    self._parse_json_record_with_state(record, line_number)
                    self.stats['json_records'] += 1
                except json.JSONDecodeError:
                    self._parse_text_line_with_state(line, line_number)
                    self.stats['text_records'] += 1
                
                self.stats['total_records'] += 1
        
        self._calculate_final_stats()
        print(f"✅ Парсинг завершен: {self.stats['total_records']} записей")
        print(f"🔄 Переходов состояний: {self.stats['state_transitions']}")
        return self.records

    def _detect_state_transition(self, message: str) -> TerraformState:
        """Определяет новое состояние на основе сообщения"""
        for pattern in self.state_patterns['plan_start']:
            if pattern.search(message):
                return TerraformState.PLAN
                
        for pattern in self.state_patterns['apply_start']:
            if pattern.search(message):
                return TerraformState.APPLY
                
        if self.current_state == TerraformState.PLAN:
            for pattern in self.state_patterns['plan_end']:
                if pattern.search(message):
                    return TerraformState.GENERAL
                    
        if self.current_state == TerraformState.APPLY:
            for pattern in self.state_patterns['apply_end']:
                if pattern.search(message):
                    return TerraformState.GENERAL
        
        return self.current_state

    def _update_state(self, new_state: TerraformState, line_number: int, message: str):
        """Обновляет состояние парсера и логирует переход"""
        if new_state != self.current_state:
            transition = {
                'line_number': line_number,
                'from_state': self.current_state.value,
                'to_state': new_state.value,
                'trigger_message': message[:100] + '...' if len(message) > 100 else message
            }
            self.state_transitions_log.append(transition)
            self.stats['state_transitions'] += 1
            
            print(f"🔄 State: {self.current_state.value} → {new_state.value} (line {line_number})")
            self.current_state = new_state

    def _parse_json_record_with_state(self, record: Dict[str, Any], line_number: int):
        """Парсинг JSON записи с учетом состояний"""
        message = record.get('@message', record.get('message', ''))
        
        new_state = self._detect_state_transition(message)
        self._update_state(new_state, line_number, message)
        
        parsed = {
            'line_number': line_number,
            'timestamp': self._extract_timestamp(record),
            'level': self._extract_level(record),
            'message': message,
            'section': self.current_state.value,
            'tf_req_id': self._extract_req_id(record),
            'tf_resource_type': record.get('tf_resource_type'),
            'tf_http_req_body': record.get('tf_http_req_body'),
            'tf_http_res_body': record.get('tf_http_res_body'),
            'module': record.get('@module', ''),
            'caller': record.get('@caller', ''),
            'record_type': 'JSON',
            'raw_data': json.dumps(record, ensure_ascii=False)
        }
        
        self.records.append(parsed)

    def _parse_text_line_with_state(self, line: str, line_number: int):
        """Парсинг текстовой строки с учетом состояний"""
        new_state = self._detect_state_transition(line)
        self._update_state(new_state, line_number, line)
        
        parsed = {
            'line_number': line_number,
            'timestamp': self._extract_timestamp_from_text(line),
            'level': self._extract_level_from_text(line),
            'message': line,
            'section': self.current_state.value,
            'tf_req_id': self._extract_req_id_from_text(line),
            'tf_resource_type': None,
            'tf_http_req_body': None,
            'tf_http_res_body': None,
            'module': '',
            'caller': '',
            'record_type': 'TEXT',
            'raw_data': line
        }
        
        self.records.append(parsed)

    # Остальные методы (_extract_timestamp, _extract_level и т.д.) остаются без изменений
    # ... (копируем из предыдущей версии)

    def _extract_timestamp(self, record: Dict[str, Any]) -> str:
        if '@timestamp' in record and record['@timestamp']:
            return record['@timestamp']
        if 'timestamp' in record and record['timestamp']:
            return record['timestamp']
        
        message = str(record.get('@message', record.get('message', '')))
        timestamp = self._extract_timestamp_from_text(message)
        
        if timestamp != datetime.now().isoformat()[:19]:
            self.stats['heuristic_timestamp'] += 1
            
        return timestamp

    def _extract_timestamp_from_text(self, text: str) -> str:
        for pattern in self.timestamp_patterns:
            match = pattern.search(text)
            if match:
                return match.group(0)
        
        return datetime.now().isoformat()[:19]

    def _extract_level(self, record: Dict[str, Any]) -> str:
        if '@level' in record and record['@level']:
            return record['@level'].upper()
        if 'level' in record and record['level']:
            return str(record['level']).upper()
        
        message = str(record.get('@message', record.get('message', '')))
        level = self._extract_level_from_text(message)
        
        if level != 'INFO':
            self.stats['heuristic_level'] += 1
            
        return level

    def _extract_level_from_text(self, text: str) -> str:
        text_lower = text.lower()
        
        for level, keywords in self.level_keywords.items():
            if any(keyword in text_lower for keyword in keywords):
                return level
        
        return 'INFO'

    def _extract_req_id(self, record: Dict[str, Any]) -> str:
        req_id = record.get('tf_req_id')
        if req_id:
            self.stats['with_req_id'] += 1
            return req_id
        
        message = str(record.get('@message', ''))
        return self._extract_req_id_from_text(message)

    def _extract_req_id_from_text(self, text: str) -> str:
        match = self.req_id_pattern.search(text)
        if match:
            self.stats['with_req_id'] += 1
            return match.group(1)
        return None

    def _calculate_final_stats(self):
        for record in self.records:
            section = record['section']
            if section == 'PLAN':
                self.stats['plan_records'] += 1
            elif section == 'APPLY':
                self.stats['apply_records'] += 1
            else:
                self.stats['general_records'] += 1

    def print_statistics(self):
        """Вывод расширенной статистики с БД"""
        print("\n📊 СТАТИСТИКА ПАРСИНГА v3.0 (SQLite Integration)")
        print("=" * 70)
        print(f"Всего записей: {self.stats['total_records']}")
        print(f"JSON записей: {self.stats['json_records']}")
        print(f"Текстовых записей: {self.stats['text_records']}")
        print(f"Сохранено в БД: {self.stats['db_records_saved']}")
        print(f"С tf_req_id: {self.stats['with_req_id']}")
        print(f"Timestamp найден эвристически: {self.stats['heuristic_timestamp']}")
        print(f"Level найден эвристически: {self.stats['heuristic_level']}")
        print(f"Переходов состояний: {self.stats['state_transitions']}")
        print()
        
        total = self.stats['total_records']
        if total > 0:
            plan_percent = (self.stats['plan_records'] / total * 100)
            apply_percent = (self.stats['apply_records'] / total * 100)
            general_percent = (self.stats['general_records'] / total * 100)
            
            print("🎯 Распределение по секциям:")
            print(f"  PLAN: {self.stats['plan_records']} ({plan_percent:.1f}%)")
            print(f"  APPLY: {self.stats['apply_records']} ({apply_percent:.1f}%)")
            print(f"  GENERAL: {self.stats['general_records']} ({general_percent:.1f}%)")

    def close_database(self):
        """Закрытие соединения с базой данных"""
        if self.db_connection:
            self.db_connection.close()
            print("🗄️  База данных закрыта")


def main():
    """
    Демонстрация парсера v3.0 с SQLite интеграцией
    """
    print("🚀 TERRAFORM LOGVIEWER PARSER v3.0 (SQLite Integration)")
    print("=" * 70)
    print("Хакатон Т1 - Подготовка к контрольной точке #2")
    print("🗄️  Новая функция: Сохранение в SQLite для быстрого поиска")
    print("=" * 70)
    
    parser = TerraformLogParser()
    log_file_path = r"C:\Users\kiril\OneDrive\Рабочий стол\Parser\log 1.json"
    db_path = r"C:\Users\kiril\OneDrive\Рабочий стол\Parser\terraform_logs.db"
    
    try:
        # Шаг 1: Инициализация базы данных
        if not parser.init_database(db_path):
            print("❌ Не удалось инициализировать базу данных")
            return
        
        # Шаг 2: Парсинг файла
        records = parser.parse_file(log_file_path)
        
        # Шаг 3: Сохранение в базу данных
        if parser.save_to_database():
            print("✅ Данные успешно сохранены в SQLite")
        
        # Шаг 4: Демонстрация поиска
        print("\n🔍 ДЕМОНСТРАЦИЯ ПОИСКА:")
        print("-" * 50)
        
        # Поиск по уровню ERROR
        error_records = parser.search_records(level="ERROR", limit=5)
        print(f"📋 Найдено ERROR записей: {len(error_records)}")
        
        # Поиск по секции PLAN
        plan_records = parser.search_records(section="PLAN", limit=5)
        print(f"📋 Найдено PLAN записей: {len(plan_records)}")
        
        # Полнотекстовый поиск
        fulltext_results = parser.search_records(fulltext="HTTP", limit=5)
        print(f"📋 Найдено записей с 'HTTP': {len(fulltext_results)}")
        
        # Получение уникальных типов ресурсов
        resource_types = parser.get_unique_resource_types()
        print(f"📋 Уникальных типов ресурсов: {len(resource_types)}")
        if resource_types:
            print(f"    Примеры: {resource_types[:3]}")
        
        # Статистика по базе данных
        db_stats = parser.get_database_stats()
        print(f"\n📊 СТАТИСТИКА БАЗЫ ДАННЫХ:")
        print(f"  Всего записей в БД: {db_stats.get('total_records', 0)}")
        print(f"  Временной диапазон: {db_stats.get('time_range', {}).get('from', 'N/A')} - {db_stats.get('time_range', {}).get('to', 'N/A')}")
        
        # Выводим общую статистику
        parser.print_statistics()
        
        print(f"\n🎯 РЕЗУЛЬТАТЫ v3.0:")
        print(f"✅ База данных: {db_path}")
        print(f"✅ Готов к веб-интерфейсу!")
        print(f"✅ API методы поиска реализованы")
        print(f"✅ Индексы созданы для быстрого поиска")
        
    except Exception as e:
        print(f"❌ Ошибка: {e}")
    finally:
        parser.close_database()


if __name__ == "__main__":
    main()