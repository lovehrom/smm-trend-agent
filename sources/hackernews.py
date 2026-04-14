import requests
import logging
from typing import List, Dict
from datetime import datetime, timedelta
import time
import config

logger = logging.getLogger(__name__)

class HackerNewsSource:
    """
    Парсер Hacker News для поиска актуальных тем, форматов и идей.
    Используем официальный API - стабильный и без ограничений.
    """
    
    BASE_URL = "https://hacker-news.firebaseio.com/v0"
    
    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'SMM-Trend-Agent/1.0'
        })
    
    def fetch_trends(self, max_items: int = None) -> List[Dict]:
        """
        Собирает топовые посты с HN
        
        Returns:
            List[Dict]: Список постов с метриками
        """
        try:
            # Валидация параметров
            if max_items is None:
                max_items = config.MAX_ITEMS_PER_SOURCE
            elif max_items <= 0:
                raise ValueError(f"max_items должно быть положительным, получено: {max_items}")
            
            # Получаем список топовых постов с обработкой ошибок
            top_stories_url = f"{self.BASE_URL}/topstories.json"
            
            try:
                response = self.session.get(top_stories_url, timeout=10)
                response.raise_for_status()
            except requests.exceptions.Timeout:
                logger.error("Таймаут при получении списка топовых постов HackerNews")
                return []
            except requests.exceptions.RequestException as e:
                logger.error(f"Ошибка запроса к HackerNews API: {e}")
                return []
            
            # Валидация ответа
            try:
                story_ids = response.json()
                if not story_ids or not isinstance(story_ids, list):
                    raise ValueError("Получен некорректный список ID постов")
                story_ids = story_ids[:max_items]
            except (ValueError, TypeError) as e:
                logger.error(f"Ошибка парсинга JSON от HackerNews: {e}")
                return []
            
            stories = []
            cutoff_date = datetime.now() - timedelta(days=config.DAYS_LOOKBACK)
            
            for i, story_id in enumerate(story_ids):
                try:
                    # Получаем детали каждого поста с обработкой ошибок
                    story_url = f"{self.BASE_URL}/item/{story_id}.json"
                    
                    try:
                        story_response = self.session.get(story_url, timeout=5)
                        story_response.raise_for_status()
                        story_data = story_response.json()
                    except requests.exceptions.Timeout:
                        logger.warning(f"Таймаут при получении поста {story_id}")
                        continue
                    except requests.exceptions.RequestException as e:
                        logger.warning(f"Ошибка запроса поста {story_id}: {e}")
                        continue
                    
                    # Валидация данных поста
                    if not story_data or not isinstance(story_data, dict):
                        logger.warning(f"Получены некорректные данные для поста {story_id}")
                        continue
                    
                    # Проверка обязательных полей
                    if not all(['id', 'title'] in story_data for field in ['id', 'title']):
                        logger.warning(f"Отсутствуют обязательные поля в посте {story_id}")
                        continue
                    
                    # Фильтруем по дате
                    post_time = datetime.fromtimestamp(story_data.get('time', 0))
                    if post_time < cutoff_date:
                        continue
                    
                    # Формируем структурированные данные с безопасными значениями
                    story = {
                        'id': story_data.get('id'),
                        'title': story_data.get('title', '')[:500],  # Ограничиваем длину
                        'url': story_data.get('url', f"https://news.ycombinator.com/item?id={story_id}"),
                        'score': max(0, story_data.get('score', 0)),  # Защита от отрицательных значений
                        'comments': max(0, story_data.get('descendants', 0)),
                        'author': story_data.get('by', '')[:100],  # Ограничиваем длину
                        'time': post_time.isoformat(),
                        'text': story_data.get('text', '')[:2000],  # Ограничиваем длину
                        'type': story_data.get('type', 'story')
                    }
                    
                    stories.append(story)
                    
                    # Небольшая пауза между запросами
                    time.sleep(0.1)
                    
                except Exception as e:
                    logger.warning(f"Ошибка при обработке поста {story_id}: {e}")
                    continue
            
            logger.info(f"✓ HackerNews: собрано {len(stories)} постов из {len(story_ids)} запрошенных")
            return stories
            
        except Exception as e:
            logger.error(f"✗ Критическая ошибка при сборе данных из HackerNews: {e}")
            return []
    
    def get_source_name(self) -> str:
        return "hackernews"
