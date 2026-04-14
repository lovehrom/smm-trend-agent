import sys
import logging
from typing import List, Dict
import config
from db.database import Database
from sources.hackernews import HackerNewsSource
from sources.youtube_shorts import YouTubeShortsSource
from sources.reddit import RedditSource
from sources.twitter import TwitterSource
from sources.pinterest import PinterestSource
from filters.metrics_filter import MetricsFilter
from ai.model_selector import ModelSelector
from ai.analyzer import ContentAnalyzer
from monitoring import log_performance_summary
from error_reporting import log_error_summary
from task_monitor import task_monitor

# Настройка логирования
logging.basicConfig(
    level=getattr(logging, config.LOG_LEVEL),
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class SMMTrendAgent:
    """
    Главный класс-оркестратор для поиска трендов и генерации идей
    """
    
    def __init__(self, api_key: str = None):
        self.current_task_id = None
        self.api_key = api_key or config.OPENROUTER_API_KEY
        
        if not self.api_key:
            raise ValueError("OpenRouter API key не найден. Установите OPENROUTER_API_KEY в .env")
        
        # Валидация конфигурации
        try:
            config.validate_config()
        except ValueError as e:
            logger.error(f"Ошибка конфигурации: {e}")
            raise
        
        # Инициализация компонентов
        self.db = Database()
        self.filter = MetricsFilter()
        
        # Источники данных
        self.sources = {
            'hackernews': HackerNewsSource(),
            'youtube_shorts': YouTubeShortsSource(),
            'reddit': RedditSource(),
            'twitter': TwitterSource(),
            'pinterest': PinterestSource(),
        }
        
        logger.info("✓ SMM Trend Agent инициализирован")
    
    def run(self, niche: str, task_id: str = None, **kwargs) -> List[Dict]:
        """
        Полный цикл: сбор → фильтрация → анализ → идеи
        
        Args:
            niche: Целевая ниша (например: "мебель на заказ")
            task_id: ID задачи для мониторинга
            **kwargs: Дополнительные параметры (target_audience, content_tone, user_notes)
        
        Returns:
            Список сгенерированных идей
        """
        # Создаем задачу мониторинга если не передан
        if not task_id:
            task_id = task_monitor.create_task(
                niche=niche,
                total_steps=[
                    "Сбор данных из источников",
                    "Фильтрация по метрикам",
                    "Генерация идей через AI",
                    "Сохранение результатов"
                ]
            )
        
        print(f"\n{'='*80}")
        print(f"[INFO] Запуск поиска трендов для ниши: {niche}")
        self.current_task_id = task_id
        print(f"[INFO] ID задачи: {task_id}")
        print(f"{'='*80}\n")
        
        # 1. Сбор данных из источников
        print("[INFO] ШАГ 1: Сбор данных из источников")
        print("-" * 80)
        task_monitor.update_progress(task_id, 0, "Сбор данных из источников")
        all_items = self._collect_from_sources()
        
        if not all_items:
            print("[FAIL] Не удалось собрать данные ни из одного источника")
            return []
        
        print(f"[INFO] Всего собрано элементов: {len(all_items)}\n")
        
        # 2. Фильтрация по метрикам
        print("[INFO] ШАГ 2: Фильтрация по метрикам")
        print("-" * 80)
        task_monitor.update_progress(task_id, 1, "Фильтрация по метрикам")
        filtered_items = self._filter_items(all_items, niche)
        
        if not filtered_items:
            print("[FAIL] После фильтрации не осталось элементов")
            print("[INFO] Совет: Уменьшите MIN_VIEWS_THRESHOLD в config.py")
            return []
        
        print(f"[INFO] После фильтрации: {len(filtered_items)} элементов\n")
        
        # 3. Генерация идей через AI
        print("[INFO] ШАГ 3: Генерация идей через AI")
        print("-" * 80)
        task_monitor.update_progress(task_id, 2, "Генерация идей через AI")
        ideas = self._generate_ideas(niche, filtered_items, **kwargs)
        
        if not ideas:
            print("[FAIL] Не удалось сгенерировать идеи")
            return []
        
        print(f"[INFO] Сгенерировано идей: {len(ideas)}\n")
        
        # 4. Сохранение в БД
        print("[INFO] ШАГ 4: Сохранение результатов")
        print("-" * 80)
        task_monitor.update_progress(task_id, 3, "Сохранение результатов")
        self._save_results(niche, ideas)
        
        print(f"\n{'='*80}")
        print(f"[INFO] ГОТОВО! Создано {len(ideas)} идей для '{niche}'")
        print(f"[INFO] Все идеи сохранены в базу данных")
        print(f"[INFO] Для просмотра результатов используйте: python show_results.py '{niche}'")
        print(f"{'='*80}\n")
        
        # Завершаем задачу
        task_monitor.complete_task(task_id, ideas)
        
        # Явный вывод о завершении
        print(f"[SUCCESS] Работа завершена успешно!")
        print(f"[SUCCESS] Сгенерировано идей: {len(ideas)}")
        print(f"[SUCCESS] Ниша: {niche}")
        
        # Выводим отчеты о производительности и ошибках
        if config.ENABLE_MONITORING:
            log_performance_summary()
        
        if config.ENABLE_ERROR_REPORTING:
            log_error_summary()
        
        return ideas
    
    def _collect_from_sources(self) -> List[Dict]:
        """
        Собирает данные из всех активных источников
        """
        all_items = []
        
        for source_name, source_enabled in config.ENABLED_SOURCES.items():
            if not source_enabled:
                print(f"  [SKIP] {source_name}: отключен")
                continue
            
            if source_name not in self.sources:
                print(f"  [WARN] {source_name}: не реализован")
                continue
            
            try:
                source = self.sources[source_name]
                print(f"  [INFO] {source_name}: сбор данных...")
                
                items = source.fetch_trends()
                
                # Добавляем тип источника к каждому элементу
                for item in items:
                    item['source_type'] = source_name
                
                all_items.extend(items)
                
                # Сохраняем в БД сырые данные и получаем ID
                for item in items:
                    source_id = self.db.save_raw_source(
                        source_type=source_name,
                        url=item.get('url', ''),
                        title=item.get('title', ''),
                        raw_data=item
                    )
                    # Добавляем source_id к элементу для связи
                    item['source_id'] = source_id
                
            except Exception as e:
                logger.error(f"Ошибка при сборе из {source_name}: {e}")
                print(f"  [FAIL] {source_name}: ошибка - {e}")
                
                # Если есть task_id, отмечаем проблему
                if 'task_id' in locals():
                    task_monitor.update_progress(
                        task_id,
                        0,
                        f"Ошибка в {source_name}: {str(e)[:50]}..."
                    )
                continue
        
        return all_items
    
    def _filter_items(self, items: List[Dict], niche: str = None) -> List[Dict]:
        """
        Фильтрует элементы по метрикам
        """
        # Группируем по источникам для правильной нормализации
        items_by_source = {}
        for item in items:
            source_type = item.get('source_type', 'unknown')
            if source_type not in items_by_source:
                items_by_source[source_type] = []
            items_by_source[source_type].append(item)
        
        # Фильтруем каждый источник отдельно
        all_filtered = []
        for source_type, source_items in items_by_source.items():
            print(f"  Фильтрация {source_type}...")
            filtered = self.filter.filter_items(source_items, source_type, niche)
            all_filtered.extend(filtered)
            
            # Сохраняем отфильтрованные элементы
            for item in filtered:
                self.db.save_filtered_item(
                    source_id=item.get('source_id', 0),  # Теперь используем реальный ID
                    item_data=item
                )
        
        # Берем топ элементов
        top_items = self.filter.get_top_items(
            all_filtered,
            limit=config.MAX_IDEAS_TO_GENERATE * 2  # Берем с запасом
        )
        
        return top_items
    
    def _generate_ideas(self, niche: str, filtered_items: List[Dict], **kwargs) -> List[Dict]:
        """
        Генерирует идеи через AI
        """
        # Создаем анализатор с автообновлением моделей
        analyzer = ContentAnalyzer(self.api_key, auto_update_models=True)
        
        # Генерируем идеи с учетом дополнительных параметров
        ideas = analyzer.analyze_trends(niche, filtered_items, **kwargs)
        
        return ideas
    
    def _save_results(self, niche: str, ideas: List[Dict]):
        """
        Сохраняет результаты в БД
        """
        for idea in ideas:
            try:
                self.db.save_idea(niche, idea)
            except Exception as e:
                logger.warning(f"Ошибка сохранения идеи: {e}")
        
        print(f"  [OK] Сохранено {len(ideas)} идей в БД")


def cancel_task():
    """Отменяет текущую задачу"""
    try:
        # Получаем активные задачи
        active_tasks = task_monitor.get_active_tasks()
        
        if not active_tasks:
            print("⚠️ Нет активных задач для отмены")
            return
        
        print("\n[INFO] Активные задачи:")
        for i, task in enumerate(active_tasks, 1):
            print(f"  {i}. {task.niche} (ID: {task.id[:8]}...)")
        
        choice = input("\nВведите номер задачи для отмены (или Enter для выхода): ")
        
        if choice.isdigit():
            task_index = int(choice) - 1
            if 0 <= task_index < len(active_tasks):
                task = active_tasks[task_index]
                task_monitor.cancel_task(task.id)
                print(f"[OK] Задача '{task.niche}' отменена")
            else:
                print("[FAIL] Неверный номер задачи")
        elif choice == "":
            print("Отмена операции")
        else:
            print("[FAIL] Неверный ввод")
            
    except Exception as e:
        print(f"[FAIL] Ошибка при отмене задачи: {e}")

def main():
    """
    Точка входа для CLI
    """
    if len(sys.argv) < 2:
        print("Использование: python main.py <ниша> [опции]")
        print("Пример: python main.py 'мебель на заказ'")
        print("Опции:")
        print("  --cancel    - Отменить активную задачу")
        print("  --monitor   - Показать активные задачи")
        sys.exit(1)
    
    # Обработка специальных команд
    if sys.argv[1] == "--cancel":
        cancel_task()
        return
    elif sys.argv[1] == "--monitor":
        active_tasks = task_monitor.get_active_tasks()
        if active_tasks:
            print("\n[INFO] Активные задачи:")
            for task in active_tasks:
                print(f"  • {task.niche} - {task.progress}% - {task.current_step}")
        else:
            print("[WARN] Нет активных задач")
        return
    
    niche = sys.argv[1]
    
    try:
        agent = SMMTrendAgent()
        ideas = agent.run(niche)
        
        # Выводим результаты
        if ideas:
            analyzer = ContentAnalyzer(config.OPENROUTER_API_KEY, auto_update_models=False)
            for i, idea in enumerate(ideas, 1):
                print(analyzer.format_idea_for_display(idea, i))
        
    except KeyboardInterrupt:
        print("\n\n[INFO] Прервано пользователем")
        
        # Отменяем текущую задачу если есть
        if hasattr(agent, 'current_task_id') and agent.current_task_id:
            task_monitor.cancel_task(agent.current_task_id)
            print("[INFO] Текущая задача отменена")
        
        sys.exit(0)
    except Exception as e:
        logger.error(f"Критическая ошибка: {e}", exc_info=True)
        print(f"\n[FAIL] Критическая ошибка: {e}")
        
        # Если была создана задача, отмечаем как неудачную
        if 'agent' in locals() and hasattr(agent, 'current_task_id'):
            task_monitor.fail_task(
                agent.current_task_id,
                f"Критическая ошибка: {str(e)[:100]}"
            )
        
        sys.exit(1)


if __name__ == "__main__":
    main()
