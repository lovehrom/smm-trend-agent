from typing import List, Dict
from datetime import datetime, timedelta
import config

class MetricsFilter:
    """
    Фильтрует контент по объективным метрикам перед отправкой в AI
    """
    
    def __init__(self):
        self.min_views = config.MIN_VIEWS_THRESHOLD
        self.min_engagement_ratio = config.MIN_ENGAGEMENT_RATIO
        self.days_lookback = config.DAYS_LOOKBACK
    
    def filter_items(self, items: List[Dict], source_type: str, niche: str = None) -> List[Dict]:
        """
        Фильтрует элементы по метрикам
        
        Args:
            items: Список элементов для фильтрации
            source_type: Тип источника (hackernews, youtube_shorts, etc)
            niche: Ниша для дополнительной фильтрации по релевантности
        
        Returns:
            Отфильтрованный и обогащенный список
        """
        filtered = []
        
        for item in items:
            try:
                # Проверяем свежесть
                if not self._is_fresh(item):
                    continue
                
                # Нормализуем метрики в зависимости от источника
                normalized = self._normalize_metrics(item, source_type)
                
                # Применяем фильтры
                if not self._passes_filters(normalized):
                    continue
                
                # Добавляем в результат
                filtered.append(normalized)
                
            except Exception as e:
                print(f"Ошибка фильтрации элемента: {e}")
                continue
        
        # Если указана ниша, применяем фильтрацию по релевантности
        if niche:
            # Применяем фильтрацию по релевантности ниши
            filtered_with_relevance = self.filter_by_niche_relevance(filtered, niche)
            
            # Используем только релевантные элементы
            final_filtered = filtered_with_relevance
            
            # Сортируем по релевантности (вовлеченность * свежесть)
            final_filtered = sorted(final_filtered, key=lambda x: x.get('relevance_score', 0), reverse=True)
            
            print(f"  Отфильтровано: {len(final_filtered)} из {len(items)} элементов (с учетом ниши)")
            return final_filtered
        
        # Сортируем по релевантности (вовлеченность * свежесть)
        filtered = sorted(filtered, key=lambda x: x.get('relevance_score', 0), reverse=True)
        
        print(f"  Отфильтровано: {len(filtered)} из {len(items)} элементов")
        return filtered
    
    def _is_fresh(self, item: Dict) -> bool:
        """Проверяет свежесть контента"""
        try:
            cutoff_date = datetime.now() - timedelta(days=self.days_lookback)
            
            # Пытаемся получить дату из разных полей
            date_str = item.get('time') or item.get('published') or item.get('created_at')
            
            if not date_str:
                return True  # Если даты нет, пропускаем (лучше включить, чем потерять)
            
            if isinstance(date_str, str):
                item_date = datetime.fromisoformat(date_str.replace('Z', '+00:00'))
            else:
                item_date = date_str
            
            return item_date >= cutoff_date
            
        except Exception as e:
            print(f"Ошибка проверки свежести: {e}")
            return True
    
    def _normalize_metrics(self, item: Dict, source_type: str) -> Dict:
        """
        Нормализует метрики под единый формат
        """
        normalized = item.copy()
        
        if source_type == "hackernews":
            # HN: score = upvotes, comments = комментарии
            views = item.get('score', 0) * 10  # Примерная оценка просмотров
            likes = item.get('score', 0)
            engagement = likes + item.get('comments', 0)
            
            normalized['views'] = views
            normalized['likes'] = likes
            normalized['engagement'] = engagement
            # Если просмотров нет, вовлеченность равна 0
            normalized['engagement_ratio'] = engagement / views if views > 0 else 0
        
        elif source_type == "youtube_shorts":
            # YouTube: есть прямые метрики
            views = item.get('views', 0)
            likes = item.get('likes', 0)
            comments = item.get('comments', 0)
            engagement = likes + comments
            
            normalized['views'] = views
            normalized['likes'] = likes
            normalized['engagement'] = engagement
            # Если просмотров нет, вовлеченность равна 0
            normalized['engagement_ratio'] = engagement / views if views > 0 else 0
        
        elif source_type == "reddit":
            # Reddit: score = upvotes - downvotes
            views = item.get('views', 0)
            likes = item.get('score', 0)  # Используем score как лайки
            comments = item.get('num_comments', 0)
            engagement = likes + comments
            
            normalized['views'] = views
            normalized['likes'] = likes
            normalized['engagement'] = engagement
            # Если просмотров нет, вовлеченность равна 0
            normalized['engagement_ratio'] = engagement / views if views > 0 else 0
        
        elif source_type == "twitter":
            # Twitter: отдельные метрики
            views = item.get('views', 0)
            likes = item.get('favorite_count', 0)
            comments = item.get('reply_count', 0)
            retweets = item.get('retweet_count', 0)
            engagement = likes + comments + retweets
            
            normalized['views'] = views
            normalized['likes'] = likes
            normalized['engagement'] = engagement
            # Если просмотров нет, вовлеченность равна 0
            normalized['engagement_ratio'] = engagement / views if views > 0 else 0
        
        elif source_type == "pinterest":
            # Pinterest: repins, saves, comments
            views = item.get('views', 0)
            repins = item.get('repins', 0)
            saves = item.get('saves', 0)
            comments = item.get('comments', 0)
            engagement = repins + saves + comments
            
            normalized['views'] = views
            normalized['likes'] = repins  # Используем repins как основной показатель
            normalized['engagement'] = engagement
            # Если просмотров нет, вовлеченность равна 0
            normalized['engagement_ratio'] = engagement / views if views > 0 else 0
        
        else:
            # Для неизвестных источников - базовые значения
            normalized['views'] = item.get('views', 0)
            normalized['likes'] = item.get('likes', 0)
            normalized['engagement'] = item.get('likes', 0)
            normalized['engagement_ratio'] = 0
        
        # Считаем общий score релевантности
        # Формула: вовлеченность * свежесть_бонус
        freshness_bonus = self._calculate_freshness_bonus(item)
        normalized['relevance_score'] = normalized['engagement_ratio'] * freshness_bonus * 1000
        
        return normalized
    
    def filter_by_niche_relevance(self, items: List[Dict], niche: str) -> List[Dict]:
        """
        Фильтрует элементы по релевантности ниши с учетом синонимов и связанных тем
        """
        # Расширяем ключевые слова ниши синонимами
        niche_lower = niche.lower()
        niche_keywords = niche_lower.split()
        
        # Добавляем связанные слова для мебели
        related_keywords = {
            'мебель': ['мебели', 'мебельная', 'гарнитур', 'комплект', 'диван', 'кровать',
                      'стол', 'стул', 'шкаф', 'тумба', 'полка', 'кресло'],
            'каркасная': ['каркас', 'каркасом', 'каркасные', 'рама', 'рамной', 'конструкция'],
            'каркасная мебель': ['мебель на каркасе', 'каркасная мебель', 'рамная мебель',
                               'модульная мебель', 'сборная мебель'],
            'магазин': ['магазин', 'продажа', 'купить', 'цена', 'стоимость', 'заказ', 'доставка'],
            'производство': ['производство', 'изготовление', 'фабрика', 'завод', 'цех']
        }
        
        # Собираем все релевантные ключевые слова
        all_keywords = set(niche_keywords)
        for base_word, synonyms in related_keywords.items():
            if base_word in niche_lower:
                all_keywords.update(synonyms)
        
        filtered = []
        
        for item in items:
            title_lower = item.get('title', '').lower()
            text_lower = item.get('text', '').lower()
            tags_lower = ' '.join(item.get('tags', [])).lower()
            
            # Объединяем весь текст для поиска
            combined_text = f"{title_lower} {text_lower} {tags_lower}"
            
            # Проверяем наличие ключевых слов с весами
            relevance_score = 0
            exact_match = False
            
            # Точное совпадение ниши имеет высший приоритет
            if niche_lower in combined_text:
                relevance_score += 10
                exact_match = True
            
            # Проверяем каждое ключевое слово
            for keyword in all_keywords:
                if keyword in combined_text:
                    # Заголовок важнее текста
                    if keyword in title_lower:
                        relevance_score += 3
                    else:
                        relevance_score += 1
            
            # Дополнительный балл за теги
            for keyword in all_keywords:
                if keyword in tags_lower:
                    relevance_score += 2
            
            # Устанавливаем минимальный порог релевантности
            # Если есть хотя бы одно ключевое слово из ниши - включаем
            # Если релевантных элементов слишком мало, снижаем порог
            if relevance_score >= 1:  # Минимум 1 балл (любое ключевое слово)
                # Сохраняем исходный relevance_score и добавляем niche_relevance
                original_score = item.get('relevance_score', 0)
                item['niche_relevance'] = relevance_score
                # Комбинируем оценки: 70% метрики + 30% релевантность ниши
                item['relevance_score'] = original_score * 0.7 + relevance_score * 0.3
                filtered.append(item)
            
            # Если слишком мало релевантных элементов, включаем нерелевантные с хорошими метриками
            if len(filtered) < 5:  # Если меньше 5 релевантных элементов
                # Добавляем топ элементов по метрикам
                top_items_by_metrics = sorted(items, key=lambda x: x.get('relevance_score', 0), reverse=True)[:5]
                for item in top_items_by_metrics:
                    if item not in filtered:
                        original_score = item.get('relevance_score', 0)
                        item['niche_relevance'] = 0  # Низкая релевантность ниши
                        item['relevance_score'] = original_score * 0.9 + 0 * 0.1  # 90% метрики
                        filtered.append(item)
        
        # Сортируем по комбинированной релевантности
        return sorted(filtered, key=lambda x: x['relevance_score'], reverse=True)
    
    def _calculate_freshness_bonus(self, item: Dict) -> float:
        """
        Бонус за свежесть (чем свежее - тем выше)
        1.0 = сегодня, 0.5 = неделю назад
        """
        try:
            date_str = item.get('time') or item.get('published') or item.get('created_at')
            if not date_str:
                return 0.7  # средний бонус если даты нет
            
            if isinstance(date_str, str):
                item_date = datetime.fromisoformat(date_str.replace('Z', '+00:00'))
            else:
                item_date = date_str
            
            days_ago = (datetime.now() - item_date).days
            
            # Линейное убывание от 1.0 до 0.3 за неделю
            bonus = max(0.3, 1.0 - (days_ago / self.days_lookback * 0.7))
            return bonus
            
        except Exception:
            return 0.7
    
    def _passes_filters(self, item: Dict) -> bool:
        """
        Проверяет, проходит ли элемент базовые фильтры
        """
        # Минимум просмотров
        if item.get('views', 0) < self.min_views:
            return False
        
        # Минимальное вовлечение
        if item.get('engagement_ratio', 0) < self.min_engagement_ratio:
            return False
        
        # Должен быть заголовок
        if not item.get('title', '').strip():
            return False
        
        return True
    
    def get_top_items(self, items: List[Dict], limit: int = 20) -> List[Dict]:
        """
        Возвращает топ N элементов после фильтрации
        """
        return items[:limit]
