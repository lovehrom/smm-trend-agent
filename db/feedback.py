import sqlite3
import logging
from datetime import datetime
from typing import Dict, List, Optional, Tuple
import config

logger = logging.getLogger(__name__)


class FeedbackManager:
    """
    Управляет обратной связью по идеям для улучшения качества генерации
    """
    
    def __init__(self, db_path: str = None):
        self.db_path = db_path or config.DB_PATH
        self._init_tables()
    
    def _init_tables(self):
        """Инициализирует таблицы для обратной связи"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # Таблица для оценок идей
        cursor.execute('''
        CREATE TABLE IF NOT EXISTS idea_feedback (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            idea_id INTEGER NOT NULL,
            rating INTEGER NOT NULL CHECK (rating >= 1 AND rating <= 5),
            feedback_text TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (idea_id) REFERENCES ideas (id) ON DELETE CASCADE
        )
        ''')
        
        # Таблица для статистики по нишам
        cursor.execute('''
        CREATE TABLE IF NOT EXISTS niche_performance (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            niche TEXT NOT NULL,
            avg_rating REAL DEFAULT 0,
            total_ideas INTEGER DEFAULT 0,
            total_feedback INTEGER DEFAULT 0,
            last_updated TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(niche)
        )
        ''')
        
        # Таблица для паттернов успешных идей
        cursor.execute('''
        CREATE TABLE IF NOT EXISTS successful_patterns (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            pattern_type TEXT NOT NULL,
            pattern_value TEXT NOT NULL,
            success_rate REAL DEFAULT 0,
            usage_count INTEGER DEFAULT 0,
            avg_rating REAL DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(pattern_type, pattern_value)
        )
        ''')
        
        conn.commit()
        conn.close()
        logger.info("✓ Таблицы обратной связи инициализированы")
    
    def add_feedback(self, idea_id: int, rating: int, feedback_text: str = None) -> bool:
        """
        Добавляет обратную связь для идеи
        
        Args:
            idea_id: ID идеи
            rating: Оценка от 1 до 5
            feedback_text: Текстовый отзыв (опционально)
        
        Returns:
            True если успешно добавлено
        """
        if not 1 <= rating <= 5:
            logger.error(f"Некорректная оценка: {rating}. Должна быть от 1 до 5")
            return False
        
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            # Добавляем оценку
            cursor.execute('''
            INSERT INTO idea_feedback (idea_id, rating, feedback_text)
            VALUES (?, ?, ?)
            ''', (idea_id, rating, feedback_text))
            
            # Обновляем статистику ниши
            self._update_niche_stats(cursor, idea_id)
            
            # Обновляем паттерны
            self._update_patterns(cursor, idea_id, rating)
            
            conn.commit()
            conn.close()
            
            logger.info(f"✓ Добавлена оценка {rating} для идеи {idea_id}")
            return True
            
        except Exception as e:
            logger.error(f"Ошибка добавления обратной связи: {e}")
            return False
    
    def _update_niche_stats(self, cursor, idea_id: int):
        """Обновляет статистику ниши на основе новой оценки"""
        # Получаем нишу идеи
        cursor.execute('SELECT niche FROM ideas WHERE id = ?', (idea_id,))
        result = cursor.fetchone()
        if not result:
            return
        
        niche = result[0]
        
        # Считаем среднюю оценку и количество отзывов
        cursor.execute('''
        SELECT AVG(rating), COUNT(*) 
        FROM idea_feedback 
        WHERE idea_id IN (SELECT id FROM ideas WHERE niche = ?)
        ''', (niche,))
        
        avg_rating, feedback_count = cursor.fetchone()
        avg_rating = avg_rating or 0.0
        
        # Считаем общее количество идей в нише
        cursor.execute('SELECT COUNT(*) FROM ideas WHERE niche = ?', (niche,))
        total_ideas = cursor.fetchone()[0]
        
        # Обновляем или вставляем статистику
        cursor.execute('''
        INSERT OR REPLACE INTO niche_performance 
        (niche, avg_rating, total_ideas, total_feedback, last_updated)
        VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP)
        ''', (niche, avg_rating, total_ideas, feedback_count))
    
    def _update_patterns(self, cursor, idea_id: int, rating: int):
        """Обновляет паттерны успешных идей"""
        # Получаем данные идеи
        cursor.execute('''
        SELECT trend_description, video_script 
        FROM ideas WHERE id = ?
        ''', (idea_id,))
        
        result = cursor.fetchone()
        if not result:
            return
        
        trend_desc, script_json = result
        
        # Парсим сценарий
        import json
        try:
            script = json.loads(script_json) if script_json else {}
            hook = script.get('hook', '')
            main_part = script.get('main_part', '')
        except:
            hook = ''
            main_part = ''
        
        # Извлекаем паттерны
        patterns = self._extract_patterns(trend_desc, hook, main_part)
        
        # Обновляем статистику паттернов
        for pattern_type, pattern_value in patterns:
            if not pattern_value:
                continue
                
            # Получаем текущую статистику
            cursor.execute('''
            SELECT success_rate, usage_count, avg_rating 
            FROM successful_patterns 
            WHERE pattern_type = ? AND pattern_value = ?
            ''', (pattern_type, pattern_value))
            
            result = cursor.fetchone()
            
            if result:
                current_rate, usage_count, avg_rating = result
                # Обновляем скользящее среднее
                new_usage = usage_count + 1
                new_avg = ((avg_rating * usage_count) + rating) / new_usage
                new_success_rate = new_avg / 5.0  # Нормализуем к 0-1
                
                cursor.execute('''
                UPDATE successful_patterns 
                SET success_rate = ?, usage_count = ?, avg_rating = ?
                WHERE pattern_type = ? AND pattern_value = ?
                ''', (new_success_rate, new_usage, new_avg, pattern_type, pattern_value))
            else:
                # Создаем новый паттерн
                success_rate = rating / 5.0
                cursor.execute('''
                INSERT INTO successful_patterns 
                (pattern_type, pattern_value, success_rate, usage_count, avg_rating)
                VALUES (?, ?, ?, 1, ?)
                ''', (pattern_type, pattern_value, success_rate, rating))
    
    def _extract_patterns(self, trend_desc: str, hook: str, main_part: str) -> List[Tuple[str, str]]:
        """Извлекает паттерны из текста идеи"""
        patterns = []
        
        # Паттерны хуков
        if hook:
            hook_patterns = self._extract_hook_patterns(hook)
            patterns.extend([('hook', p) for p in hook_patterns])
        
        # Паттерны тем
        if trend_desc:
            topic_patterns = self._extract_topic_patterns(trend_desc)
            patterns.extend([('topic', p) for p in topic_patterns])
        
        # Паттерны структуры
        if main_part:
            structure_patterns = self._extract_structure_patterns(main_part)
            patterns.extend([('structure', p) for p in structure_patterns])
        
        return patterns
    
    def _extract_hook_patterns(self, hook: str) -> List[str]:
        """Извлекает паттерны хуков"""
        patterns = []
        hook_lower = hook.lower()
        
        # Вопросительные хуки
        if hook.strip().endswith('?'):
            patterns.append('question')
        
        # Хуки с цифрами
        import re
        if re.search(r'\d+', hook):
            patterns.append('with_numbers')
        
        # Хуки с эмоциями
        emotional_words = ['шок', 'удивительно', 'невероятно', 'секрет', 'наконец-то']
        if any(word in hook_lower for word in emotional_words):
            patterns.append('emotional')
        
        # Хуки с проблемой
        problem_words = ['проблема', 'ошибка', 'не получается', 'сложно', 'неудача']
        if any(word in hook_lower for word in problem_words):
            patterns.append('problem_oriented')
        
        return patterns
    
    def _extract_topic_patterns(self, trend_desc: str) -> List[str]:
        """Извлекает паттерны тем"""
        patterns = []
        desc_lower = trend_desc.lower()
        
        # Бизнес-темы
        business_words = ['бизнес', 'заработок', 'деньги', 'прибыль', 'клиенты']
        if any(word in desc_lower for word in business_words):
            patterns.append('business')
        
        # Лайфстайл темы
        lifestyle_words = ['здоровье', 'отношения', 'красота', 'спорт', 'путешествия']
        if any(word in desc_lower for word in lifestyle_words):
            patterns.append('lifestyle')
        
        # Технологии
        tech_words = ['технологии', 'ai', 'приложение', 'софт', 'интернет']
        if any(word in desc_lower for word in tech_words):
            patterns.append('technology')
        
        return patterns
    
    def _extract_structure_patterns(self, main_part: str) -> List[str]:
        """Извлекает паттерны структуры контента"""
        patterns = []
        main_lower = main_part.lower()
        
        # Проблема-решение
        if 'проблема' in main_lower and ('решение' in main_lower or 'решать' in main_lower):
            patterns.append('problem_solution')
        
        # История/кейс
        if 'история' in main_lower or 'кейс' in main_lower or 'опыт' in main_lower:
            patterns.append('storytelling')
        
        # Пошаговая инструкция
        if any(word in main_lower for word in ['шаг', 'этап', 'сначала', 'потом']):
            patterns.append('step_by_step')
        
        return patterns
    
    def get_niche_stats(self, niche: str) -> Optional[Dict]:
        """Получает статистику по нише"""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            cursor.execute('''
            SELECT avg_rating, total_ideas, total_feedback, last_updated
            FROM niche_performance 
            WHERE niche = ?
            ''', (niche,))
            
            result = cursor.fetchone()
            conn.close()
            
            if result:
                return {
                    'niche': niche,
                    'avg_rating': result[0],
                    'total_ideas': result[1],
                    'total_feedback': result[2],
                    'last_updated': result[3]
                }
            return None
            
        except Exception as e:
            logger.error(f"Ошибка получения статистики ниши: {e}")
            return None
    
    def get_successful_patterns(self, pattern_type: str = None, limit: int = 10) -> List[Dict]:
        """Получает самые успешные паттерны"""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            if pattern_type:
                cursor.execute('''
                SELECT pattern_type, pattern_value, success_rate, usage_count, avg_rating
                FROM successful_patterns 
                WHERE pattern_type = ? AND usage_count >= 3
                ORDER BY success_rate DESC, usage_count DESC
                LIMIT ?
                ''', (pattern_type, limit))
            else:
                cursor.execute('''
                SELECT pattern_type, pattern_value, success_rate, usage_count, avg_rating
                FROM successful_patterns 
                WHERE usage_count >= 3
                ORDER BY success_rate DESC, usage_count DESC
                LIMIT ?
                ''', (limit,))
            
            results = cursor.fetchall()
            conn.close()
            
            return [
                {
                    'pattern_type': row[0],
                    'pattern_value': row[1],
                    'success_rate': row[2],
                    'usage_count': row[3],
                    'avg_rating': row[4]
                }
                for row in results
            ]
            
        except Exception as e:
            logger.error(f"Ошибка получения паттернов: {e}")
            return []
    
    def get_idea_feedback(self, idea_id: int) -> List[Dict]:
        """Получает всю обратную связь для идеи"""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            cursor.execute('''
            SELECT rating, feedback_text, created_at
            FROM idea_feedback 
            WHERE idea_id = ?
            ORDER BY created_at DESC
            ''', (idea_id,))
            
            results = cursor.fetchall()
            conn.close()
            
            return [
                {
                    'rating': row[0],
                    'feedback_text': row[1],
                    'created_at': row[2]
                }
                for row in results
            ]
            
        except Exception as e:
            logger.error(f"Ошибка получения обратной связи: {e}")
            return []
    
    def get_top_rated_ideas(self, niche: str = None, limit: int = 10) -> List[Dict]:
        """Получает идеи с самыми высокими оценками"""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            if niche:
                cursor.execute('''
                SELECT i.id, i.niche, i.trend_description, AVG(f.rating) as avg_rating, COUNT(f.id) as feedback_count
                FROM ideas i
                LEFT JOIN idea_feedback f ON i.id = f.idea_id
                WHERE i.niche = ? AND f.rating IS NOT NULL
                GROUP BY i.id
                HAVING feedback_count > 0
                ORDER BY avg_rating DESC, feedback_count DESC
                LIMIT ?
                ''', (niche, limit))
            else:
                cursor.execute('''
                SELECT i.id, i.niche, i.trend_description, AVG(f.rating) as avg_rating, COUNT(f.id) as feedback_count
                FROM ideas i
                LEFT JOIN idea_feedback f ON i.id = f.idea_id
                WHERE f.rating IS NOT NULL
                GROUP BY i.id
                HAVING feedback_count > 0
                ORDER BY avg_rating DESC, feedback_count DESC
                LIMIT ?
                ''', (limit,))
            
            results = cursor.fetchall()
            conn.close()
            
            return [
                {
                    'id': row[0],
                    'niche': row[1],
                    'trend_description': row[2],
                    'avg_rating': round(row[3], 2),
                    'feedback_count': row[4]
                }
                for row in results
            ]
            
        except Exception as e:
            logger.error(f"Ошибка получения топ идей: {e}")
            return []