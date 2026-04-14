import requests
import feedparser
import logging
from typing import List, Dict
from datetime import datetime, timedelta
import re
import config

logger = logging.getLogger(__name__)

class YouTubeShortsSource:
    """
    Парсер YouTube Shorts через RSS и публичные методы.
    Обходим необходимость в API ключах, используя RSS-фиды каналов.
    """
    
    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
        })
    
    def fetch_trends(self, max_items: int = None) -> List[Dict]:
        """
        Собирает популярные Shorts через известные каналы и поиск
        
        Returns:
            List[Dict]: Список видео с метриками
        """
        try:
            # Валидация параметров
            if max_items is None:
                max_items = config.MAX_ITEMS_PER_SOURCE
            elif max_items <= 0:
                raise ValueError(f"max_items должно быть положительным, получено: {max_items}")
            
            videos = []
            failed_channels = []
            
            # Список популярных каналов с разным контентом (можно расширять)
            # УБРАНЫ музыкальные и развлекательные каналы
            popular_channels = [
                'UCq-Fj5jknLsUf-MWSy4_brA',  # Tasty (еда)
                'UC295-Dw_tDNtZXFeAPAW6Aw',  # 5-Minute Crafts (лайфхаки)
            ]
            
            # Черный список слов в названии (фильтруем музыку и развлечения)
            blacklist_keywords = [
                'music', 'song', 'official', 'audio', 'lyric', 'mv', 'clip',
                'музыка', 'песня', 'клип', 'трек', 'альбом', 'концерт',
                't-series', 'tseries', 'blackpink', 'bts'
            ]
            
            for channel_id in popular_channels:
                try:
                    channel_videos = self._fetch_channel_shorts(channel_id)
                    
                    if not channel_videos:
                        logger.warning(f"Не получено видео из канала {channel_id}")
                        failed_channels.append(channel_id)
                        continue
                    
                    # Фильтруем по blacklist с валидацией
                    filtered = []
                    for video in channel_videos:
                        try:
                            title = video.get('title', '')
                            if not title:
                                continue
                                
                            title_lower = title.lower()
                            if not any(keyword in title_lower for keyword in blacklist_keywords):
                                filtered.append(video)
                        except Exception as e:
                            logger.warning(f"Ошибка фильтрации видео: {e}")
                            continue
                    
                    videos.extend(filtered)
                    
                    if len(videos) >= max_items:
                        break
                        
                except Exception as e:
                    logger.error(f"Ошибка обработки канала {channel_id}: {e}")
                    failed_channels.append(channel_id)
                    continue
            
            # Валидация результатов
            if not videos and failed_channels:
                logger.warning(f"Все каналы ({', '.join(failed_channels)}) недоступны")
                return []
            
            # Сортируем по просмотрам (оценочно) с безопасной обработкой
            try:
                videos = sorted(videos, key=lambda x: max(0, x.get('score', 0)), reverse=True)
                videos = videos[:max_items]
            except Exception as e:
                logger.error(f"Ошибка сортировки видео: {e}")
                # Возвращаем несортированные видео при ошибке
                videos = videos[:max_items]
            
            logger.info(f"✓ YouTube Shorts: собрано {len(videos)} видео из {len(popular_channels)} каналов")
            if failed_channels:
                logger.warning(f"Недоступные каналы: {', '.join(failed_channels)}")
            
            return videos
            
        except Exception as e:
            logger.error(f"✗ Критическая ошибка при сборе данных из YouTube Shorts: {e}")
            return []
    
    def _fetch_channel_shorts(self, channel_id: str) -> List[Dict]:
        """Получает видео канала через RSS"""
        try:
            # Валидация channel_id
            if not channel_id or not isinstance(channel_id, str):
                raise ValueError(f"Некорректный channel_id: {channel_id}")
            
            # RSS фид канала
            rss_url = f"https://www.youtube.com/feeds/videos.xml?channel_id={channel_id}"
            
            try:
                feed = feedparser.parse(rss_url)
            except Exception as e:
                logger.error(f"Ошибка парсинга RSS для канала {channel_id}: {e}")
                return []
            
            # Валидация ответа RSS
            if not hasattr(feed, 'entries') or not feed.entries:
                logger.warning(f"Пустой или некорректный RSS ответ для канала {channel_id}")
                return []
            
            videos = []
            cutoff_date = datetime.now() - timedelta(days=config.DAYS_LOOKBACK)
            
            for i, entry in enumerate(feed.entries[:20]):  # Берем последние 20 видео
                try:
                    # Валидация обязательных полей
                    if not hasattr(entry, 'title') or not entry.title:
                        logger.warning(f"Пропуск видео {i}: отсутствует заголовок")
                        continue
                    
                    # Парсим даты публикации с валидацией
                    try:
                        if hasattr(entry, 'published_parsed') and entry.published_parsed:
                            published = datetime(*entry.published_parsed[:6])
                        else:
                            logger.warning(f"Пропуск видео {i}: отсутствует дата публикации")
                            continue
                    except (ValueError, TypeError) as e:
                        logger.warning(f"Ошибка парсинга даты видео {i}: {e}")
                        continue
                    
                    if published < cutoff_date:
                        continue
                    
                    # Проверяем, что это Shorts (по длительности или хэштегам)
                    title = entry.title.lower()
                    is_short = any(keyword in title for keyword in ['#shorts', 'short', '60sec', '60s'])
                    
                    # Извлекаем ID видео с безопасной обработкой
                    try:
                        if hasattr(entry, 'yt_videoid'):
                            video_id = entry.yt_videoid
                        elif hasattr(entry, 'id') and entry.id:
                            video_id = entry.id.split(':')[-1]
                        else:
                            logger.warning(f"Пропуск видео {i}: не удалось извлечь ID")
                            continue
                    except Exception as e:
                        logger.warning(f"Ошибка извлечения ID видео {i}: {e}")
                        continue
                    
                    # Получаем дополнительные данные с обработкой ошибок
                    try:
                        video_data = self._get_video_stats(video_id)
                    except Exception as e:
                        logger.warning(f"Ошибка получения статистики видео {video_id}: {e}")
                        video_data = {'views': 0, 'likes': 0, 'comments': 0}
                    
                    # Формируем данные видео с валидацией
                    video = {
                        'id': video_id,
                        'title': entry.title[:500],  # Ограничиваем длину
                        'url': f"https://www.youtube.com/shorts/{video_id}",
                        'published': published.isoformat(),
                        'author': getattr(entry, 'author', 'Unknown')[:100],  # Ограничиваем длину
                        'is_short': is_short,
                        'score': max(0, video_data.get('views', 0)),  # Защита от отрицательных значений
                        'views': max(0, video_data.get('views', 0)),
                        'likes': max(0, video_data.get('likes', 0)),
                        'comments': max(0, video_data.get('comments', 0)),
                    }
                    
                    videos.append(video)
                    
                except Exception as e:
                    logger.warning(f"Ошибка обработки видео {i} из канала {channel_id}: {e}")
                    continue
            
            logger.info(f"Получено {len(videos)} видео из канала {channel_id}")
            return videos
            
        except Exception as e:
            logger.error(f"Критическая ошибка при получении RSS канала {channel_id}: {e}")
            return []
    
    def _get_video_stats(self, video_id: str) -> Dict:
        """
        Пытается получить базовые статистики видео через публичную страницу
        ВНИМАНИЕ: это упрощенный метод, в продакшене нужен YouTube Data API
        """
        try:
            # Валидация video_id
            if not video_id or not isinstance(video_id, str):
                raise ValueError(f"Некорректный video_id: {video_id}")
            
            url = f"https://www.youtube.com/watch?v={video_id}"
            
            try:
                response = self.session.get(url, timeout=10)
                response.raise_for_status()
            except requests.exceptions.Timeout:
                logger.warning(f"Таймаут при получении статистики видео {video_id}")
                return {'views': 0, 'likes': 0, 'comments': 0}
            except requests.exceptions.RequestException as e:
                logger.warning(f"Ошибка запроса статистики видео {video_id}: {e}")
                return {'views': 0, 'likes': 0, 'comments': 0}
            
            stats = {
                'views': 0,
                'likes': 0,
                'comments': 0
            }
            
            # Валидация ответа
            if not response.text:
                logger.warning(f"Пустой ответ для видео {video_id}")
                return stats
            
            # Простой парсинг из HTML с обработкой ошибок
            try:
                text = response.text
                
                # Ищем просмотры с валидацией
                views_match = re.search(r'"viewCount":"(\d+)"', text)
                if views_match and views_match.group(1):
                    try:
                        stats['views'] = int(views_match.group(1))
                    except ValueError:
                        logger.warning(f"Некорректное значение просмотров для видео {video_id}")
                
                # Ищем лайки (примерная оценка)
                likes_match = re.search(r'"likeCount":"(\d+)"', text)
                if likes_match and likes_match.group(1):
                    try:
                        stats['likes'] = int(likes_match.group(1))
                    except ValueError:
                        logger.warning(f"Некорректное значение лайков для видео {video_id}")
                
            except Exception as e:
                logger.warning(f"Ошибка парсинга статистики видео {video_id}: {e}")
            
            return stats
            
        except Exception as e:
            logger.error(f"Критическая ошибка получения статистики видео {video_id}: {e}")
            return {'views': 0, 'likes': 0, 'comments': 0}
    
    def get_source_name(self) -> str:
        return "youtube_shorts"


# Альтернативный подход через поиск (без API ключа сложнее, но возможен)
class YouTubeShortsSearchSource:
    """
    Альтернативный парсер через поиск на YouTube
    Менее стабильный, но может найти более актуальный контент
    """
    
    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
        })
    
    def search_shorts(self, query: str = "trending", max_results: int = 20) -> List[Dict]:
        """
        Поиск Shorts по запросу
        ВНИМАНИЕ: требует парсинга HTML, может сломаться при изменении структуры YouTube
        """
        # Этот метод требует более сложной реализации с парсингом динамического контента
        # Для MVP используем основной метод через RSS
        print("[WARN] Поиск Shorts требует дополнительной реализации")
        return []
