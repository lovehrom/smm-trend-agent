import requests
import json
import logging
from typing import List, Dict
from datetime import datetime, timedelta
import time
import config

logger = logging.getLogger(__name__)

class RedditSource:
    """
    Парсер Reddit через unofficial JSON endpoints
    Собирает популярные посты из релевантных сабреддитов
    """
    
    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'SMM-Trend-Agent/1.0'
        })
        
        # Сабреддиты по умолчанию (можно расширять)
        self.default_subreddits = [
            'Entrepreneur',
            'smallbusiness',
            'marketing',
            'SideHustle',
            'Productivity',
            'DIY',
            'HomeImprovement',
            'LifeProTips'
        ]
    
    def fetch_trends(self, max_items: int = None) -> List[Dict]:
        """
        Собирает тренды из Reddit
        
        Returns:
            List[Dict]: Список постов с метриками
        """
        try:
            # Валидация параметров
            if max_items is None:
                max_items = config.MAX_ITEMS_PER_SOURCE
            elif max_items <= 0:
                raise ValueError(f"max_items должно быть положительным, получено: {max_items}")
            
            all_posts = []
            failed_subreddits = []
            cutoff_date = datetime.now() - timedelta(days=config.DAYS_LOOKBACK)
            
            # Валидация списка сабреддитов
            if not self.default_subreddits:
                logger.error("Список сабреддитов пуст")
                return []
            
            # Собираем из разных сабреддитов
            for subreddit in self.default_subreddits:
                try:
                    # Вычисляем лимит для каждого сабреддита
                    per_subreddit_limit = max(1, max_items // len(self.default_subreddits))
                    
                    posts = self._fetch_subreddit_posts(subreddit, per_subreddit_limit)
                    
                    if not posts:
                        logger.warning(f"Не получено постов из сабреддита {subreddit}")
                        failed_subreddits.append(subreddit)
                        continue
                    
                    # Фильтруем по дате с валидацией
                    valid_posts = 0
                    for post in posts:
                        try:
                            post_time = datetime.fromtimestamp(post.get('created_utc', 0))
                            if post_time >= cutoff_date:
                                post['source_type'] = 'reddit'
                                post['subreddit'] = subreddit
                                all_posts.append(post)
                                valid_posts += 1
                        except Exception as e:
                            logger.warning(f"Ошибка фильтрации поста из {subreddit}: {e}")
                            continue
                    
                    logger.info(f"Получено {valid_posts} валидных постов из r/{subreddit}")
                    
                    # Небольшая пауза между запросами
                    time.sleep(0.5)
                    
                    if len(all_posts) >= max_items:
                        break
                        
                except Exception as e:
                    logger.error(f"Ошибка обработки сабреддита {subreddit}: {e}")
                    failed_subreddits.append(subreddit)
                    continue
            
            # Валидация результатов
            if not all_posts and failed_subreddits:
                logger.warning(f"Все сабреддиты ({', '.join(failed_subreddits)}) недоступны")
                return []
            
            # Сортируем по score с безопасной обработкой
            try:
                all_posts = sorted(all_posts, key=lambda x: max(0, x.get('score', 0)), reverse=True)
                all_posts = all_posts[:max_items]
            except Exception as e:
                logger.error(f"Ошибка сортировки постов: {e}")
                all_posts = all_posts[:max_items]  # Возвращаем несортированные
            
            logger.info(f"✓ Reddit: собрано {len(all_posts)} постов из {len(self.default_subreddits)} сабреддитов")
            if failed_subreddits:
                logger.warning(f"Недоступные сабреддиты: {', '.join(failed_subreddits)}")
            
            return all_posts
            
        except Exception as e:
            logger.error(f"✗ Критическая ошибка при сборе данных из Reddit: {e}")
            return []
    
    def _fetch_subreddit_posts(self, subreddit: str, limit: int = 25) -> List[Dict]:
        """
        Получает посты из конкретного сабреддита
        """
        try:
            # Валидация параметров
            if not subreddit or not isinstance(subreddit, str):
                raise ValueError(f"Некорректное имя сабреддита: {subreddit}")
            
            if limit <= 0 or limit > 100:
                raise ValueError(f"Лимит должен быть между 1 и 100, получено: {limit}")
            
            # Используем unofficial JSON endpoint
            url = f"https://www.reddit.com/r/{subreddit}/hot.json?limit={limit}"
            
            try:
                response = self.session.get(url, timeout=10)
                response.raise_for_status()
            except requests.exceptions.Timeout:
                logger.error(f"Таймаут при получении постов из r/{subreddit}")
                return []
            except requests.exceptions.RequestException as e:
                logger.error(f"Ошибка запроса к r/{subreddit}: {e}")
                return []
            
            # Валидация JSON ответа
            try:
                data = response.json()
            except ValueError as e:
                logger.error(f"Ошибка парсинга JSON от r/{subreddit}: {e}")
                return []
            
            # Валидация структуры ответа
            if not isinstance(data, dict) or 'data' not in data:
                logger.error(f"Некорректная структура ответа от r/{subreddit}")
                return []
            
            posts = []
            children = data.get('data', {}).get('children', [])
            
            if not isinstance(children, list):
                logger.error(f"Некорректный формат children в ответе от r/{subreddit}")
                return []
            
            # Reddit возвращает data -> children
            for i, item in enumerate(children):
                try:
                    if not isinstance(item, dict) or 'data' not in item:
                        logger.warning(f"Пропуск элемента {i}: некорректная структура")
                        continue
                    
                    post_data = item.get('data', {})
                    
                    # Пропускаем пины и другие типы
                    if post_data.get('stickied') or post_data.get('pinned'):
                        continue
                    
                    # Валидация обязательных полей
                    if not all(field in post_data for field in ['id', 'title']):
                        logger.warning(f"Пропуск поста {i}: отсутствуют обязательные поля")
                        continue
                    
                    # Формируем структурированные данные с валидацией
                    post = {
                        'id': post_data.get('id', ''),
                        'title': post_data.get('title', '')[:500],  # Ограничиваем длину
                        'url': post_data.get('url', f"https://reddit.com{post_data.get('permalink', '')}"),
                        'score': max(0, post_data.get('score', 0)),  # Защита от отрицательных значений
                        'upvote_ratio': max(0.0, min(1.0, post_data.get('upvote_ratio', 0.5))),  # Нормализация
                        'num_comments': max(0, post_data.get('num_comments', 0)),
                        'created_utc': post_data.get('created_utc', 0),
                        'selftext': post_data.get('selftext', '')[:2000],  # Ограничиваем длину
                        'author': post_data.get('author', '')[:100],  # Ограничиваем длину
                        'subreddit': subreddit
                    }
                    
                    # Рассчитываем вовлеченность с безопасной обработкой
                    try:
                        post['engagement'] = post['score'] + post['num_comments']
                    except Exception as e:
                        logger.warning(f"Ошибка расчета вовлеченности для поста {post.get('id')}: {e}")
                        post['engagement'] = 0
                    
                    # Оценка просмотров с обработкой ошибок
                    try:
                        post['views'] = self._estimate_views(post['score'], post['num_comments'])
                    except Exception as e:
                        logger.warning(f"Ошибка оценки просмотров для поста {post.get('id')}: {e}")
                        post['views'] = 1000  # Значение по умолчанию
                    
                    posts.append(post)
                    
                except Exception as e:
                    logger.warning(f"Ошибка обработки поста {i} из r/{subreddit}: {e}")
                    continue
            
            logger.info(f"Получено {len(posts)} постов из r/{subreddit}")
            return posts
            
        except Exception as e:
            logger.error(f"Критическая ошибка при получении постов из r/{subreddit}: {e}")
            return []
    
    def _estimate_views(self, score: int, comments: int) -> int:
        """
        Оценивает количество просмотров на основе score и комментариев
        Reddit не предоставляет точные данные о просмотрах
        """
        try:
            # Валидация входных параметров
            score = max(0, int(score)) if score is not None else 0
            comments = max(0, int(comments)) if comments is not None else 0
            
            # Эмпирическая формула на основе анализа популярных постов
            # В среднем: 1 просмотр на каждые 10 upvotes
            # + 1 просмотр на каждые 3 комментария
            estimated_views = (score * 10) + (comments * 3)
            
            # Минимум 1000 просмотров для фильтрации
            # Максимум 10 миллионов для защиты от аномальных значений
            return max(1000, min(estimated_views, 10000000))
            
        except Exception as e:
            logger.warning(f"Ошибка оценки просмотров (score={score}, comments={comments}): {e}")
            return 1000  # Безопасное значение по умолчанию
    
    def get_source_name(self) -> str:
        return "reddit"