"""
Система отчетов об ошибках и алертов
"""
import logging
import json
import os
from datetime import datetime
from typing import Dict, List, Optional
from collections import defaultdict

logger = logging.getLogger(__name__)


class ErrorReporter:
    """Система отчетов об ошибках"""

    def __init__(self, log_file: str = "error_reports.json"):
        self.log_file = log_file
        self.errors = defaultdict(list)
        self.load_errors()

    def load_errors(self):
        """Загрузить историю ошибок"""
        if os.path.exists(self.log_file):
            try:
                with open(self.log_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    for error_type, error_list in data.items():
                        self.errors[error_type] = error_list
            except Exception as e:
                logger.warning(f"Не удалось загрузить историю ошибок: {e}")

    def save_errors(self):
        """Сохранить историю ошибок"""
        try:
            # Ограничиваем количество ошибок на тип (последние 50)
            limited_errors = {}
            for error_type, error_list in self.errors.items():
                limited_errors[error_type] = error_list[-50:]

            with open(self.log_file, 'w', encoding='utf-8') as f:
                json.dump(limited_errors, f, ensure_ascii=False, indent=2)
        except Exception as e:
            logger.error(f"Не удалось сохранить историю ошибок: {e}")

    def report_error(self, error_type: str, message: str, context: Optional[Dict] = None):
        """Сообщить об ошибке"""
        error_entry = {
            'timestamp': datetime.now().isoformat(),
            'message': message,
            'context': context or {}
        }

        self.errors[error_type].append(error_entry)

        # Логируем в зависимости от типа ошибки
        if error_type in ['critical', 'api_error', 'data_error']:
            logger.error(f"[{error_type.upper()}] {message}")
        else:
            logger.warning(f"[{error_type.upper()}] {message}")

        # Автоматически сохраняем при критичных ошибках
        if error_type == 'critical':
            self.save_errors()

    def get_error_summary(self) -> Dict:
        """Получить сводку ошибок"""
        summary = {}
        for error_type, error_list in self.errors.items():
            summary[error_type] = {
                'count': len(error_list),
                'last_error': error_list[-1] if error_list else None
            }
        return summary

    def get_recent_errors(self, hours: int = 24) -> List[Dict]:
        """Получить недавние ошибки"""
        from datetime import timedelta
        cutoff_time = datetime.now() - timedelta(hours=hours)

        recent_errors = []
        for error_type, error_list in self.errors.items():
            for error in error_list:
                try:
                    error_time = datetime.fromisoformat(error['timestamp'])
                    if error_time > cutoff_time:
                        recent_errors.append({
                            'type': error_type,
                            **error
                        })
                except:
                    continue

        return sorted(recent_errors, key=lambda x: x['timestamp'], reverse=True)

    def check_error_thresholds(self) -> List[str]:
        """Проверить пороги ошибок и вернуть алерты"""
        alerts = []
        summary = self.get_error_summary()

        # Проверяем критические ошибки
        critical_count = summary.get('critical', {}).get('count', 0)
        if critical_count > 0:
            alerts.append(f"Обнаружено {critical_count} критических ошибок")

        # Проверяем API ошибки
        api_errors = summary.get('api_error', {}).get('count', 0)
        if api_errors > 10:
            alerts.append(f"Высокий уровень API ошибок: {api_errors}")

        # Проверяем недавние ошибки
        recent_errors = self.get_recent_errors(hours=1)
        if len(recent_errors) > 5:
            alerts.append(f"Много ошибок за последний час: {len(recent_errors)}")

        return alerts

    def clear_old_errors(self, days: int = 30):
        """Очистить старые ошибки"""
        from datetime import timedelta
        cutoff_time = datetime.now() - timedelta(days=days)

        for error_type in self.errors:
            self.errors[error_type] = [
                error for error in self.errors[error_type]
                if datetime.fromisoformat(error['timestamp']) > cutoff_time
            ]

        self.save_errors()
        logger.info(f"Очищены ошибки старше {days} дней")


# Глобальный репортер ошибок
error_reporter = ErrorReporter()


def report_error(error_type: str, message: str, context: Optional[Dict] = None):
    """Удобная функция для отчетов об ошибках"""
    error_reporter.report_error(error_type, message, context)


def check_alerts() -> List[str]:
    """Проверить алерты"""
    return error_reporter.check_error_thresholds()


def log_error_summary():
    """Записать сводку ошибок в лог"""
    summary = error_reporter.get_error_summary()
    recent_errors = error_reporter.get_recent_errors(hours=24)

    logger.info("=" * 60)
    logger.info("ОТЧЕТ ОБ ОШИБКАХ (последние 24 часа)")
    logger.info("=" * 60)

    if not summary:
        logger.info("Ошибок не обнаружено")
    else:
        for error_type, info in summary.items():
            logger.info(f"{error_type}: {info['count']} случаев")

        if recent_errors:
            logger.info(f"Последние ошибки: {len(recent_errors)}")

    alerts = check_alerts()
    if alerts:
        logger.warning("АКТИВНЫЕ АЛЕРТЫ:")
        for alert in alerts:
            logger.warning(f"  - {alert}")

    logger.info("=" * 60)
