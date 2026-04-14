"""
Модуль для мониторинга производительности и сбора метрик
"""
import time
import logging
from typing import Dict, List, Optional
from collections import defaultdict
from functools import wraps
import threading

logger = logging.getLogger(__name__)


class PerformanceMonitor:
    """Монитор производительности системы"""

    def __init__(self):
        self.metrics = defaultdict(list)
        self.start_time = time.time()
        self.lock = threading.Lock()

    def record_metric(self, name: str, value: float, tags: Optional[Dict] = None):
        """Записать метрику"""
        with self.lock:
            metric_data = {
                'value': value,
                'timestamp': time.time(),
                'tags': tags or {}
            }
            self.metrics[name].append(metric_data)

            # Ограничиваем количество метрик для предотвращения утечки памяти
            if len(self.metrics[name]) > 1000:
                self.metrics[name] = self.metrics[name][-500:]

    def get_metric_avg(self, name: str, last_n: Optional[int] = None) -> Optional[float]:
        """Получить среднее значение метрики"""
        with self.lock:
            if name not in self.metrics:
                return None

            values = self.metrics[name]
            if last_n:
                values = values[-last_n:]

            if not values:
                return None

            return sum(v['value'] for v in values) / len(values)

    def get_metric_count(self, name: str) -> int:
        """Получить количество записей метрики"""
        with self.lock:
            return len(self.metrics.get(name, []))

    def get_summary(self) -> Dict:
        """Получить сводку метрик"""
        with self.lock:
            summary = {
                'total_metrics': sum(len(v) for v in self.metrics.values()),
                'metric_types': list(self.metrics.keys()),
                'uptime_seconds': time.time() - self.start_time
            }

            # Средние значения для основных метрик
            for metric_name in self.metrics.keys():
                avg = self.get_metric_avg(metric_name)
                if avg is not None:
                    summary[f'avg_{metric_name}'] = avg

            return summary


class APIMonitor:
    """Монитор API вызовов"""

    def __init__(self, monitor: PerformanceMonitor):
        self.monitor = monitor
        self.api_calls = 0
        self.errors = 0

    def record_api_call(self, endpoint: str, duration: float, success: bool = True, error_type: Optional[str] = None):
        """Записать API вызов"""
        self.api_calls += 1

        tags = {'endpoint': endpoint, 'success': success}
        if error_type:
            tags['error_type'] = error_type
            self.errors += 1

        self.monitor.record_metric('api_call_duration', duration, tags)
        self.monitor.record_metric('api_call_count', 1, {'endpoint': endpoint, 'success': success})

    def get_stats(self) -> Dict:
        """Получить статистику API"""
        return {
            'total_calls': self.api_calls,
            'error_count': self.errors,
            'error_rate': self.errors / max(self.api_calls, 1),
            'avg_duration': self.monitor.get_metric_avg('api_call_duration')
        }


# Глобальный монитор
global_monitor = PerformanceMonitor()
api_monitor = APIMonitor(global_monitor)


def monitor_api_call(endpoint: str):
    """Декоратор для мониторинга API вызовов"""
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            start_time = time.time()
            success = True
            error_type = None

            try:
                result = func(*args, **kwargs)
                return result
            except Exception as e:
                success = False
                error_type = type(e).__name__
                raise
            finally:
                duration = time.time() - start_time
                api_monitor.record_api_call(endpoint, duration, success, error_type)

        return wrapper
    return decorator


def monitor_performance(metric_name: str):
    """Декоратор для мониторинга производительности функций"""
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            start_time = time.time()

            try:
                result = func(*args, **kwargs)
                return result
            finally:
                duration = time.time() - start_time
                global_monitor.record_metric(metric_name, duration)

        return wrapper
    return decorator


def log_performance_summary():
    """Записать сводку производительности в лог"""
    summary = global_monitor.get_summary()
    api_stats = api_monitor.get_stats()

    logger.info("=" * 60)
    logger.info("ОТЧЕТ ПРОИЗВОДИТЕЛЬНОСТИ")
    logger.info("=" * 60)
    logger.info(f"Всего метрик: {summary['total_metrics']}")
    logger.info(f"Типы метрик: {', '.join(summary['metric_types'])}")

    for key, value in summary.items():
        if key.startswith('avg_'):
            metric_name = key[4:]  # Убираем префикс 'avg_'
            logger.info(f"Среднее {metric_name}: {value:.3f} сек")

    logger.info(f"API вызовов: {api_stats['total_calls']}")
    logger.info(f"Ошибок API: {api_stats['error_count']} ({api_stats['error_rate']:.1%})")
    if api_stats['avg_duration']:
        logger.info(f"Среднее время API: {api_stats['avg_duration']:.3f} сек")

    logger.info(f"Uptime: {summary.get('uptime_seconds', 0):.0f} сек")
    logger.info("=" * 60)
