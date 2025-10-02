"""
Terraform LogViewer - Enhanced Streamlit Interface v2.0
Улучшенный веб-интерфейс с продвинутой интерактивностью
Хакатон Т1 - Контрольная точка #2 (Enhanced Version)

НОВЫЕ ФУНКЦИИ v2.0:
- Кликабельные tf_req_id для мгновенной группировки
- Улучшенные JSON блоки с состоянием разворачивания
- Подсветка по уровням логирования (ERROR - красный, WARN - желтый)
- Пagination результатов для лучшей производительности
- Кнопки сброса и сохранения фильтров
- Интерактивные диаграммы статистики
- Встроенная документация

Требования:
pip install streamlit pandas plotly

Запуск:
python -m streamlit run terraform_streamlit_enhanced.py
"""

import streamlit as st
import sqlite3
import pandas as pd
import json
import plotly.express as px
import plotly.graph_objects as go
from datetime import datetime, date
from typing import List, Dict, Any, Optional
import time

# Настройка страницы
st.set_page_config(
    page_title="Terraform LogViewer Enhanced",
    page_icon="🚀",
    layout="wide",
    initial_sidebar_state="expanded"
)

# CSS для стилизации
st.markdown("""
<style>
    /* Подсветка уровней логирования */
    .error-level {
        background-color: #ffebee !important;
        border-left: 4px solid #f44336 !important;
        padding: 10px !important;
        margin: 5px 0 !important;
    }
    
    .warn-level {
        background-color: #fff8e1 !important;
        border-left: 4px solid #ff9800 !important;
        padding: 10px !important;
        margin: 5px 0 !important;
    }
    
    .info-level {
        background-color: #f3f4f6 !important;
        border-left: 4px solid #2196f3 !important;
        padding: 10px !important;
        margin: 5px 0 !important;
    }
    
    .debug-level {
        background-color: #f9f9f9 !important;
        border-left: 4px solid #9e9e9e !important;
        padding: 10px !important;
        margin: 5px 0 !important;
    }
    
    /* Кликабельные элементы */
    .clickable-req-id {
        background: linear-gradient(45deg, #2196f3, #21cbf3);
        color: white !important;
        padding: 4px 8px;
        border-radius: 4px;
        text-decoration: none !important;
        cursor: pointer;
        font-weight: bold;
    }
    
    .clickable-req-id:hover {
        background: linear-gradient(45deg, #1976d2, #0288d1);
    }
    
    /* JSON блоки */
    .json-container {
        background-color: #f8f9fa;
        border: 1px solid #e9ecef;
        border-radius: 6px;
        padding: 15px;
        margin: 10px 0;
    }
    
    /* Статистические карточки */
    .metric-card {
        background: white;
        padding: 20px;
        border-radius: 10px;
        box-shadow: 0 2px 4px rgba(0,0,0,0.1);
        text-align: center;
        margin: 10px 0;
    }
    
    /* Фиксированный заголовок */
    .fixed-header {
        position: sticky;
        top: 0;
        background: white;
        z-index: 999;
        padding: 10px 0;
        border-bottom: 2px solid #e9ecef;
    }
    
    /* Анимация для кнопок */
    .stButton > button {
        transition: all 0.3s ease;
    }
    
    .stButton > button:hover {
        transform: translateY(-2px);
        box-shadow: 0 4px 8px rgba(0,0,0,0.2);
    }
    .error-level {
        background-color: #320600 !important;  /* насыщенный тёмно-красный */
        border-left: 4px solid #ff1744 !important;
        color: #ffebee !important;
    }
    .warn-level {
        background-color: #332500 !important;  /* насыщенный тёмно-оранжевый */
        border-left: 4px solid #FFD600 !important;
        color: #fffde7 !important;
    }
    .info-level {
        background-color: #001F3F !important;  /* глубокий синий */
        border-left: 4px solid #00B8F4 !important;
        color: #e3f2fd !important;
    }
    .debug-level {
        background-color: #232629 !important;  /* тёмно-серый */
        border-left: 4px solid #BDBDBD !important;
        color: #e0e0e0 !important;
    }
    .st-expander {
        background-color: #191c24 !important; /* чуть светлее общего фона для отделения блоков */
    }
        .result-banner {
        background: #223243;                /* насыщенно тёмный фон */
        color: #00e5ff;                     /* ярко-голубой текст */
        font-weight: bold;
        font-size: 1.25em;
        padding: 16px 32px;
        margin: 16px 0;
        border-radius: 10px;
        box-shadow: 0 4px 16px rgba(0,0,0,0.2);
        border: 1.5px solid #00e5ff33;
        text-align: left;
        letter-spacing: 0.01em;
    }
</style>
""", unsafe_allow_html=True)

