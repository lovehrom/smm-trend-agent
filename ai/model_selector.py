"""
Модуль для автоматического выбора самой быстрой бесплатной модели OpenRouter
Интегрировано из OpenRouter-Free-Models-Bench-Assistant
"""
import os
import sys
import json
import time
import requests
import logging
from typing import List, Optional
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
import config

logger = logging.getLogger(__name__)

# Определяем пути к файлам с учётом PyInstaller
# Для чтения (models.txt) используем ресурсные пути
# Для записи (bench_history.json, model_cache.json) используем директорию данных
try:
    # Пробуем импортировать resource_utils
    sys.path.insert(0, str(Path(__file__).parent.parent))
    from resource_utils import resource_path, get_data_dir

    SCRIPT_DIR = Path(__file__).parent.absolute()
    # Файл моделей для чтения (из ресурсов)
    MODELS_FILE = resource_path('ai/models.txt')
    # Файлы кэша для записи/чтения (в директории данных)
    DATA_DIR = get_data_dir()
    BENCH_HISTORY_FILE = str(Path(DATA_DIR) / 'bench_history.json')
    MODEL_CACHE_FILE = str(Path(DATA_DIR) / 'model_cache.json')
except ImportError:
    # Fallback для development
    SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
    MODELS_FILE = os.path.join(SCRIPT_DIR, "models.txt")
    BENCH_HISTORY_FILE = os.path.join(SCRIPT_DIR, "bench_history.json")
    MODEL_CACHE_FILE = os.path.join(SCRIPT_DIR, "model_cache.json")

# Значение по умолчанию на случай, если файла с моделями нет
DEFAULT_MODEL = "google/gemini-2.0-flash-exp:free"

# Модели которые лучше работают с JSON (приоритет)
JSON_FRIENDLY_MODELS = [
    "google/gemini-2.0-flash-exp:free",
    "google/gemini-flash-1.5-8b:free", 
    "meta-llama/llama-3.2-3b-instruct:free",
    "qwen/qwen-2-7b-instruct:free"
]

# Тестовый промпт для бенчмарка
TEST_PROMPT = "Кратко ответь: что ты за модель?"


