import sqlite3
import json
import logging
from datetime import datetime
from typing import List, Dict, Optional
import config

logger = logging.getLogger(__name__)

class Database:
    def __init__(self, db_path: str = config.DB_PATH):
        self.db_path = db_path
        self.init_db()
    
    def get_connection(self):
        """Создает подключение к БД"""
        return sqlite3.connect(self.db_path)
    
    def init_db(self):
        """Инициализирует таблицы БД"""
        conn = self.get_connection()
        cursor = conn.cursor()
        
        # Таблица сырых источников
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS raw_sources (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            source_type TEXT NOT NULL,
            url TEXT,
            title TEXT,
            collected_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            raw_data TEXT
        )
        """)
        
        # Таблица отфильтрованных элементов
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS filtered_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            source_id INTEGER,
            title TEXT,
            url TEXT,
            views INTEGER DEFAULT 0,
            likes INTEGER DEFAULT 0,
            engagement_ratio REAL DEFAULT 0,
            collected_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            metrics TEXT,
            FOREIGN KEY (source_id) REFERENCES raw_sources(id)
        )
        """)
        
        # Таблица сгенерированных идей
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS ideas (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            niche TEXT NOT NULL,
            trend_description TEXT,
            why_works TEXT,
            adaptation TEXT,
            video_script TEXT,
            why_viral TEXT,
            source_url TEXT,
            source_metrics TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            full_analysis TEXT
        )
        """)
        
        conn.commit()
        conn.close()
    
    def save_raw_source(self, source_type: str, url: str, title: str, raw_data: dict) -> int:
        """Сохраняет сырой источник"""
        try:
            conn = self.get_connection()
            cursor = conn.cursor()
            
            # Валидация входных данных
            if not all([source_type, url, title]):
                raise ValueError("Отсутствуют обязательные поля: source_type, url, title")
            
            if len(title) > 500:
                title = title[:500] + "..."
            
            cursor.execute("""
            INSERT INTO raw_sources (source_type, url, title, raw_data)
            VALUES (?, ?, ?, ?)
            """, (source_type, url, title, json.dumps(raw_data)))
            
            source_id = cursor.lastrowid
            conn.commit()
            conn.close()
            
            return source_id
            
        except Exception as e:
            logger.error(f"Ошибка сохранения сырого источника: {e}")
            raise
    
    def save_filtered_item(self, source_id: int, item_data: dict):
        """Сохраняет отфильтрованный элемент"""
        try:
            conn = self.get_connection()
            cursor = conn.cursor()
            
            # Валидация данных
            if not all([source_id, item_data]):
                raise ValueError("Отсутствуют обязательные параметры")
            
            cursor.execute("""
            INSERT INTO filtered_items
            (source_id, title, url, views, likes, engagement_ratio, metrics)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                source_id,
                item_data.get('title', '')[:500],  # Ограничиваем длину
                item_data.get('url', ''),
                item_data.get('views', 0),
                item_data.get('likes', 0),
                item_data.get('engagement_ratio', 0),
                json.dumps(item_data.get('metrics', {}))
            ))
            
            conn.commit()
            conn.close()
            
        except Exception as e:
            logger.error(f"Ошибка сохранения отфильтрованного элемента: {e}")
            raise
    
    def save_idea(self, niche: str, idea_data: dict):
        """Сохраняет сгенерированную идею"""
        try:
            conn = self.get_connection()
            cursor = conn.cursor()
            
            # Валидация данных
            if not all([niche, idea_data]):
                raise ValueError("Отсутствуют обязательные параметры")
            
            # Конвертируем video_script в JSON если это dict
            video_script = idea_data.get('video_script', '')
            if isinstance(video_script, dict):
                video_script = json.dumps(video_script)
            
            # Ограничиваем длину текстовых полей
            trend_desc = idea_data.get('trend_description', '')[:1000]
            why_works = idea_data.get('why_works', '')[:2000]
            adaptation = idea_data.get('adaptation', '')[:2000]
            why_viral = idea_data.get('why_viral', '')[:1000]
            
            cursor.execute("""
            INSERT INTO ideas
            (niche, trend_description, why_works, adaptation, video_script,
             why_viral, source_url, source_metrics, full_analysis)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                niche[:100],  # Ограничиваем нишу
                trend_desc,
                why_works,
                adaptation,
                video_script,
                why_viral,
                idea_data.get('source_url', ''),
                json.dumps(idea_data.get('source_metrics', {})),
                json.dumps(idea_data)
            ))
            
            idea_id = cursor.lastrowid
            conn.commit()
            conn.close()
            
            return idea_id
            
        except Exception as e:
            logger.error(f"Ошибка сохранения идеи: {e}")
            raise
    
    def get_recent_ideas(self, niche: str = "", limit: int = 10) -> List[Dict]:
        """Получает последние идеи для ниши (или все если niche пустая)"""
        try:
            conn = self.get_connection()
            cursor = conn.cursor()
            
            # Валидация параметров
            if limit < 1 or limit > 1000:
                raise ValueError("Лимит должен быть между 1 и 1000")
            
            if niche:
                cursor.execute("""
                SELECT * FROM ideas
                WHERE niche = ?
                ORDER BY created_at DESC
                LIMIT ?
                """, (niche, limit))
            else:
                cursor.execute("""
                SELECT * FROM ideas
                ORDER BY created_at DESC
                LIMIT ?
                """, (limit,))
            
            columns = [desc[0] for desc in cursor.description]
            results = []
            
            for row in cursor.fetchall():
                results.append(dict(zip(columns, row)))
            
            conn.close()
            return results
            
        except Exception as e:
            logger.error(f"Ошибка получения идей: {e}")
            return []
    
    def clear_old_data(self, days: int = 30):
        """Очищает старые данные"""
        try:
            conn = self.get_connection()
            cursor = conn.cursor()
            
            # Валидация параметров
            if days < 1 or days > 365:
                raise ValueError("Количество дней должно быть между 1 и 365")
            
            cursor.execute("""
            DELETE FROM ideas
            WHERE created_at < datetime('now', '-' || ? || ' days')
            """, (days,))
            
            cursor.execute("""
            DELETE FROM filtered_items
            WHERE collected_at < datetime('now', '-' || ? || ' days')
            """, (days,))
            
            cursor.execute("""
            DELETE FROM raw_sources
            WHERE collected_at < datetime('now', '-' || ? || ' days')
            """, (days,))
            
            conn.commit()
            conn.close()
            
        except Exception as e:
            logger.error(f"Ошибка очистки старых данных: {e}")
            raise
    
    def clear_all_ideas(self):
        """Очищает все идеи из базы данных"""
        try:
            conn = self.get_connection()
            cursor = conn.cursor()
            
            # Очищаем таблицу идей
            cursor.execute("DELETE FROM ideas")
            
            # Очищаем связанные таблицы
            cursor.execute("DELETE FROM filtered_items")
            cursor.execute("DELETE FROM raw_sources")
            
            # Сбрасываем счетчики
            cursor.execute("DELETE FROM sqlite_sequence WHERE name IN ('ideas', 'filtered_items', 'raw_sources')")
            
            conn.commit()
            conn.close()
            
            logger.info("Все идеи успешно очищены из базы данных")
            
        except Exception as e:
            logger.error(f"Ошибка очистки всех идей: {e}")
            raise