class TerraformLogViewerEnhanced:
    """Улучшенный класс для работы с базой данных логов"""
    
    def __init__(self, db_path: str = r"C:\Users\kiril\OneDrive\Рабочий стол\Parser\terraform_logs.db"):
        self.db_path = db_path
        self.connection = None
        
    def connect_to_database(self) -> bool:
        """Подключение к базе данных SQLite"""
        try:
            self.connection = sqlite3.connect(self.db_path, check_same_thread=False)
            return True
        except Exception as e:
            st.error(f"❌ Ошибка подключения к базе данных: {e}")
            return False
    
    def get_unique_resource_types(self) -> List[str]:
        """Получить список уникальных tf_resource_type"""
        if not self.connection:
            return []
        
        try:
            query = """
                SELECT DISTINCT tf_resource_type 
                FROM terraform_logs 
                WHERE tf_resource_type IS NOT NULL 
                ORDER BY tf_resource_type
            """
            df = pd.read_sql_query(query, self.connection)
            return df['tf_resource_type'].tolist()
        except Exception as e:
            st.error(f"❌ Ошибка получения типов ресурсов: {e}")
            return []
    
    def get_database_stats(self) -> Dict[str, Any]:
        """Получить расширенную статистику по базе данных"""
        if not self.connection:
            return {}
        
        try:
            stats = {}
            
            # Общее количество записей
            query = "SELECT COUNT(*) as total FROM terraform_logs"
            df = pd.read_sql_query(query, self.connection)
            stats['total_records'] = df.iloc[0]['total']
            
            # Количество по секциям
            query = "SELECT section, COUNT(*) as count FROM terraform_logs GROUP BY section"
            df = pd.read_sql_query(query, self.connection)
            stats['sections'] = df.set_index('section')['count'].to_dict()
            
            # Количество по уровням
            query = "SELECT level, COUNT(*) as count FROM terraform_logs GROUP BY level"
            df = pd.read_sql_query(query, self.connection)
            stats['levels'] = df.set_index('level')['count'].to_dict()
            
            # Временной диапазон
            query = "SELECT MIN(timestamp) as min_time, MAX(timestamp) as max_time FROM terraform_logs"
            df = pd.read_sql_query(query, self.connection)
            stats['time_range'] = {
                'from': df.iloc[0]['min_time'],
                'to': df.iloc[0]['max_time']
            }
            
            # Количество уникальных tf_req_id
            query = "SELECT COUNT(DISTINCT tf_req_id) as unique_req_ids FROM terraform_logs WHERE tf_req_id IS NOT NULL"
            df = pd.read_sql_query(query, self.connection)
            stats['unique_req_ids'] = df.iloc[0]['unique_req_ids']
            
            # Распределение записей по времени (для timeline)
            query = """
                SELECT DATE(timestamp) as date, COUNT(*) as count 
                FROM terraform_logs 
                GROUP BY DATE(timestamp) 
                ORDER BY date
            """
            df = pd.read_sql_query(query, self.connection)
            stats['timeline_data'] = df
            
            return stats
        except Exception as e:
            st.error(f"❌ Ошибка получения статистики: {e}")
            return {}
    
    def search_logs_paginated(
        self,
        tf_resource_type: Optional[str] = None,
        timestamp_from: Optional[str] = None,
        timestamp_to: Optional[str] = None,
        level: Optional[str] = None,
        section: Optional[str] = None,
        fulltext: Optional[str] = None,
        tf_req_id: Optional[str] = None,
        page: int = 1,
        page_size: int = 50
    ) -> tuple[pd.DataFrame, int]:
        """Поиск логов с пagination"""
        if not self.connection:
            return pd.DataFrame(), 0
        
        try:
            # Базовый запрос для подсчета общего количества
            count_query = "SELECT COUNT(*) as total FROM terraform_logs WHERE 1=1"
            base_query = "SELECT * FROM terraform_logs WHERE 1=1"
            params = []
            
            # Добавляем условия поиска
            conditions = []
            
            if tf_resource_type and tf_resource_type != "Все":
                conditions.append("tf_resource_type = ?")
                params.append(tf_resource_type)
            
            if timestamp_from:
                conditions.append("timestamp >= ?")
                params.append(timestamp_from)
                
            if timestamp_to:
                conditions.append("timestamp <= ?")
                params.append(timestamp_to)
                
            if level and level != "Все":
                conditions.append("level = ?")
                params.append(level)
                
            if section and section != "Все":
                conditions.append("section = ?")
                params.append(section)
                
            if fulltext:
                conditions.append("message LIKE ?")
                params.append(f"%{fulltext}%")
                
            if tf_req_id:
                conditions.append("tf_req_id = ?")
                params.append(tf_req_id)
            
            # Добавляем условия к запросам
            condition_str = ""
            if conditions:
                condition_str = " AND " + " AND ".join(conditions)
            
            count_query += condition_str
            base_query += condition_str
            
            # Получаем общее количество записей
            total_count = pd.read_sql_query(count_query, self.connection, params=params).iloc[0]['total']
            
            # Добавляем LIMIT и OFFSET для pagination
            offset = (page - 1) * page_size
            base_query += f" ORDER BY line_number LIMIT {page_size} OFFSET {offset}"
            
            df = pd.read_sql_query(base_query, self.connection, params=params)
            
            return df, total_count
            
        except Exception as e:
            st.error(f"❌ Ошибка поиска: {e}")
            return pd.DataFrame(), 0

