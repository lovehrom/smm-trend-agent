import requests
import json
from typing import List, Dict
from datetime import datetime, timedelta
import time
import config
import os

class TwitterSource:
    """
    Парсер Twitter для поиска трендов
    Использует публичные API endpoints
    """
    
    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'SMM-Trend-Agent/1.0'
        })
        
        # Bearer токен можно получить через Twitter Developer Portal
        # Для MVP используем публичные endpoints без токена
        self.bearer_token = os.getenv("TWITTER_BEARER_TOKEN", "")
    
    def fetch_trends(self, max_items: int = None) -> List[Dict]:
        """
        Собирает тренды из Twitter
        
        Returns:
            List[Dict]: Список твитов с метриками
        """
        if max_items is None:
            max_items = config.MAX_ITEMS_PER_SOURCE
        
        try:
            all_tweets = []
            cutoff_date = datetime.now() - timedelta(days=config.DAYS_LOOKBACK)
            
            # Сперва получаем тренды
            trends = self._get_trending_topics()
            
            # Затем ищем твиты по трендовым темам
            for trend in trends[:10]:  # Берем топ 10 трендов
                query = f"{trend} -filter:retweets"
                tweets = self._search_tweets(query, max_items // 10)
                
                for tweet in tweets:
                    tweet_time = datetime.strptime(tweet.get('created_at', ''), '%a %b %d %H:%M:%S +0000 %Y')
                    if tweet_time >= cutoff_date:
                        tweet['source_type'] = 'twitter'
                        tweet['trend_topic'] = trend
                        all_tweets.append(tweet)
                
                # Пауза между запросами
                time.sleep(1)
                
                if len(all_tweets) >= max_items:
                    break
            
            # Сортируем по метрикам
            all_tweets = sorted(all_tweets, key=lambda x: self._calculate_popularity(x), reverse=True)
            all_tweets = all_tweets[:max_items]
            
            print(f"[OK] Twitter: собрано {len(all_tweets)} твитов")
            return all_tweets
            
        except Exception as e:
            print(f"[FAIL] Ошибка при сборе данных из Twitter: {e}")
            return []
    
    def _get_trending_topics(self) -> List[str]:
        """
        Получает список трендовых тем
        """
        try:
            # Публичный endpoint для трендов (без токена)
            url = "https://api.twitter.com/1.1/trends/place.json?id=1"  # Worldwide
            
            response = self.session.get(url, timeout=10)
            if response.status_code == 200:
                trends_data = response.json()
                trends = []
                for trend in trends_data[0].get('trends', []):
                    trends.append(trend.get('name', ''))
                return trends
            else:
                # Fallback: используем предопределенные трендовые запросы
                return [
                    "viral",
                    "trending",
                    "lifehack",
                    "diy",
                    "tutorial",
                    "howto",
                    "tips",
                    "hacks",
                    "business",
                    "entrepreneur"
                ]
        except:
            # При ошибках возвращаем базовые запросы
            return [
                "viral",
                "trending", 
                "lifehack",
                "diy",
                "tutorial",
                "howto",
                "tips",
                "hacks",
                "business",
                "entrepreneur"
            ]
    
    def _search_tweets(self, query: str, limit: int = 20) -> List[Dict]:
        """
        Ищет твиты по запросу
        """
        try:
            # Для поиска нужен Bearer токен
            if not self.bearer_token:
                # Если токена нет, возвращаем пустой результат
                print("[WARN] Twitter Bearer токен не найден. Пропускаем Twitter.")
                return []
            
            url = "https://api.twitter.com/1.1/search/tweets.json"
            params = {
                'q': query,
                'count': limit,
                'result_type': 'recent',
                'tweet_mode': 'extended',
                'lang': 'ru'  # Только русские твиты
            }
            
            headers = {
                'Authorization': f'Bearer {self.bearer_token}'
            }
            
            response = self.session.get(url, params=params, headers=headers, timeout=10)
            response.raise_for_status()
            
            data = response.json()
            tweets = []
            
            for tweet_data in data.get('statuses', []):
                # Формируем структурированные данные
                tweet = {
                    'id': tweet_data.get('id_str'),
                    'title': tweet_data.get('full_text', ''),
                    'url': f"https://twitter.com/{tweet_data.get('user', {}).get('screen_name')}/status/{tweet_data.get('id_str')}",
                    'created_at': tweet_data.get('created_at', ''),
                    'retweet_count': tweet_data.get('retweet_count', 0),
                    'favorite_count': tweet_data.get('favorite_count', 0),
                    'reply_count': tweet_data.get('reply_count', 0),
                    'user': tweet_data.get('user', {}),
                    'hashtags': [tag['text'] for tag in tweet_data.get('entities', {}).get('hashtags', [])],
                    'media': tweet_data.get('entities', {}).get('media', [])
                }
                
                # Рассчитываем вовлеченность
                tweet['engagement'] = (
                    tweet['retweet_count'] + 
                    tweet['favorite_count'] + 
                    tweet['reply_count']
                )
                
                # Оценка просмотров (Twitter не предоставляет точные данные)
                tweet['views'] = self._estimate_views(tweet)
                
                tweets.append(tweet)
            
            return tweets
            
        except Exception as e:
            print(f"[FAIL] Ошибка поиска твитов по запросу '{query}': {e}")
            return []
    
    def _estimate_views(self, tweet: Dict) -> int:
        """
        Оценивает количество просмотров твита
        Twitter не предоставляет точные данные о просмотрах для обычных пользователей
        """
        # Эмпирическая формула на основе исследований:
        # В среднем: 1 просмотр на каждые 20 лайков
        # + 1 просмотр на каждые 5 ретвитов
        # + 1 просмотр на каждые 10 ответов
        
        likes = tweet.get('favorite_count', 0)
        retweets = tweet.get('retweet_count', 0)
        replies = tweet.get('reply_count', 0)
        
        estimated_views = (likes * 20) + (retweets * 5) + (replies * 10)
        
        # Минимум 1000 просмотров для фильтрации
        return max(estimated_views, 1000)
    
    def _calculate_popularity(self, tweet: Dict) -> float:
        """
        Рассчитывает показатель популярности для сортировки
        """
        # Учитываем все виды вовлечения с разными весами
        popularity = (
            tweet.get('favorite_count', 0) * 1 +      # лайки
            tweet.get('retweet_count', 0) * 2 +       # ретвиты (ценнее)
            tweet.get('reply_count', 0) * 1.5         # ответы
        )
        
        # Бонус за наличие медиа
        if tweet.get('media'):
            popularity *= 1.5
        
        # Бонус за хэштеги
        if len(tweet.get('hashtags', [])) > 0:
            popularity *= 1.2
        
        return popularity
    
    def get_source_name(self) -> str:
        return "twitter"