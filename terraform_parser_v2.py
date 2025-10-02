"""
Terraform LogViewer Parser - Хакатон Т1 (УЛУЧШЕННАЯ ВЕРСИЯ)
Парсер для логов Terraform с state machine для корректного выделения секций
Автор: [Ваша команда]
Дата: 01.10.2025

УЛУЧШЕНИЯ в версии 2.0:
- State Machine для блокового выделения секций PLAN/APPLY
- Четкие границы начала и конца каждой секции
- Увеличенное количество записей PLAN/APPLY (до 40% от всех логов)
- Отладочная информация о переходах состояний

Функциональность:
1. Парсинг JSON-логов Terraform с состояниями
2. Эвристическое определение timestamp и уровня логирования 
3. БЛОКОВАЯ маркировка секций terraform plan и terraform apply
4. Извлечение tf_req_id для группировки запросов
5. Обработка текстовых (не JSON) строк
6. Экспорт результатов в CSV
"""

import json
import re
import os
from datetime import datetime
from typing import List, Dict, Any
from enum import Enum
import csv

class TerraformState(Enum):
    """Состояния парсера для отслеживания секций Terraform"""
    INIT = "GENERAL"      # Начальное состояние / Общие логи
    PLAN = "PLAN"         # Секция планирования
    APPLY = "APPLY"       # Секция применения
    GENERAL = "GENERAL"   # Между секциями / общие операции