def initialize_session_state():
    """Инициализация состояния сессии"""
    if 'page' not in st.session_state:
        st.session_state.page = 1
    
    if 'json_states' not in st.session_state:
        st.session_state.json_states = {}
    
    if 'search_results' not in st.session_state:
        st.session_state.search_results = pd.DataFrame()
    
    if 'total_results' not in st.session_state:
        st.session_state.total_results = 0
        
    if 'saved_filters' not in st.session_state:
        st.session_state.saved_filters = {}

def create_interactive_charts(stats: Dict[str, Any]):
    """Создание интерактивных диаграмм"""
    st.subheader("📊 Интерактивная статистика")
    
    col1, col2 = st.columns(2)
    
    with col1:
        # Диаграмма по секциям
        if 'sections' in stats:
            sections_df = pd.DataFrame(list(stats['sections'].items()), 
                                     columns=['Section', 'Count'])
            fig_sections = px.pie(
                sections_df, 
                values='Count', 
                names='Section',
                title="Распределение по секциям",
                color_discrete_map={
                    'PLAN': '#2196f3',
                    'APPLY': '#4caf50', 
                    'GENERAL': '#9e9e9e'
                }
            )
            st.plotly_chart(fig_sections, use_container_width=True)
    
    with col2:
        # Диаграмма по уровням логирования
        if 'levels' in stats:
            levels_df = pd.DataFrame(list(stats['levels'].items()), 
                                   columns=['Level', 'Count'])
            fig_levels = px.bar(
                levels_df, 
                x='Level', 
                y='Count',
                title="Количество записей по уровням",
                color='Level',
                color_discrete_map={
                    'ERROR': '#f44336',
                    'WARN': '#ff9800',
                    'INFO': '#2196f3',
                    'DEBUG': '#9e9e9e',
                    'TRACE': '#607d8b'
                }
            )
            st.plotly_chart(fig_levels, use_container_width=True)
    
    # Timeline диаграмма
    if 'timeline_data' in stats and not stats['timeline_data'].empty:
        st.subheader("📈 Timeline активности логов")
        timeline_df = stats['timeline_data']
        fig_timeline = px.line(
            timeline_df, 
            x='date', 
            y='count',
            title="Количество записей по дням",
            markers=True
        )
        fig_timeline.update_layout(
            xaxis_title="Дата",
            yaxis_title="Количество записей"
        )
        st.plotly_chart(fig_timeline, use_container_width=True)

