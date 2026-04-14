import os
import sys
from pathlib import Path
from dotenv import load_dotenv
from enum import Enum

# Добавляем текущую директорию в путь
current_dir = Path(__file__).parent.absolute()
if str(current_dir) not in sys.path:
    sys.path.insert(0, str(current_dir))

# Загружаем .env с правильным путём
try:
    from resource_utils import get_env_file_path
    env_path = get_env_file_path()
    load_dotenv(env_path)
except ImportError:
    # Fallback если resource_utils ещё не доступен
    load_dotenv()

# Проверка валидности API ключа после загрузки .env
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "").strip()

# Проверяем что API ключ не пустой и имеет правильный формат
if OPENROUTER_API_KEY and not OPENROUTER_API_KEY.startswith("sk-or-v1"):
    import logging
    logger = logging.getLogger(__name__)
    logger.warning(f"API ключ имеет подозрительный формат. Ожидалось 'sk-or-v1-...', получено: {OPENROUTER_API_KEY[:20]}...")

# ===== OpenRouter настройки =====
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
OPENROUTER_API_URL = "https://openrouter.ai/api/v1/chat/completions"

# ===== Лимиты сбора данных =====
MAX_ITEMS_PER_SOURCE = int(os.getenv("MAX_ITEMS_PER_SOURCE", "50"))
MIN_VIEWS_THRESHOLD = int(os.getenv("MIN_VIEWS_THRESHOLD", "1000"))

# ===== Фильтрация =====
DAYS_LOOKBACK = 7  # Смотрим контент за последние 7 дней
MIN_ENGAGEMENT_RATIO = 0.02  # Минимальное соотношение вовлечения к просмотрам (2%)

# ===== База данных =====
# Путь к базе данных с учётом PyInstaller
try:
    from resource_utils import get_db_path
    DB_PATH = get_db_path()
except ImportError:
    # Fallback для development
    DB_PATH = "smm_trends.db"

# ===== Источники (приоритезация) =====
ENABLED_SOURCES = {
    "hackernews": False,  # Отключено по умолчанию (мало релевантных тем для SMM)
    "youtube_shorts": True,
    "reddit": True,  # Новый источник - бизнес и лайфстайл темы
    "twitter": False,  # Требует Bearer токен
    "pinterest": False,  # Требует API ключи
    "tiktok": False  # Отключено до реализации стабильного парсинга
}

# ===== AI настройки =====
MIN_IDEAS_TO_GENERATE = 5
MAX_IDEAS_TO_GENERATE = 10
AI_TIMEOUT = 60  # секунды
AI_MODEL = os.getenv("AI_MODEL", "")  # Пустое значение = автоматический выбор

# ===== Логирование =====
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")

# ===== Мониторинг =====
ENABLE_MONITORING = True
ENABLE_ERROR_REPORTING = True

# ===== Rate Limiting =====
OPENROUTER_MAX_CALLS = 20  # Максимум вызовов в минуту
OPENROUTER_TIME_WINDOW = 60.0  # Окно времени в секундах

# ===== НОВЫЕ ПАРАМЕТРЫ ДЛЯ GUI =====

# Целевая аудитория
class TargetAudience(Enum):
    CONSUMERS = "Потребители (B2C)"  # Конечные пользователи товаров/услуг
    BUSINESS = "Бизнес/Предприниматели (B2B)"  # Компании, владельцы бизнеса
    MANUFACTURERS = "Производители"  # Производственные компании, заводы
    EXPERTS = "Эксперты"  # Специалисты, консультанты, эксперты в нише

# Тон контента
class ContentTone(Enum):
    HUMOR = "Юмор"
    SERIOUS = "Серьезный"
    MIXED = "Смешанный"

# Настройки GUI по умолчанию
DEFAULT_TARGET_AUDIENCE = TargetAudience.CONSUMERS
DEFAULT_CONTENT_TONE = ContentTone.MIXED
DEFAULT_USER_NOTES = ""

# Настройки тестирования источников
SOURCE_TEST_TIMEOUT = 30  # секунд
SOURCE_TEST_RETRIES = 3
ENABLE_SOURCE_TESTING = True  # Включить тестирование перед запуском

# Настройки GUI
GUI_THEME = "default"  # future: light, dark, etc.
GUI_WINDOW_SIZE = "1200x800"
GUI_AUTO_SAVE_RESULTS = True
GUI_SHOW_PROGRESS_DETAILS = True


def validate_config() -> None:
    """
    Валидация конфигурации при запуске приложения

    Raises:
        ValueError: Если конфигурация некорректна
    """
    errors = []

    # Проверка API ключа - более строгая
    if not OPENROUTER_API_KEY:
        errors.append("OPENROUTER_API_KEY не настроен.")
        errors.append("  1. Создайте .env файл в директории с программой")
        errors.append("  2. Добавьте строку: OPENROUTER_API_KEY=sk-or-v1-ваш-ключ-здесь")
        errors.append("  3. Получите ключ на: https://openrouter.ai/")
    elif len(OPENROUTER_API_KEY) < 20:
        errors.append(f"OPENROUTER_API_KEY слишком короткий (текущая длина: {len(OPENROUTER_API_KEY)}). Проверьте правильность ключа.")
    elif not OPENROUTER_API_KEY.startswith("sk-or-v1"):
        errors.append(f"OPENROUTER_API_KEY имеет неверный формат. Должен начинаться с 'sk-or-v1-...', текущее начало: {OPENROUTER_API_KEY[:20]}")

    # Проверка числовых значений
    if MAX_ITEMS_PER_SOURCE <= 0:
        errors.append(f"MAX_ITEMS_PER_SOURCE должен быть положительным числом, текущее значение: {MAX_ITEMS_PER_SOURCE}")

    if MIN_VIEWS_THRESHOLD < 0:
        errors.append(f"MIN_VIEWS_THRESHOLD не может быть отрицательным, текущее значение: {MIN_VIEWS_THRESHOLD}")

    if DAYS_LOOKBACK <= 0:
        errors.append(f"DAYS_LOOKBACK должен быть положительным числом, текущее значение: {DAYS_LOOKBACK}")

    if MIN_ENGAGEMENT_RATIO < 0 or MIN_ENGAGEMENT_RATIO > 1:
        errors.append(f"MIN_ENGAGEMENT_RATIO должен быть между 0 и 1, текущее значение: {MIN_ENGAGEMENT_RATIO}")

    # Проверка источников данных
    if not ENABLED_SOURCES:
        errors.append("ENABLED_SOURCES не может быть пустым")

    if not any(ENABLED_SOURCES.values()):
        errors.append("Должен быть включен хотя бы один источник данных")

    if errors:
        error_msg = "ОШИБКА КОНФИГУРАЦИИ:\n\n" + "\n".join(errors)
        raise ValueError(error_msg)