class ModelSelector:
    """Класс для выбора оптимальной модели OpenRouter"""
    
    def __init__(self, auto_update_models: bool = True):
        """
        Инициализация селектора моделей
        
        Args:
            auto_update_models: Автоматически обновлять список моделей при инициализации
        """
        if not config.OPENROUTER_API_KEY:
            raise ValueError("OpenRouter API ключ не настроен! Проверьте .env файл")
        
        self.api_key = config.OPENROUTER_API_KEY
        self.api_url = config.OPENROUTER_API_URL
        
        # Автоматически обновляем список моделей при каждом запуске
        if auto_update_models:
            logger.info("Автоматически обновляю список моделей с OpenRouter...")
            self.update_models_file()
        
        logger.info("ModelSelector инициализирован")
    
    def _load_cached_model(self) -> Optional[str]:
        """Загрузка закэшированной модели из файла"""
        try:
            if os.path.exists(MODEL_CACHE_FILE):
                with open(MODEL_CACHE_FILE, "r", encoding="utf-8") as f:
                    cache = json.load(f)
                    # Проверяем, не устарел ли кэш (старше 24 часов)
                    if time.time() - cache.get("timestamp", 0) < 86400:
                        return cache.get("model")
        except Exception as e:
            logger.debug(f"Не удалось загрузить кэш модели: {e}")
        return None
    
    def _save_cached_model(self, model: str):
        """Сохранение выбранной модели в кэш"""
        try:
            cache = {
                "model": model,
                "timestamp": time.time()
            }
            with open(MODEL_CACHE_FILE, "w", encoding="utf-8") as f:
                json.dump(cache, f)
        except Exception as e:
            logger.warning(f"Не удалось сохранить кэш модели: {e}")
    
    def load_model_pool(self) -> List[str]:
        """
        Загружает список моделей из файла models.txt
        
        Returns:
            Список идентификаторов моделей
        """
        models = []
        try:
            if os.path.exists(MODELS_FILE):
                with open(MODELS_FILE, "r", encoding="utf-8") as f:
                    for line in f:
                        line = line.strip()
                        if not line or line.startswith("#"):
                            continue
                        models.append(line)
        except Exception as e:
            logger.warning(f"Ошибка при чтении файла моделей: {e}")
        
        if not models:
            logger.info("Файл models.txt пуст или не найден, используем модель по умолчанию")
            return [DEFAULT_MODEL]
        
        return models
    
    def fetch_free_models_from_openrouter(self) -> List[str]:
        """
        Получает список бесплатных моделей с OpenRouter API
        
        Returns:
            Список идентификаторов бесплатных моделей
        """
        url = "https://openrouter.ai/api/v1/models"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Accept": "application/json",
        }
        
        try:
            logger.info("Запрос списка моделей с OpenRouter API...")
            resp = requests.get(url, headers=headers, timeout=30)
            resp.raise_for_status()
            
            # Валидация ответа
            try:
                data = resp.json()
            except ValueError as e:
                logger.error(f"Ошибка парсинга JSON ответа от OpenRouter: {e}")
                return []
            
            if not isinstance(data, dict) or "data" not in data:
                logger.error("Некорректная структура ответа от OpenRouter")
                return []
            
            models = []
            for item in data.get("data", []):
                if not isinstance(item, dict):
                    continue
                    
                mid = item.get("id")
                if mid and isinstance(mid, str) and ":free" in mid:
                    models.append(mid)
            
            # Дедупликация и сортировка
            unique_models = sorted(set(models))
            logger.info(f"Получено {len(unique_models)} бесплатных моделей из OpenRouter")
            return unique_models
            
        except requests.exceptions.Timeout:
            logger.error("Таймаут при получении списка моделей с OpenRouter")
            return []
        except requests.exceptions.ConnectionError:
            logger.error("Ошибка соединения с OpenRouter API")
            return []
        except requests.exceptions.HTTPError as e:
            if e.response.status_code == 401:
                logger.error("Ошибка авторизации OpenRouter API - проверьте API ключ")
            elif e.response.status_code == 429:
                logger.error("Слишком много запросов к OpenRouter API")
            elif e.response.status_code >= 500:
                logger.error(f"Ошибка сервера OpenRouter: {e.response.status_code}")
            else:
                logger.error(f"HTTP ошибка OpenRouter API: {e.response.status_code}")
            return []
        except Exception as e:
            logger.error(f"Критическая ошибка при получении моделей с OpenRouter: {e}")
            return []
    
    def update_models_file(self) -> bool:
        """
        Обновляет файл models.txt актуальным списком бесплатных моделей
        
        Returns:
            True если успешно обновлено
        """
        logger.info("Запрашиваю список бесплатных моделей с OpenRouter...")
        models = self.fetch_free_models_from_openrouter()
        
        if not models:
            logger.warning("Не удалось получить список моделей")
            return False
        
        try:
            with open(MODELS_FILE, "w", encoding="utf-8") as f:
                f.write("# Сгенерировано автоматически из каталога OpenRouter.\n")
                f.write("# Одна модель на строку. Строки, начинающиеся с #, игнорируются.\n\n")
                for mid in models:
                    f.write(mid + "\n")
            
            logger.info(f"Файл models.txt обновлён. Найдено {len(models)} бесплатных моделей")
            return True
        except Exception as e:
            logger.error(f"Ошибка при записи файла models.txt: {e}")
            return False
    
    def load_bench_history(self, max_entries: int = 3) -> List[dict]:
        """Загружает историю последних бенчмарков"""
        if not os.path.exists(BENCH_HISTORY_FILE):
            return []
        
        try:
            with open(BENCH_HISTORY_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, list):
                return data[-max_entries:]
        except Exception as e:
            logger.debug(f"Ошибка при загрузке истории бенчмарков: {e}")
        
        return []
    
    def save_bench_history(self, history: List[dict]):
        """Сохраняет историю бенчмарков"""
        try:
            with open(BENCH_HISTORY_FILE, "w", encoding="utf-8") as f:
                json.dump(history[-3:], f, ensure_ascii=False, indent=2)
        except Exception as e:
            logger.warning(f"Ошибка при сохранении истории бенчмарков: {e}")
    
    def get_priority_model_from_history(self, models: List[str]) -> Optional[str]:
        """Находит модель, которая чаще всего была самой быстрой в истории"""
        history = self.load_bench_history()
        if not history:
            # Если нет истории, пробуем JSON-friendly модели
            for preferred in JSON_FRIENDLY_MODELS:
                if preferred in models:
                    logger.info(f"Используем JSON-friendly модель: {preferred}")
                    return preferred
            return None
        
        cnt = Counter()
        for entry in history:
            mid = entry.get("fastest_model")
            if mid:
                cnt[mid] += 1
        
        if not cnt:
            return None
        
        fastest_overall, _ = cnt.most_common(1)[0]
        if fastest_overall in models:
            return fastest_overall
        
        return None
    
    def call_model(self, model_name: str, user_text: str, timeout_seconds: float = 30.0) -> dict:
        """
        Делает тестовый запрос к модели
        
        Args:
            model_name: Идентификатор модели
            user_text: Текст запроса
            timeout_seconds: Таймаут в секундах
            
        Returns:
            Словарь с результатом: {model, ok, error, elapsed, answer}
        """
        # Валидация параметров
        if not model_name or not isinstance(model_name, str):
            return {
                "model": model_name,
                "ok": False,
                "error": "Некорректное имя модели",
                "elapsed": 0,
                "answer": None,
            }
        
        if not user_text or not isinstance(user_text, str):
            user_text = "Тестовый запрос"
        
        if timeout_seconds <= 0 or timeout_seconds > 120:
            timeout_seconds = 30.0
        
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "https://smm-trend-agent.local",
            "X-Title": "SMM Trend Agent",
        }
        
        payload = {
            "model": model_name,
            "messages": [
                {"role": "user", "content": user_text}
            ],
            "temperature": 0.7,
            "max_tokens": 100
        }
        
        start_time = time.perf_counter()
        try:
            logger.debug(f"Testing model {model_name} with timeout {timeout_seconds}s")
            resp = requests.post(
                self.api_url,
                headers=headers,
                json=payload,
                timeout=timeout_seconds
            )
            resp.raise_for_status()
            
            # Валидация JSON ответа
            try:
                data = resp.json()
            except ValueError as e:
                return {
                    "model": model_name,
                    "ok": False,
                    "error": f"Ошибка парсинга JSON: {e}",
                    "elapsed": time.perf_counter() - start_time,
                    "answer": None,
                }
            
            # Валидация структуры ответа
            if not isinstance(data, dict) or "choices" not in data:
                return {
                    "model": model_name,
                    "ok": False,
                    "error": "Некорректная структура ответа API",
                    "elapsed": time.perf_counter() - start_time,
                    "answer": None,
                }
            
            choices = data.get("choices", [])
            if not choices or not isinstance(choices, list):
                return {
                    "model": model_name,
                    "ok": False,
                    "error": "Пустой или некорректный список choices",
                    "elapsed": time.perf_counter() - start_time,
                    "answer": None,
                }
            
            first_choice = choices[0]
            if not isinstance(first_choice, dict) or "message" not in first_choice:
                return {
                    "model": model_name,
                    "ok": False,
                    "error": "Некорректная структура choice",
                    "elapsed": time.perf_counter() - start_time,
                    "answer": None,
                }
            
            message = first_choice.get("message", {})
            if not isinstance(message, dict) or "content" not in message:
                return {
                    "model": model_name,
                    "ok": False,
                    "error": "Некорректная структура message",
                    "elapsed": time.perf_counter() - start_time,
                    "answer": None,
                }
            
            answer = message.get("content")
            if not isinstance(answer, str):
                answer = str(answer) if answer is not None else ""
            
            ok = True
            error = None
            
        except requests.exceptions.Timeout:
            error = f"Таймаут {timeout_seconds}с"
            ok = False
            answer = None
        except requests.exceptions.ConnectionError:
            error = "Ошибка соединения"
            ok = False
            answer = None
        except requests.exceptions.HTTPError as e:
            if e.response.status_code == 401:
                error = "Ошибка авторизации API"
            elif e.response.status_code == 404:
                error = "Модель не найдена"
            elif e.response.status_code == 429:
                error = "Слишком много запросов"
            elif e.response.status_code >= 500:
                error = f"Ошибка сервера: {e.response.status_code}"
            else:
                error = f"HTTP ошибка: {e.response.status_code}"
            ok = False
            answer = None
        except Exception as e:
            error = f"Неожиданная ошибка: {type(e).__name__}: {e}"
            ok = False
            answer = None
        
        elapsed = time.perf_counter() - start_time
        return {
            "model": model_name,
            "ok": ok,
            "error": error,
            "elapsed": elapsed,
            "answer": answer,
        }
    
    def benchmark_models(
        self,
        max_timeout_seconds: float = 30.0,
        soft_margin_seconds: float = 2.0,
        exclude_models: list = None
    ) -> str:
        """
        Тестирует все модели и выбирает самую быструю
        
        Args:
            max_timeout_seconds: Максимальный таймаут на модель
            soft_margin_seconds: Мягкий запас для досрочной остановки
            exclude_models: Список моделей для исключения
            
        Returns:
            Идентификатор самой быстрой модели
        """
        models = self.load_model_pool()

        # Исключаем проблемные модели
        if exclude_models:
            original_count = len(models)
            models = [m for m in models if m not in exclude_models]
            excluded_count = original_count - len(models)
            if excluded_count > 0:
                logger.info(f"Исключено {excluded_count} проблемных моделей")

        logger.info(f"Найдено моделей в пуле: {len(models)}")

        if not models:
            logger.warning("Не найдено ни одной модели после фильтрации, используем модель по умолчанию")
            return DEFAULT_MODEL
        
        logger.info(f"Запускаю бенчмарк для {len(models)} моделей...")
        
        results = []
        priority_model = self.get_priority_model_from_history(models)
        fastest_ok = None
        
        bench_start = time.perf_counter()
        
        # Сначала тестируем приоритетную модель из истории
        if priority_model:
            logger.info(f"Тестирую приоритетную модель из истории: {priority_model}")
            prio_result = self.call_model(priority_model, TEST_PROMPT, max_timeout_seconds)
            results.append(prio_result)
            
            if prio_result["ok"]:
                fastest_ok = prio_result
                logger.info(f"Приоритетная модель ответила за {prio_result['elapsed']:.2f} сек")
            
            bench_start = time.perf_counter()
            models = [m for m in models if m != priority_model]
        
        # Тестируем остальные модели параллельно
        max_workers = min(len(models), 10)  # Ограничиваем количество потоков
        
        if models:
            with ThreadPoolExecutor(max_workers=max_workers) as executor:
                future_to_model = {
                    executor.submit(self.call_model, m, TEST_PROMPT, max_timeout_seconds): m
                    for m in models
                }
                
                for fut in as_completed(future_to_model):
                    model_name = future_to_model[fut]
                    try:
                        result = fut.result()
                    except Exception as e:
                        result = {
                            "model": model_name,
                            "ok": False,
                            "error": f"future_error: {e}",
                            "elapsed": max_timeout_seconds,
                            "answer": None,
                        }
                    
                    results.append(result)
                    
                    if result["ok"]:
                        if fastest_ok is None or result["elapsed"] < fastest_ok["elapsed"]:
                            fastest_ok = result
                    
                    # Досрочная остановка если нашли быстрый ответ
                    now = time.perf_counter()
                    if fastest_ok and (now - bench_start > fastest_ok["elapsed"] + soft_margin_seconds):
                        break
                    
                # Отменяем оставшиеся запросы
                for other_fut in future_to_model:
                    if not other_fut.done():
                        other_fut.cancel()
        
        # Фильтруем только успешные результаты
        ok_results = [r for r in results if r.get("ok")]
        
        if not ok_results:
            logger.error("Ни одна модель не ответила успешно, используем модель по умолчанию")
            return DEFAULT_MODEL
        
        fastest = min(ok_results, key=lambda x: x["elapsed"])
        
        # Обновляем историю
        history = self.load_bench_history()
        history.append({
            "timestamp": time.time(),
            "fastest_model": fastest["model"],
            "elapsed": fastest["elapsed"],
        })
        self.save_bench_history(history)
        
        logger.info(f"✓ Самая быстрая модель: {fastest['model']} ({fastest['elapsed']:.2f} сек)")
        
        return fastest["model"]
    
    def get_best_model(self, force_benchmark: bool = True, exclude_models: list = None) -> str:
        """
        Получает лучшую модель через бенчмарк
        
        Args:
            force_benchmark: Всегда запускать бенчмарк (по умолчанию True)
            exclude_models: Список моделей, которые нужно исключить
        
        Returns:
            Идентификатор лучшей модели
        """
        if exclude_models is None:
            exclude_models = []

        # Всегда запускаем бенчмарк для актуальной модели
        logger.info("Запускаю бенчмарк моделей для выбора оптимальной...")
        best_model = self.benchmark_models(max_timeout_seconds=30.0, exclude_models=exclude_models)

        # Сохраняем в кэш
        self._save_cached_model(best_model)

        return best_model
    
    def test_model(self, model: str) -> bool:
        """
        Проверяет доступность модели
        
        Args:
            model: Идентификатор модели
            
        Returns:
            True если модель доступна
        """
        result = self.call_model(model, TEST_PROMPT, timeout_seconds=10.0)
        return result.get("ok", False)