def create_enhanced_sidebar(viewer: TerraformLogViewerEnhanced):
    """Создание улучшенной боковой панели с дополнительными функциями"""
    st.sidebar.title("🔍 Расширенные фильтры")
    
    # Кнопки управления фильтрами
    col1, col2 = st.sidebar.columns(2)
    with col1:
        if st.button("🔄 Сбросить", help="Сбросить все фильтры"):
            # Сброс всех фильтров
            for key in ['fulltext', 'tf_resource_type', 'level', 'section', 'date_from', 'date_to', 'tf_req_id']:
                if key in st.session_state:
                    del st.session_state[key]
            st.session_state.page = 1
            st.rerun()
    
    with col2:
        if st.button("💾 Сохранить", help="Сохранить текущие фильтры"):
            st.session_state.saved_filters = {
                'fulltext': st.session_state.get('fulltext', ''),
                'tf_resource_type': st.session_state.get('tf_resource_type', 'Все'),
                'level': st.session_state.get('level', 'Все'),
                'section': st.session_state.get('section', 'Все'),
                'date_from': st.session_state.get('date_from', None),
                'date_to': st.session_state.get('date_to', None),
                'tf_req_id': st.session_state.get('tf_req_id', '')
            }
            st.sidebar.success("✅ Фильтры сохранены!")
    
    # Загрузка сохраненных фильтров
    if st.sidebar.button("📂 Загрузить сохраненные"):
        if st.session_state.saved_filters:
            for key, value in st.session_state.saved_filters.items():
                st.session_state[key] = value
            st.sidebar.success("✅ Фильтры загружены!")
            st.rerun()
    
    st.sidebar.markdown("---")
    
    # Полнотекстовый поиск с автокомплитом
    fulltext = st.sidebar.text_input(
        "🔎 Полнотекстовый поиск",
        value=st.session_state.get('fulltext', ''),
        placeholder="HTTP, error, создание...",
        key='fulltext',
        help="Поиск по содержимому сообщений"
    )
    
    # Фильтр по типу ресурса
    resource_types = ["Все"] + viewer.get_unique_resource_types()
    selected_resource_type = st.sidebar.selectbox(
        "📦 Тип ресурса (tf_resource_type)",
        options=resource_types,
        index=0 if st.session_state.get('tf_resource_type', 'Все') == 'Все' 
              else resource_types.index(st.session_state.get('tf_resource_type', 'Все')),
        key='tf_resource_type',
        help="Фильтр по типу Terraform ресурса"
    )
    
    # Фильтр по уровню логирования с цветовыми индикаторами
    levels = ["Все", "❌ ERROR", "⚠️ WARN", "ℹ️ INFO", "🐛 DEBUG", "🔍 TRACE"]
    level_mapping = {"❌ ERROR": "ERROR", "⚠️ WARN": "WARN", "ℹ️ INFO": "INFO", "🐛 DEBUG": "DEBUG", "🔍 TRACE": "TRACE", "Все": "Все"}
    
    selected_level_display = st.sidebar.selectbox(
        "🎯 Уровень логирования",
        options=levels,
        key='level_display',
        help="Фильтр по уровню важности логов"
    )
    selected_level = level_mapping[selected_level_display]
    
    # Фильтр по секции с иконками
    sections = ["Все", "📋 PLAN", "🚀 APPLY", "📄 GENERAL"]
    section_mapping = {"📋 PLAN": "PLAN", "🚀 APPLY": "APPLY", "📄 GENERAL": "GENERAL", "Все": "Все"}
    
    selected_section_display = st.sidebar.selectbox(
        "📊 Секция",
        options=sections,
        key='section_display',
        help="Фильтр по этапам выполнения Terraform"
    )
    selected_section = section_mapping[selected_section_display]
    
    # Временной диапазон
    st.sidebar.subheader("📅 Временной диапазон")
    
    col1, col2 = st.sidebar.columns(2)
    with col1:
        date_from = st.date_input("От", value=st.session_state.get('date_from', None), key='date_from')
    with col2:
        date_to = st.date_input("До", value=st.session_state.get('date_to', None), key='date_to')
    
    # tf_req_id для группировки с подсказкой
    tf_req_id = st.sidebar.text_input(
        "🔗 tf_req_id (группировка)",
        value=st.session_state.get('tf_req_id', ''),
        placeholder="Вставьте ID для группировки",
        key='tf_req_id_input',  # ← Новый ключ
        help="Показать все записи с одинаковым tf_req_id"
    )

    
    # Настройки отображения
    st.sidebar.subheader("⚙️ Настройки")
    page_size = st.sidebar.slider(
        "📄 Записей на страницу", 
        min_value=10, 
        max_value=100, 
        value=50, 
        step=10,
        help="Количество записей на одной странице"
    )
    
    return {
        'fulltext': fulltext if fulltext else None,
        'tf_resource_type': selected_resource_type if selected_resource_type != "Все" else None,
        'level': selected_level if selected_level != "Все" else None,
        'section': selected_section if selected_section != "Все" else None,
        'timestamp_from': str(date_from) if date_from else None,
        'timestamp_to': str(date_to) if date_to else None,
        'tf_req_id': tf_req_id if tf_req_id else None,
        'page_size': page_size
    }

