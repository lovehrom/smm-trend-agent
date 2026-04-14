#!/usr/bin/env python3
"""
Модуль для валидации и проверки работоспособности источников данных
"""

import requests
import feedparser
import logging
import time
from typing import Dict, List, Optional, Tuple
from datetime import datetime
import traceback

# Импорты источников
from sources.youtube_shorts import YouTubeShortsSource
from sources.reddit import RedditSource
from sources.hackernews import HackerNewsSource
from sources.twitter import TwitterSource
from sources.pinterest import PinterestSource

logger = logging.getLogger(__name__)

class SourceValidator:
    """
    Класс для проверки работоспособности источников данных в реальном времени
    """

    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'SMM-Trend-Agent/1.0 (Source Validator)'
        })

        # Инициализируем источники
        self.sources = {
            'youtube_shorts': YouTubeShortsSource(),
            'reddit': RedditSource(),
            'hackernews': HackerNewsSource(),
            'twitter': TwitterSource(),
            'pinterest': PinterestSource()
        }

        # Кэш результатов проверки
        self.validation_cache = {}
        self.cache_ttl = 300  # 5 минут

    def validate_source(self, source_key: str) -> Dict:
        """
        Проверяет конкретный источник в реальном времени

        Args:
            source_key: Ключ источника ('youtube_shorts', 'reddit', и т.д.)

        Returns:
            Dict: Результат проверки со статусом и деталями
        """
        # Проверяем кэш
        if source_key in self.validation_cache:
            cached_result, timestamp = self.validation_cache[source_key]
            if time.time() - timestamp < self.cache_ttl:
                logger.debug(f"Используем кэшированный результат для {source_key}")
                return cached_result

        logger.info(f"Проверка источника: {source_key}")
        start_time = time.time()

        result = {
            'source': source_key,
            'status': 'error',
            'response_time': 0,
            'error_message': '',
            'details': {},
            'timestamp': datetime.now().isoformat()
        }

        try:
            if source_key == 'youtube_shorts':
                result = self._validate_youtube_shorts(result)
            elif source_key == 'reddit':
                result = self._validate_reddit(result)
            elif source_key == 'hackernews':
                result = self._validate_hackernews(result)
            elif source_key == 'twitter':
                result = self._validate_twitter(result)
            elif source_key == 'pinterest':
                result = self._validate_pinterest(result)
            else:
                result['error_message'] = f"Неизвестный источник: {source_key}"
                result['details'] = {'error': 'Unknown source'}

        except Exception as e:
            logger.error(f"Ошибка проверки источника {source_key}: {e}")
            result['error_message'] = str(e)
            result['details'] = {'error': str(e), 'traceback': traceback.format_exc()}

        result['response_time'] = round(time.time() - start_time, 2)

        # Кэшируем результат
        self.validation_cache[source_key] = (result, time.time())

        return result

    def _validate_youtube_shorts(self, result: Dict) -> Dict:
        """Проверка YouTube Shorts"""
        try:
            # Проверяем доступность RSS фида
            test_channel_id = 'UCq-Fj5jknLsUf-MWSy4_brA'  # Tasty
            rss_url = f"https://www.youtube.com/feeds/videos.xml?channel_id={test_channel_id}"

            response = self.session.get(rss_url, timeout=10)
            response.raise_for_status()

            # Проверяем XML структуру
            feed = feedparser.parse(response.text)

            if not hasattr(feed, 'entries') or not feed.entries:
                result['status'] = 'error'
                result['error_message'] = 'RSS фид пуст или некорректен'
                result['details'] = {'entries_count': 0}
                return result

            # Проверяем наличие видео
            entries_count = len(feed.entries)
            recent_videos = 0

            cutoff_date = datetime.now().timestamp() - (7 * 24 * 3600)  # 7 дней

            for entry in feed.entries[:10]:  # Проверяем первые 10
                if hasattr(entry, 'published_parsed') and entry.published_parsed:
                    pub_timestamp = time.mktime(entry.published_parsed)
                    if pub_timestamp > cutoff_date:
                        recent_videos += 1

            result['status'] = 'success'
            result['details'] = {
                'entries_count': entries_count,
                'recent_videos': recent_videos,
                'channel_accessible': True
            }

            logger.info(f"YouTube Shorts: {entries_count} видео в RSS, {recent_videos} за неделю")

        except requests.exceptions.Timeout:
            result['status'] = 'error'
            result['error_message'] = 'Таймаут подключения к YouTube'
            result['details'] = {'timeout': True}
        except requests.exceptions.RequestException as e:
            result['status'] = 'error'
            result['error_message'] = f'Ошибка подключения к YouTube: {str(e)}'
            result['details'] = {'connection_error': str(e)}
        except Exception as e:
            result['status'] = 'error'
            result['error_message'] = f'Ошибка парсинга RSS: {str(e)}'
            result['details'] = {'parse_error': str(e)}

        return result

    def _validate_reddit(self, result: Dict) -> Dict:
        """Проверка Reddit"""
        try:
            # Проверяем доступность JSON API
            test_subreddit = 'Entrepreneur'
            url = f"https://www.reddit.com/r/{test_subreddit}/hot.json?limit=5"

            response = self.session.get(url, timeout=10)
            response.raise_for_status()

            data = response.json()

            if not isinstance(data, dict) or 'data' not in data:
                result['status'] = 'error'
                result['error_message'] = 'Некорректная структура ответа Reddit'
                result['details'] = {'invalid_structure': True}
                return result

            children = data.get('data', {}).get('children', [])
            posts_count = len(children)

            if posts_count == 0:
                result['status'] = 'warning'
                result['error_message'] = 'Нет постов в тестовом сабреддите'
                result['details'] = {'posts_count': 0}
                return result

            # Проверяем структуру постов
            valid_posts = 0
            for item in children[:3]:  # Проверяем первые 3
                if isinstance(item, dict) and 'data' in item:
                    post_data = item['data']
                    if all(field in post_data for field in ['id', 'title', 'score']):
                        valid_posts += 1

            if valid_posts > 0:
                result['status'] = 'success'
                result['details'] = {
                    'posts_count': posts_count,
                    'valid_posts': valid_posts,
                    'subreddit_accessible': True
                }

                logger.info(f"Reddit: {posts_count} постов, {valid_posts} валидных")
            else:
                result['status'] = 'error'
                result['error_message'] = 'Посты имеют некорректную структуру'
                result['details'] = {'valid_posts': 0}

        except requests.exceptions.Timeout:
            result['status'] = 'error'
            result['error_message'] = 'Таймаут подключения к Reddit'
            result['details'] = {'timeout': True}
        except requests.exceptions.RequestException as e:
            result['status'] = 'error'
            result['error_message'] = f'Ошибка подключения к Reddit: {str(e)}'
            result['details'] = {'connection_error': str(e)}
        except ValueError as e:
            result['status'] = 'error'
            result['error_message'] = f'Ошибка парсинга JSON: {str(e)}'
            result['details'] = {'json_error': str(e)}
        except Exception as e:
            result['status'] = 'error'
            result['error_message'] = f'Неожиданная ошибка: {str(e)}'
            result['details'] = {'unexpected_error': str(e)}

        return result

    def _validate_hackernews(self, result: Dict) -> Dict:
        """Проверка HackerNews"""
        try:
            # Проверяем доступность API
            url = "https://hacker-news.firebaseio.com/v0/topstories.json"

            response = self.session.get(url, timeout=10)
            response.raise_for_status()

            story_ids = response.json()

            if not isinstance(story_ids, list) or len(story_ids) == 0:
                result['status'] = 'error'
                result['error_message'] = 'Нет историй в HackerNews'
                result['details'] = {'stories_count': 0}
                return result

            # Проверяем доступность деталей истории
            first_story_id = story_ids[0]
            detail_url = f"https://hacker-news.firebaseio.com/v0/item/{first_story_id}.json"

            detail_response = self.session.get(detail_url, timeout=5)
            detail_response.raise_for_status()

            story_detail = detail_response.json()

            if not isinstance(story_detail, dict) or 'id' not in story_detail:
                result['status'] = 'warning'
                result['error_message'] = 'API доступно, но детали историй некорректны'
                result['details'] = {'stories_count': len(story_ids), 'detail_error': True}
                return result

            result['status'] = 'success'
            result['details'] = {
                'stories_count': len(story_ids),
                'first_story_id': first_story_id,
                'api_accessible': True
            }

            logger.info(f"HackerNews: {len(story_ids)} историй доступно")

        except requests.exceptions.Timeout:
            result['status'] = 'error'
            result['error_message'] = 'Таймаут подключения к HackerNews'
            result['details'] = {'timeout': True}
        except requests.exceptions.RequestException as e:
            result['status'] = 'error'
            result['error_message'] = f'Ошибка подключения к HackerNews: {str(e)}'
            result['details'] = {'connection_error': str(e)}
        except ValueError as e:
            result['status'] = 'error'
            result['error_message'] = f'Ошибка парсинга JSON: {str(e)}'
            result['details'] = {'json_error': str(e)}
        except Exception as e:
            result['status'] = 'error'
            result['error_message'] = f'Неожиданная ошибка: {str(e)}'
            result['details'] = {'unexpected_error': str(e)}

        return result

    def _validate_twitter(self, result: Dict) -> Dict:
        """Проверка Twitter/X"""
        try:
            # Twitter требует API ключи, проверяем базовую доступность
            url = "https://x.com"

            response = self.session.get(url, timeout=10)

            if response.status_code == 200:
                result['status'] = 'warning'
                result['error_message'] = 'Доступен, но требует API ключи для парсинга'
                result['details'] = {
                    'accessible': True,
                    'requires_auth': True,
                    'status_code': response.status_code
                }
            else:
                result['status'] = 'error'
                result['error_message'] = f'Недоступен (код: {response.status_code})'
                result['details'] = {'status_code': response.status_code}

        except requests.exceptions.Timeout:
            result['status'] = 'error'
            result['error_message'] = 'Таймаут подключения к Twitter/X'
            result['details'] = {'timeout': True}
        except requests.exceptions.RequestException as e:
            result['status'] = 'error'
            result['error_message'] = f'Ошибка подключения к Twitter/X: {str(e)}'
            result['details'] = {'connection_error': str(e)}
        except Exception as e:
            result['status'] = 'error'
            result['error_message'] = f'Неожиданная ошибка: {str(e)}'
            result['details'] = {'unexpected_error': str(e)}

        return result

    def _validate_pinterest(self, result: Dict) -> Dict:
        """Проверка Pinterest"""
        try:
            # Pinterest требует API ключи, проверяем базовую доступность
            url = "https://pinterest.com"

            response = self.session.get(url, timeout=10)

            if response.status_code == 200:
                result['status'] = 'warning'
                result['error_message'] = 'Доступен, но требует API ключи для парсинга'
                result['details'] = {
                    'accessible': True,
                    'requires_auth': True,
                    'status_code': response.status_code
                }
            else:
                result['status'] = 'error'
                result['error_message'] = f'Недоступен (код: {response.status_code})'
                result['details'] = {'status_code': response.status_code}

        except requests.exceptions.Timeout:
            result['status'] = 'error'
            result['error_message'] = 'Таймаут подключения к Pinterest'
            result['details'] = {'timeout': True}
        except requests.exceptions.RequestException as e:
            result['status'] = 'error'
            result['error_message'] = f'Ошибка подключения к Pinterest: {str(e)}'
            result['details'] = {'connection_error': str(e)}
        except Exception as e:
            result['status'] = 'error'
            result['error_message'] = f'Неожиданная ошибка: {str(e)}'
            result['details'] = {'unexpected_error': str(e)}

        return result

    def validate_all_sources(self) -> List[Dict]:
        """
        Проверяет все источники

        Returns:
            List[Dict]: Список результатов проверки всех источников
        """
        results = []

        for source_key in self.sources.keys():
            result = self.validate_source(source_key)
            results.append(result)

            # Небольшая пауза между проверками
            time.sleep(0.5)

        return results

    def get_working_sources(self) -> List[str]:
        """
        Возвращает список работающих источников

        Returns:
            List[str]: Список ключей работающих источников
        """
        working = []

        for source_key in self.sources.keys():
            result = self.validate_source(source_key)
            if result['status'] == 'success':
                working.append(source_key)

        return working

    def is_source_available(self, source_key: str) -> bool:
        """
        Быстрая проверка доступности источника

        Args:
            source_key: Ключ источника

        Returns:
            bool: True если источник доступен
        """
        try:
            result = self.validate_source(source_key)
            return result['status'] in ['success', 'warning']
        except Exception:
            return False

# Глобальный экземпляр валидатора
source_validator = SourceValidator()