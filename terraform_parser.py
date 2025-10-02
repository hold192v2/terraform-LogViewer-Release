"""
Функциональность:
1. Парсинг JSON-логов Terraform
2. Эвристическое определение timestamp и уровня логирования 
3. Маркировка секций terraform plan и terraform apply
4. Извлечение tf_req_id для группировки запросов
5. Обработка текстовых (не JSON) строк
6. Экспорт результатов в CSV
"""

import json
import re
import os
from datetime import datetime
from typing import List, Dict, Any
import csv

class TerraformLogParser:
    """
    Основной класс парсера Terraform логов
    Реализует эвристические алгоритмы для извлечения метаданных
    """
    
    def __init__(self):
        self.records: List[Dict[str, Any]] = []
        self.stats = {
            'total_records': 0,
            'json_records': 0,
            'text_records': 0,
            'plan_records': 0,
            'apply_records': 0,
            'general_records': 0,
            'with_req_id': 0,
            'heuristic_timestamp': 0,  # Найдено эвристически
            'heuristic_level': 0,      # Найдено эвристически
        }
        
        # Предкомпилированные регулярные выражения для производительности
        self.timestamp_patterns = [
            re.compile(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})?'),
            re.compile(r'\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}(?:\.\d+)?'),
            re.compile(r'\d{2}/\d{2}/\d{4} \d{2}:\d{2}:\d{2}'),
            re.compile(r'\d{4}/\d{2}/\d{2} \d{2}:\d{2}:\d{2}')
        ]
        
        self.req_id_pattern = re.compile(r'tf_req_id["\s:]+([a-f0-9\-]{8,})')
        
        # Ключевые слова для определения секций
        self.plan_keywords = [
            'terraform will perform the following actions',
            'plan:',
            'no changes',
            'refreshing state',
            'planning failed',
            'plan complete',
            'cli command args.*plan'
        ]
        
        self.apply_keywords = [
            'apply complete',
            'terraform apply',
            'applying changes',
            'creation complete',
            'destruction complete',
            'modification complete',
            'cli command args.*apply',
            'backend/local: starting apply operation'
        ]
        
        # Ключевые слова для определения уровня логирования
        self.level_keywords = {
            'ERROR': ['error', 'failed', 'failure', 'exception', 'fatal'],
            'WARN': ['warning', 'warn', 'deprecated', 'caution'],
            'DEBUG': ['debug', 'trace'],
            'INFO': ['info', 'created', 'updated', 'destroyed', 'complete']
        }

    def parse_file(self, filepath: str) -> List[Dict[str, Any]]:
        """
        Основной метод парсинга файла
        
        Args:
            filepath: Путь к файлу с логами Terraform
            
        Returns:
            Список распарсенных записей
        """
        print(f"🔄 Начинаем парсинг файла: {filepath}")
        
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
                    self._parse_json_record(record, line_number)
                    self.stats['json_records'] += 1
                except json.JSONDecodeError:
                    # Обработка как текстовая строка
                    self._parse_text_line(line, line_number)
                    self.stats['text_records'] += 1
                
                self.stats['total_records'] += 1
        
        self._calculate_final_stats()
        print(f"✅ Парсинг завершен: {self.stats['total_records']} записей")
        return self.records

    def _parse_json_record(self, record: Dict[str, Any], line_number: int):
        """Парсинг JSON записи"""
        parsed = {
            'line_number': line_number,
            'timestamp': self._extract_timestamp(record),
            'level': self._extract_level(record),
            'message': record.get('@message', record.get('message', '')),
            'section': self._detect_section(record.get('@message', record.get('message', ''))),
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

    def _parse_text_line(self, line: str, line_number: int):
        """Парсинг текстовой строки (fallback)"""
        parsed = {
            'line_number': line_number,
            'timestamp': self._extract_timestamp_from_text(line),
            'level': self._extract_level_from_text(line),
            'message': line,
            'section': self._detect_section(line),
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
        """
        Эвристическое извлечение временной метки
        
        Приоритет:
        1. @timestamp
        2. timestamp
        3. Поиск в @message регулярками
        4. Fallback - текущее время
        """
        # Прямое извлечение из полей JSON
        if '@timestamp' in record and record['@timestamp']:
            return record['@timestamp']
        if 'timestamp' in record and record['timestamp']:
            return record['timestamp']
        
        # Эвристический поиск в сообщении
        message = str(record.get('@message', record.get('message', '')))
        timestamp = self._extract_timestamp_from_text(message)
        
        if timestamp != datetime.now().isoformat()[:19]:  # Если найден реальный timestamp
            self.stats['heuristic_timestamp'] += 1
            
        return timestamp

    def _extract_timestamp_from_text(self, text: str) -> str:
        """Поиск временной метки в тексте с помощью регулярных выражений"""
        for pattern in self.timestamp_patterns:
            match = pattern.search(text)
            if match:
                return match.group(0)
        
        # Fallback - текущее время в ISO формате
        return datetime.now().isoformat()[:19]

    def _extract_level(self, record: Dict[str, Any]) -> str:
        """
        Эвристическое определение уровня логирования
        
        Приоритет:
        1. @level
        2. level
        3. Поиск ключевых слов в @message
        4. Fallback - INFO
        """
        # Прямое извлечение
        if '@level' in record and record['@level']:
            return record['@level'].upper()
        if 'level' in record and record['level']:
            return str(record['level']).upper()
        
        # Эвристический поиск
        message = str(record.get('@message', record.get('message', '')))
        level = self._extract_level_from_text(message)
        
        if level != 'INFO':  # Если уровень определен эвристически (не fallback)
            self.stats['heuristic_level'] += 1
            
        return level

    def _extract_level_from_text(self, text: str) -> str:
        """Определение уровня по ключевым словам"""
        text_lower = text.lower()
        
        for level, keywords in self.level_keywords.items():
            if any(keyword in text_lower for keyword in keywords):
                return level
        
        return 'INFO'  # Fallback

    def _detect_section(self, message: str) -> str:
        """
        Определение секции (PLAN/APPLY/GENERAL) по содержимому сообщения
        
        Args:
            message: Текст сообщения лога
            
        Returns:
            Тип секции: PLAN, APPLY, GENERAL
        """
        message_lower = message.lower()
        
        # Проверка на PLAN секцию
        for keyword in self.plan_keywords:
            if re.search(keyword, message_lower):
                return 'PLAN'
        
        # Проверка на APPLY секцию  
        for keyword in self.apply_keywords:
            if re.search(keyword, message_lower):
                return 'APPLY'
        
        return 'GENERAL'

    def _extract_req_id(self, record: Dict[str, Any]) -> str:
        """Извлечение tf_req_id из JSON записи"""
        req_id = record.get('tf_req_id')
        if req_id:
            self.stats['with_req_id'] += 1
            return req_id
        
        # Попытка найти в сообщении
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

    def get_statistics(self) -> Dict[str, Any]:
        """Получение статистики парсинга"""
        return self.stats.copy()

    def print_statistics(self):
        """Вывод статистики в консоль"""
        print("\n СТАТИСТИКА ПАРСИНГА")
        print("=" * 50)
        print(f"Всего записей: {self.stats['total_records']}")
        print(f"JSON записей: {self.stats['json_records']}")
        print(f"Текстовых записей: {self.stats['text_records']}")
        print(f"С tf_req_id: {self.stats['with_req_id']}")
        print(f"Timestamp найден эвристически: {self.stats['heuristic_timestamp']}")
        print(f"Level найден эвристически: {self.stats['heuristic_level']}")
        print()
        print("Распределение по секциям:")
        print(f"  PLAN: {self.stats['plan_records']}")
        print(f"  APPLY: {self.stats['apply_records']}")
        print(f"  GENERAL: {self.stats['general_records']}")

    def export_to_csv(self, output_path: str):
        """
        Экспорт результатов в CSV файл
        
        Args:
            output_path: Путь для сохранения CSV файла
        """
        print(f"Экспорт в CSV: {output_path}")
        
        fieldnames = [
            'line_number', 'timestamp', 'level', 'section', 'tf_req_id',
            'tf_resource_type', 'message', 'module', 'caller', 'record_type'
        ]
        
        with open(output_path, 'w', newline='', encoding='utf-8') as csvfile:
            writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
            writer.writeheader()
            
            for record in self.records:
                # Подготавливаем запись для CSV (убираем raw_data и None значения)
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


def main():
    """
    Основная функция для демонстрации работы парсера
    """
    print(" TERRAFORM LOGVIEWER PARSER")
    print("=" * 50)
    print("Хакатон Т1 - Контрольная точка #1: Парсинг логов")
    print("=" * 50)
    
    # Создаем парсер
    parser = TerraformLogParser()
    
    # ВАЖНО: Укажите путь к вашему файлу логов
    # Можно использовать любой из загруженных файлов
    log_file_path = r"C:\Users\kiril\OneDrive\Рабочий стол\Parser\log1.json"  # Измените на ваш файл
    
    try:
        # Парсим файл
        records = parser.parse_file(log_file_path)
        
        # Выводим статистику
        parser.print_statistics()
        
        # Показываем примеры записей
        print("\n ПРИМЕРЫ ОБРАБОТАННЫХ ЗАПИСЕЙ:")
        print("-" * 50)
        
        # PLAN секция
        plan_records = parser.get_records_by_section('PLAN')
        if plan_records:
            print(f" PLAN секция ({len(plan_records)} записей):")
            for record in plan_records[:3]:  # Показываем первые 3
                print(f"  • [{record['timestamp'][:19]}] {record['level']}: {record['message'][:80]}...")
        
        # APPLY секция
        apply_records = parser.get_records_by_section('APPLY')
        if apply_records:
            print(f" APPLY секция ({len(apply_records)} записей):")
            for record in apply_records[:3]:  # Показываем первые 3
                print(f"  • [{record['timestamp'][:19]}] {record['level']}: {record['message'][:80]}...")
        
        # Записи с tf_req_id
        records_with_req_id = [r for r in records if r['tf_req_id']]
        if records_with_req_id:
            print(f" Записи с tf_req_id ({len(records_with_req_id)} записей):")
            unique_req_ids = set(r['tf_req_id'] for r in records_with_req_id)
            for req_id in list(unique_req_ids)[:2]:  # Показываем первые 2
                related = parser.get_records_by_req_id(req_id)
                print(f"  • req_id: {req_id} ({len(related)} связанных записей)")
        
        # Экспорт в CSV на рабочий стол
        relative_path = "terraform_parsed_logs.csv"
        absolute_path = os.path.abspath(relative_path)
        
        parser.export_to_csv(absolute_path)
        
        print(f"\n РЕЗУЛЬТАТЫ:")
        print(f"Файл CSV сохранен: {absolute_path}")
        print(f"Обработано {len(records)} записей")
        print(f"Секций PLAN: {parser.stats['plan_records']}")
        print(f"Секций APPLY: {parser.stats['apply_records']}")
        print(f"Эвристически найдено timestamp: {parser.stats['heuristic_timestamp']}")
        print(f"Эвристически найдено level: {parser.stats['heuristic_level']}")
        
    except FileNotFoundError:
        print(f"Файл не найден: {log_file_path}")
        print("💡 Убедитесь, что файл логов находится в той же папке что и скрипт")
    except Exception as e:
        print(f"Ошибка: {e}")


if __name__ == "__main__":
    main()