def get_level_style(level: str) -> str:
    """Получить CSS класс для уровня логирования"""
    level_styles = {
        'ERROR': 'error-level',
        'WARN': 'warn-level', 
        'INFO': 'info-level',
        'DEBUG': 'debug-level',
        'TRACE': 'debug-level'
    }
    return level_styles.get(level, 'info-level')

def display_enhanced_results(df: pd.DataFrame, current_page: int, total_results: int, page_size: int):
    """Отображение результатов с улучшенной интерактивностью"""
    if df.empty:
        st.warning("🔍 Записи не найдены по указанным критериям")
        st.info("💡 Попробуйте изменить фильтры или сбросить их кнопкой 'Сбросить'")
        return
    
    # Заголовок с pagination info
    start_index = (current_page - 1) * page_size + 1
    end_index = min(current_page * page_size, total_results)
    
    st.markdown(f"""
        <div class="result-banner">
        📝 Найдено записей: <span>{total_results}</span> | Показано: <span>{start_index}-{end_index}</span>
        </div>
        """, unsafe_allow_html=True)
    
    # Отображаем каждую запись с улучшенной визуализацией
    for idx, row in df.iterrows():
        level_style = get_level_style(row['level'])
        
        # Создаем уникальный ключ для состояния JSON блоков
        record_key = f"record_{row['id']}_{idx}"
        
        # Основной блок записи с цветовой подсветкой
        with st.container():
            st.markdown(f"""
            <div class="{level_style}">
                <strong>Line {row['line_number']}</strong> | 
                <strong>{row['timestamp'][:19]}</strong> | 
                <span style="font-weight: bold; color: {'#f44336' if row['level'] == 'ERROR' else '#ff9800' if row['level'] == 'WARN' else '#2196f3'}">
                    {row['level']}
                </span> | 
                <strong>{row['section']}</strong>
            </div>
            """, unsafe_allow_html=True)
            
            with st.expander(f"🔍 {row['message'][:80]}{'...' if len(row['message']) > 80 else ''}", expanded=False):
                col1, col2 = st.columns([3, 1])
                
                with col1:
                    st.markdown("**📝 Полное сообщение:**")
                    st.text(row['message'])
                    
                    # Кликабельный tf_req_id
                    if row['tf_req_id']:
                        if st.button(f"🔗 Показать группу: {row['tf_req_id']}", key=f"group_{record_key}"):
                            st.session_state.tf_req_id = row['tf_req_id']
                            st.session_state.page = 1
                            st.rerun()
                    
                    if row['tf_resource_type']:
                        st.markdown(f"**📦 Тип ресурса:** `{row['tf_resource_type']}`")
                        
                    if row['module']:
                        st.markdown(f"**📁 Модуль:** `{row['module']}`")
                
                with col2:
                    st.markdown("**ℹ️ Метаданные:**")
                    st.write(f"🔢 Строка: {row['line_number']}")
                    st.write(f"⏰ Время: {row['timestamp']}")
                    st.write(f"📊 Уровень: {row['level']}")
                    st.write(f"📋 Секция: {row['section']}")
                    st.write(f"🗂️ Тип: {row['record_type']}")
                
                # Интерактивные JSON блоки
                col1, col2 = st.columns(2)
                
                with col1:
                    if row['tf_http_req_body'] and str(row['tf_http_req_body']) != "None":
                        json_key_req = f"{record_key}_req_body"
                        
                        if st.button("📤 HTTP Request Body", key=f"btn_req_{record_key}"):
                            if json_key_req not in st.session_state.json_states:
                                st.session_state.json_states[json_key_req] = False
                            st.session_state.json_states[json_key_req] = not st.session_state.json_states[json_key_req]
                        
                        if st.session_state.json_states.get(json_key_req, False):
                            st.markdown('<div class="json-container">', unsafe_allow_html=True)
                            try:
                                json_data = json.loads(row['tf_http_req_body'])
                                st.json(json_data)
                            except:
                                st.code(row['tf_http_req_body'], language='json')
                            st.markdown('</div>', unsafe_allow_html=True)
                
                with col2:
                    if row['tf_http_res_body'] and str(row['tf_http_res_body']) != "None":
                        json_key_res = f"{record_key}_res_body"
                        
                        if st.button("📥 HTTP Response Body", key=f"btn_res_{record_key}"):
                            if json_key_res not in st.session_state.json_states:
                                st.session_state.json_states[json_key_res] = False
                            st.session_state.json_states[json_key_res] = not st.session_state.json_states[json_key_res]
                        
                        if st.session_state.json_states.get(json_key_res, False):
                            st.markdown('<div class="json-container">', unsafe_allow_html=True)
                            try:
                                json_data = json.loads(row['tf_http_res_body'])
                                st.json(json_data)
                            except:
                                st.code(row['tf_http_res_body'], language='json')
                            st.markdown('</div>', unsafe_allow_html=True)