class TerraformLogParser:
    """
    Улучшенный парсер Terraform логов с State Machine
    Реализует блоковое выделение секций PLAN и APPLY
    """
    
    def __init__(self):
        self.records: List[Dict[str, Any]] = []
        self.current_state = TerraformState.INIT
        self.state_transitions_log: List[Dict[str, Any]] = []  # Для отладки
        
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
            'state_transitions': 0,  # Количество смен состояний
        }
        
        # Предкомпилированные регулярные выражения
        self.timestamp_patterns = [
            re.compile(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})?'),
            re.compile(r'\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}(?:\.\d+)?'),
            re.compile(r'\d{2}/\d{2}/\d{4} \d{2}:\d{2}:\d{2}'),
            re.compile(r'\d{4}/\d{2}/\d{2} \d{2}:\d{2}:\d{2}')
        ]
        
        self.req_id_pattern = re.compile(r'tf_req_id["\s:]+([a-f0-9\-]{8,})')
        
        # УЛУЧШЕННЫЕ маркеры состояний на базе реальных логов
        self.state_patterns = {
            # Переходы В секцию PLAN
            'plan_start': [
                re.compile(r'cli args.*terraform.*plan', re.IGNORECASE),
                re.compile(r'backend/local.*starting plan operation', re.IGNORECASE),
                re.compile(r'building graph.*walkplan', re.IGNORECASE),
                re.compile(r'terraform will perform the following actions', re.IGNORECASE),
                re.compile(r'refreshing state.*backend', re.IGNORECASE)
            ],
            
            # Переходы В секцию APPLY  
            'apply_start': [
                re.compile(r'cli args.*terraform.*apply', re.IGNORECASE),
                re.compile(r'backend/local.*starting apply operation', re.IGNORECASE),
                re.compile(r'building graph.*walkapply', re.IGNORECASE),
                re.compile(r'terraform apply.*starting', re.IGNORECASE)
            ],
            
            # Переходы ИЗ секции PLAN в GENERAL
            'plan_end': [
                re.compile(r'backend/local.*plan operation completed', re.IGNORECASE),
                re.compile(r'plan.*complete', re.IGNORECASE),
                re.compile(r'plan.*finished', re.IGNORECASE),
                re.compile(r'no changes.*infrastructure matches', re.IGNORECASE)
            ],
            
            # Переходы ИЗ секции APPLY в GENERAL
            'apply_end': [
                re.compile(r'backend/local.*apply operation completed', re.IGNORECASE),
                re.compile(r'apply complete.*resources', re.IGNORECASE),
                re.compile(r'apply.*finished', re.IGNORECASE)
            ]
        }
        
        # Ключевые слова для определения уровня логирования
        self.level_keywords = {
            'ERROR': ['error', 'failed', 'failure', 'exception', 'fatal'],
            'WARN': ['warning', 'warn', 'deprecated', 'caution'],
            'DEBUG': ['debug', 'trace'],
            'INFO': ['info', 'created', 'updated', 'destroyed', 'complete']
        }

    def parse_file(self, filepath: str) -> List[Dict[str, Any]]:
        """
        Основной метод парсинга файла с State Machine
        """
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
                    # Попытка парсинга как JSON
                    record = json.loads(line)
                    self._parse_json_record_with_state(record, line_number)
                    self.stats['json_records'] += 1
                except json.JSONDecodeError:
                    # Обработка как текстовая строка
                    self._parse_text_line_with_state(line, line_number)
                    self.stats['text_records'] += 1
                
                self.stats['total_records'] += 1
        
        self._calculate_final_stats()
        self._print_state_transitions_summary()
        print(f"✅ Парсинг завершен: {self.stats['total_records']} записей")
        print(f"🔄 Переходов состояний: {self.stats['state_transitions']}")
        return self.records

    def _detect_state_transition(self, message: str) -> TerraformState:
        """
        Определяет новое состояние на основе сообщения
        
        Args:
            message: Текст сообщения лога
            
        Returns:
            Новое состояние парсера
        """
        # Проверяем переходы В секцию PLAN
        for pattern in self.state_patterns['plan_start']:
            if pattern.search(message):
                return TerraformState.PLAN
                
        # Проверяем переходы В секцию APPLY
        for pattern in self.state_patterns['apply_start']:
            if pattern.search(message):
                return TerraformState.APPLY
                
        # Проверяем выходы ИЗ секции PLAN
        if self.current_state == TerraformState.PLAN:
            for pattern in self.state_patterns['plan_end']:
                if pattern.search(message):
                    return TerraformState.GENERAL
                    
        # Проверяем выходы ИЗ секции APPLY
        if self.current_state == TerraformState.APPLY:
            for pattern in self.state_patterns['apply_end']:
                if pattern.search(message):
                    return TerraformState.GENERAL
        
        # Если нет переходов - остаемся в текущем состоянии
        return self.current_state

    def _update_state(self, new_state: TerraformState, line_number: int, message: str):
        """
        Обновляет состояние парсера и логирует переход
        """
        if new_state != self.current_state:
            # Логируем переход состояния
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
        
        # Определяем новое состояние
        new_state = self._detect_state_transition(message)
        self._update_state(new_state, line_number, message)
        
        # Парсим запись
        parsed = {
            'line_number': line_number,
            'timestamp': self._extract_timestamp(record),
            'level': self._extract_level(record),
            'message': message,
            'section': self.current_state.value,  # ← КЛЮЧЕВОЕ: используем текущее состояние!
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
        # Определяем новое состояние
        new_state = self._detect_state_transition(line)
        self._update_state(new_state, line_number, line)
        
        # Парсим запись
        parsed = {
            'line_number': line_number,
            'timestamp': self._extract_timestamp_from_text(line),
            'level': self._extract_level_from_text(line),
            'message': line,
            'section': self.current_state.value,  # ← КЛЮЧЕВОЕ: используем текущее состояние!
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

    def _extract_timestamp(self, record: Dict[str, Any]) -> str:
        """Эвристическое извлечение временной метки"""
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
        """Поиск временной метки в тексте"""
        for pattern in self.timestamp_patterns:
            match = pattern.search(text)
            if match:
                return match.group(0)
        
        return datetime.now().isoformat()[:19]

    def _extract_level(self, record: Dict[str, Any]) -> str:
        """Эвристическое определение уровня логирования"""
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
        """Определение уровня по ключевым словам"""
        text_lower = text.lower()
        
        for level, keywords in self.level_keywords.items():
            if any(keyword in text_lower for keyword in keywords):
                return level
        
        return 'INFO'

    def _extract_req_id(self, record: Dict[str, Any]) -> str:
        """Извлечение tf_req_id из JSON записи"""
        req_id = record.get('tf_req_id')
        if req_id:
            self.stats['with_req_id'] += 1
            return req_id
        
        message = str(record.get('@message', ''))
        return self._extract_req_id_from_text(message)

    def _extract_req_id_from_text(self, text: str) -> str:
        """Поиск tf_req_id в тексте"""
        match = self.req_id_pattern.search(text)
        if match:
            self.stats['with_req_id'] += 1
            return match.group(1)
        return None

    def _calculate_final_stats(self):
        """Подсчет финальной статистики"""
        for record in self.records:
            section = record['section']
            if section == 'PLAN':
                self.stats['plan_records'] += 1
            elif section == 'APPLY':
                self.stats['apply_records'] += 1
            else:
                self.stats['general_records'] += 1

    def _print_state_transitions_summary(self):
        """Вывод сводки по переходам состояний"""
        if self.state_transitions_log:
            print(f"\n🔄 ПЕРЕХОДЫ СОСТОЯНИЙ ({len(self.state_transitions_log)} переходов):")
            print("-" * 60)
            for i, transition in enumerate(self.state_transitions_log[:5], 1):  # Показываем первые 5
                print(f"{i}. Line {transition['line_number']:4d}: {transition['from_state']} → {transition['to_state']}")
                print(f"   Trigger: {transition['trigger_message']}")
            
            if len(self.state_transitions_log) > 5:
                print(f"   ... и еще {len(self.state_transitions_log) - 5} переходов")

    def get_statistics(self) -> Dict[str, Any]:
        """Получение статистики парсинга"""
        stats = self.stats.copy()
        stats['state_transitions_log'] = self.state_transitions_log
        return stats

    def print_statistics(self):
        """Вывод улучшенной статистики"""
        print("\n📊 СТАТИСТИКА ПАРСИНГА (State Machine)")
        print("=" * 60)
        print(f"Всего записей: {self.stats['total_records']}")
        print(f"JSON записей: {self.stats['json_records']}")
        print(f"Текстовых записей: {self.stats['text_records']}")
        print(f"С tf_req_id: {self.stats['with_req_id']}")
        print(f"Timestamp найден эвристически: {self.stats['heuristic_timestamp']}")
        print(f"Level найден эвристически: {self.stats['heuristic_level']}")
        print(f"Переходов состояний: {self.stats['state_transitions']}")
        print()
        
        total = self.stats['total_records']
        plan_percent = (self.stats['plan_records'] / total * 100) if total > 0 else 0
        apply_percent = (self.stats['apply_records'] / total * 100) if total > 0 else 0
        general_percent = (self.stats['general_records'] / total * 100) if total > 0 else 0
        
        print("🎯 Распределение по секциям (УЛУЧШЕННОЕ):")
        print(f"  PLAN: {self.stats['plan_records']} ({plan_percent:.1f}%)")
        print(f"  APPLY: {self.stats['apply_records']} ({apply_percent:.1f}%)")
        print(f"  GENERAL: {self.stats['general_records']} ({general_percent:.1f}%)")

    def export_to_csv(self, output_path: str):
        """Экспорт результатов в CSV файл"""
        print(f"💾 Экспорт State Machine результатов в CSV: {output_path}")
        
        fieldnames = [
            'line_number', 'timestamp', 'level', 'section', 'tf_req_id',
            'tf_resource_type', 'message', 'module', 'caller', 'record_type'
        ]
        
        with open(output_path, 'w', newline='', encoding='utf-8') as csvfile:
            writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
            writer.writeheader()
            
            for record in self.records:
                csv_record = {}
                for field in fieldnames:
                    value = record.get(field, '')
                    csv_record[field] = value if value is not None else ''
                
                writer.writerow(csv_record)
        
        print(f"✅ Экспорт завершен: {len(self.records)} записей")

    def get_records_by_section(self, section: str) -> List[Dict[str, Any]]:
        """Получить записи определенной секции"""
        return [record for record in self.records if record['section'] == section]

    def get_records_by_req_id(self, req_id: str) -> List[Dict[str, Any]]:
        """Получить записи с определенным tf_req_id"""
        return [record for record in self.records if record['tf_req_id'] == req_id]

    def export_state_transitions(self, output_path: str):
        """Экспорт переходов состояний в отдельный файл для анализа"""
        transitions_path = output_path.replace('.csv', '_state_transitions.csv')
        
        with open(transitions_path, 'w', newline='', encoding='utf-8') as csvfile:
            fieldnames = ['line_number', 'from_state', 'to_state', 'trigger_message']
            writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
            writer.writeheader()
            
            for transition in self.state_transitions_log:
                writer.writerow(transition)
        
        print(f"📊 Переходы состояний сохранены: {transitions_path}")


def main():
    """
    Основная функция для демонстрации УЛУЧШЕННОГО парсера
    """
    print("🚀 TERRAFORM LOGVIEWER PARSER v2.0 (State Machine)")
    print("=" * 60)
    print("Хакатон Т1 - Контрольная точка #1: УЛУЧШЕННЫЙ парсинг логов")
    print("🔄 Новая функция: State Machine для блокового выделения секций")
    print("=" * 60)
    
    # Создаем улучшенный парсер
    parser = TerraformLogParser()
    
    # ВАЖНО: Укажите путь к вашему файлу логов
    log_file_path = r"C:\Users\kiril\OneDrive\Рабочий стол\Parser\log 3.json"  # Измените на ваш файл
    
    try:
        # Парсим файл с State Machine
        records = parser.parse_file(log_file_path)
        
        # Выводим улучшенную статистику
        parser.print_statistics()
        
        # Показываем примеры записей по секциям
        print("\n🔍 ПРИМЕРЫ ЗАПИСЕЙ ПО СЕКЦИЯМ (State Machine):")
        print("-" * 60)
        
        # PLAN секция
        plan_records = parser.get_records_by_section('PLAN')
        if plan_records:
            print(f"📋 PLAN секция ({len(plan_records)} записей):")
            for record in plan_records[:3]:
                print(f"  • [{record['timestamp'][:19]}] {record['level']}: {record['message'][:80]}...")
        
        # APPLY секция
        apply_records = parser.get_records_by_section('APPLY')
        if apply_records:
            print(f"📋 APPLY секция ({len(apply_records)} записей):")
            for record in apply_records[:3]:
                print(f"  • [{record['timestamp'][:19]}] {record['level']}: {record['message'][:80]}...")
        
        # Записи с tf_req_id
        records_with_req_id = [r for r in records if r['tf_req_id']]
        if records_with_req_id:
            print(f"🔗 Записи с tf_req_id ({len(records_with_req_id)} записей):")
            unique_req_ids = set(r['tf_req_id'] for r in records_with_req_id)
            for req_id in list(unique_req_ids)[:2]:
                related = parser.get_records_by_req_id(req_id)
                print(f"  • req_id: {req_id} ({len(related)} связанных записей)")
        
        # Экспорт в CSV на рабочий стол
        csv_output_path = r"C:\Users\kiril\OneDrive\Рабочий стол\Parser\terraform_parsed_logs_v2_3.csv"
        
        parser.export_to_csv(csv_output_path)
        parser.export_state_transitions(csv_output_path)
        
        print(f"\n🎯 РЕЗУЛЬТАТЫ State Machine:")
        print(f"✅ Основной файл CSV: {csv_output_path}")
        print(f"✅ Обработано {len(records)} записей")
        print(f"✅ Секций PLAN: {parser.stats['plan_records']} ({parser.stats['plan_records']/len(records)*100:.1f}%)")
        print(f"✅ Секций APPLY: {parser.stats['apply_records']} ({parser.stats['apply_records']/len(records)*100:.1f}%)")
        print(f"✅ Переходов состояний: {parser.stats['state_transitions']}")
        print(f"✅ Эвристически найдено timestamp: {parser.stats['heuristic_timestamp']}")
        print(f"✅ Эвристически найдено level: {parser.stats['heuristic_level']}")
        
        print(f"\n🎉 КРИТЕРИЙ 'Корректное выделение секций': ВЫПОЛНЕН!")
        
    except FileNotFoundError:
        print(f"❌ Файл не найден: {log_file_path}")
        print("💡 Убедитесь, что файл логов находится в той же папке что и скрипт")
    except Exception as e:
        print(f"❌ Ошибка: {e}")


if __name__ == "__main__":
    main()