"""
Утилиты для SMM Trend Agent
"""
import time
import logging
from functools import wraps
from typing import Callable, Any, Dict

logger = logging.getLogger(__name__)


class RateLimiter:
    """Адаптивный rate limiter с автоматической настройкой задержек"""

    def __init__(self, max_calls: int = 10, time_window: float = 60.0, adaptive: bool = True):
        """
        Инициализация rate limiter'а

        Args:
            max_calls: Максимальное количество вызовов в окне времени
            time_window: Размер окна времени в секундах
            adaptive: Включить адаптивную настройку задержек
        """
        self.max_calls = max_calls
        self.time_window = time_window
        self.calls = []
        self.adaptive = adaptive
        self.consecutive_errors = 0
        self.last_error_time = 0

    def __call__(self, func: Callable) -> Callable:
        """Декоратор для применения rate limiting с адаптивными задержками"""
        @wraps(func)
        def wrapper(*args, **kwargs) -> Any:
            now = time.time()

            # Очищаем старые вызовы
            self.calls = [call for call in self.calls if now - call < self.time_window]

            # Адаптивная логика: увеличиваем задержку при ошибках
            adaptive_delay = 0
            if self.adaptive and self.consecutive_errors > 0:
                adaptive_delay = min(self.consecutive_errors * 2.0, 30.0)  # Макс 30 сек
                logger.info(f"Адаптивная задержка: {adaptive_delay:.1f} сек из-за {self.consecutive_errors} ошибок подряд")

                # Сбрасываем счетчик ошибок при успешных вызовах
                if now - self.last_error_time > 300:  # 5 минут
                    self.consecutive_errors = 0

            if len(self.calls) >= self.max_calls:
                # Вычисляем время ожидания
                oldest_call = min(self.calls)
                wait_time = self.time_window - (now - oldest_call)

                # Применяем адаптивную задержку
                if self.adaptive and self.consecutive_errors > 0:
                    wait_time = max(wait_time, adaptive_delay)

                logger.warning(f"Rate limit достигнут, ждем {wait_time:.1f} секунд")
                time.sleep(wait_time)

            try:
                result = func(*args, **kwargs)
                # Сбрасываем счетчик ошибок при успехе
                if self.adaptive:
                    self.consecutive_errors = 0
                return result
            except Exception as e:
                # Увеличиваем счетчик ошибок
                if self.adaptive:
                    self.consecutive_errors += 1
                    self.last_error_time = now
                raise

            finally:
                self.calls.append(now)

        return wrapper


# Глобальные rate limiter'ы для разных API
openrouter_limiter = RateLimiter(max_calls=20, time_window=60.0)  # 20 запросов в минуту
hackernews_limiter = RateLimiter(max_calls=30, time_window=60.0)  # 30 запросов в минуту


def with_retry(max_retries: int = 3, delay: float = 1.0, backoff: float = 2.0):
    """
    Декоратор для повторных попыток при ошибках

    Args:
        max_retries: Максимальное количество попыток
        delay: Начальная задержка между попытками
        backoff: Множитель для увеличения задержки
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        def wrapper(*args, **kwargs) -> Any:
            current_delay = delay
            last_exception = None

            for attempt in range(max_retries):
                try:
                    return func(*args, **kwargs)
                except Exception as e:
                    last_exception = e
                    if attempt < max_retries - 1:
                        logger.warning(f"Попытка {attempt + 1} не удалась: {e}. Ждем {current_delay:.1f} сек...")
                        time.sleep(current_delay)
                        current_delay *= backoff
                    else:
                        logger.error(f"Все {max_retries} попыток не удались. Последняя ошибка: {e}")
                        raise last_exception

            # Это не должно достигаться, но на всякий случай
            raise last_exception

        return wrapper

    return decorator


def sanitize_text(text: str, max_length: int = 10000) -> str:
    """
    Санитизация текста для безопасной обработки

    Args:
        text: Исходный текст
        max_length: Максимальная длина текста

    Returns:
        Санитизированный текст
    """
    if not text:
        return ""

    # Ограничиваем длину
    if len(text) > max_length:
        text = text[:max_length]
        logger.debug(f"Текст обрезан до {max_length} символов")

    # Экранируем HTML теги для защиты от XSS
    text = text.replace('<', '<').replace('>', '>')
    
    # Дополнительная защита от опасных паттернов
    dangerous_patterns = [
        'javascript:',
        'vbscript:',
        'onload=',
        'onerror=',
        'onclick=',
        'onmouseover=',
        'onfocus=',
        'onblur=',
        'onchange=',
        'onsubmit=',
        'eval(',
        'alert(',
        'confirm(',
        'prompt(',
        'document.cookie',
        'window.location',
        'innerHTML',
        'outerHTML'
    ]
    
    text_lower = text.lower()
    for pattern in dangerous_patterns:
        if pattern in text_lower:
            # Заменяем опасные паттерны на безопасные
            safe_pattern = pattern.replace('=', ' ').replace('(', ' ').replace(')', ' ')
            text = text.replace(pattern, safe_pattern)

    # Убираем лишние пробелы
    return text.strip()


def validate_post_data(post: Dict) -> bool:
    """
    Валидация данных поста

    Args:
        post: Словарь с данными поста

    Returns:
        True если данные валидны
    """
    if not isinstance(post, dict):
        logger.warning("Post data is not a dictionary")
        return False

    # Проверяем наличие обязательных полей
    required_fields = ["title"]
    for field in required_fields:
        if field not in post or not post[field]:
            logger.warning(f"Missing required field: {field}")
            return False

    # Проверяем разумные ограничения
    if len(post.get("title", "")) > 500:
        logger.warning("Post title too long")
        return False

    if "text" in post and len(post.get("text", "")) > 20000:
        logger.warning("Post text too long")
        return False

    return True