def create_pagination(current_page: int, total_results: int, page_size: int):
    """Создание элементов pagination"""
    if total_results <= page_size:
        return
    
    total_pages = (total_results + page_size - 1) // page_size
    
    st.markdown("---")
    st.subheader("📄 Навигация по страницам")
    
    col1, col2, col3, col4, col5 = st.columns(5)
    
    with col1:
        if st.button("⏮️ Первая", disabled=(current_page == 1)):
            st.session_state.page = 1
            st.rerun()
    
    with col2:
        if st.button("◀️ Предыдущая", disabled=(current_page == 1)):
            st.session_state.page = current_page - 1
            st.rerun()
    
    with col3:
        st.markdown(f"**Страница {current_page} из {total_pages}**")
    
    with col4:
        if st.button("▶️ Следующая", disabled=(current_page == total_pages)):
            st.session_state.page = current_page + 1
            st.rerun()
    
    with col5:
        if st.button("⏭️ Последняя", disabled=(current_page == total_pages)):
            st.session_state.page = total_pages
            st.rerun()

def create_help_section():
    """Создание встроенной документации"""
    with st.expander("❓ Справка и инструкции", expanded=False):
        st.markdown("""
        ## 🚀 Быстрый старт
        
        ### 🔍 Основные функции поиска:
        - **Полнотекстовый поиск** - введите любое слово для поиска в сообщениях
        - **Фильтр по уровню** - выберите ERROR для поиска ошибок за 1 клик
        - **Группировка** - кликните на кнопку "Показать группу" рядом с tf_req_id
        - **JSON просмотр** - кликните на кнопки "HTTP Request/Response Body"
        
        ### 📋 Сценарии использования:
        1. **Найти ошибки**: Выберите "❌ ERROR" в фильтре уровня → Поиск
        2. **Проанализировать HTTP запрос**: Найдите запись с tf_http_req_body → Кликните кнопку просмотра
        3. **Сгруппировать связанные записи**: Кликните "🔗 Показать группу" в любой записи
        
        ### ⚙️ Управление фильтрами:
        - **🔄 Сбросить** - сброс всех фильтров
        - **💾 Сохранить** - сохранить текущую конфигурацию
        - **📂 Загрузить** - восстановить сохраненные фильтры
        
        ### 🎨 Цветовая схема:
        - 🔴 **Красный** - ERROR записи  
        - 🟡 **Желтый** - WARN записи
        - 🔵 **Синий** - INFO записи
        - ⚪ **Серый** - DEBUG/TRACE записи
        """)

def display_enhanced_statistics(stats: Dict[str, Any]):
    """Отображение улучшенной статистики с метриками"""
    if not stats:
        return
    
    st.markdown("## 📊 Статистика базы данных")
    
    # Основные метрики в карточках
    col1, col2, col3, col4, col5 = st.columns(5)
    
    with col1:
        st.metric(
            "📝 Всего записей", 
            f"{stats.get('total_records', 0):,}",
            help="Общее количество записей в базе данных"
        )
    
    with col2:
        sections = stats.get('sections', {})
        plan_count = sections.get('PLAN', 0)
        st.metric(
            "📋 PLAN записей", 
            f"{plan_count:,}",
            delta=f"{plan_count/stats.get('total_records', 1)*100:.1f}%" if stats.get('total_records') else None,
            help="Записи этапа планирования"
        )
    
    with col3:
        apply_count = sections.get('APPLY', 0)
        st.metric(
            "🚀 APPLY записей", 
            f"{apply_count:,}",
            delta=f"{apply_count/stats.get('total_records', 1)*100:.1f}%" if stats.get('total_records') else None,
            help="Записи этапа применения"
        )
    
    with col4:
        levels = stats.get('levels', {})
        error_count = levels.get('ERROR', 0)
        st.metric(
            "❌ ERROR записей", 
            f"{error_count:,}",
            delta="Критично" if error_count > 0 else "Отлично",
            delta_color="inverse" if error_count > 0 else "normal",
            help="Записи с ошибками"
        )
    
    with col5:
        st.metric(
            "🔗 Уникальных tf_req_id", 
            f"{stats.get('unique_req_ids', 0):,}",
            help="Количество уникальных идентификаторов запросов"
        )
    
    # Интерактивные диаграммы
    create_interactive_charts(stats)

def main():
    """Главная функция улучшенного Streamlit приложения"""
    
    # Инициализация состояния сессии
    initialize_session_state()
    
    # Заголовок с анимацией
    st.markdown("""
    <h1 style="text-align: center; color: #2196f3; margin-bottom: 30px;">
        🚀 Terraform LogViewer
    </h1>
    """, unsafe_allow_html=True)
    
    # Встроенная документация
    create_help_section()
    
    # Инициализация viewer
    viewer = TerraformLogViewerEnhanced()
    
    # Проверка подключения к базе данных
    if not viewer.connect_to_database():
        st.error("❌ Не удалось подключиться к базе данных `terraform_logs.db`")
        st.info("💡 Убедитесь, что файл базы данных существует. Запустите сначала `python terraform_parser_v3.py`")
        st.stop()
    
    # Отображение расширенной статистики
    stats = viewer.get_database_stats()
    if stats:
        display_enhanced_statistics(stats)
        st.markdown("---")
    
    # Создание улучшенной боковой панели с фильтрами
    search_params = create_enhanced_sidebar(viewer)
    
    # Основная логика поиска
    if st.sidebar.button("🔍 Выполнить поиск", type="primary", help="Запустить поиск с текущими фильтрами"):
        st.session_state.page = 1  # Сброс на первую страницу при новом поиске
    
    # Выполнение поиска
    if st.session_state.page >= 1:
        with st.spinner("🔄 Выполняется поиск..."):
            results, total_count = viewer.search_logs_paginated(
            tf_resource_type=search_params.get('tf_resource_type'),
            timestamp_from=search_params.get('timestamp_from'),
            timestamp_to=search_params.get('timestamp_to'),
            level=search_params.get('level'),
            section=search_params.get('section'),
            fulltext=search_params.get('fulltext'),
            tf_req_id=search_params.get('tf_req_id'),
            page=st.session_state.page,
            page_size=search_params['page_size']
            )

            
            st.session_state.search_results = results
            st.session_state.total_results = total_count
    
    # Отображение результатов
    if not st.session_state.search_results.empty:
        display_enhanced_results(
            st.session_state.search_results, 
            st.session_state.page,
            st.session_state.total_results,
            search_params['page_size']
        )
        
        # Pagination
        create_pagination(
            st.session_state.page,
            st.session_state.total_results,
            search_params['page_size']
        )
        
    else:
        st.info("👆 Используйте боковую панель для настройки фильтров и выполнения поиска")
        
        # Показываем последние записи как пример
        with st.spinner("📥 Загрузка последних записей..."):
            recent_logs, _ = viewer.search_logs_paginated(page=1, page_size=10)
            if not recent_logs.empty:
                st.subheader("📝 Последние 10 записей (пример):")
                display_enhanced_results(recent_logs, 1, len(recent_logs), 10)

if __name__ == "__main__":
    main()