import requests
import json
from typing import List, Dict
import config
from ai.model_selector import ModelSelector
from utils import openrouter_limiter, sanitize_text
from monitoring import monitor_performance
from error_reporting import report_error
import logging

# Импорт для работы с путями в PyInstaller
try:
    from resource_utils import resource_path, check_resource_exists
except ImportError:
    # Fallback для development
    def resource_path(path):
        return path
    def check_resource_exists(path):
        import os
        return os.path.exists(path)

logger = logging.getLogger(__name__)


class ContentAnalyzer:
    """
    Анализирует тренды и генерирует идеи контента через AI
    """
    
    def __init__(self, api_key: str = None, model_id: str = None, auto_update_models: bool = True):
        self.api_key = api_key or config.OPENROUTER_API_KEY
        self.base_url = config.OPENROUTER_BASE_URL
        self.model_id = model_id
        
        self.session = requests.Session()
        self.session.headers.update({
            'Authorization': f'Bearer {self.api_key}',
            'Content-Type': 'application/json',
            'HTTP-Referer': 'https://smm-trend-agent.local',
            'X-Title': 'SMM Trend Agent'
        })
        
        # Множество медленных моделей, которые нужно избегать
        self._slow_models = set()
        
        # Инициализируем селектор моделей (автоматически обновляет список и запускает бенчмарк)
        self.model_selector = ModelSelector(auto_update_models=auto_update_models)
        
        # Если модель не задана, выбираем автоматически
        if not self.model_id:
            self.model_id = self.model_selector.get_best_model(
                force_benchmark=True, 
                exclude_models=list(self._slow_models)
            )
            logger.info(f"✓ Автоматически выбрана модель: {self.model_id}")
        
        # Загружаем промпт
        try:
            # Сначала пробуем загрузить v3 (самый качественный)
            try:
                prompt_path = resource_path('prompts/smm_analysis_v3.txt')
                if check_resource_exists('prompts/smm_analysis_v3.txt'):
                    with open(prompt_path, 'r', encoding='utf-8') as f:
                        self.prompt_template = f.read()
                    logger.info("✓ Загружен промпт v3 MAX QUALITY")
                else:
                    raise FileNotFoundError()
            except (FileNotFoundError, OSError):
                # Если v3 не найден, пробуем v2
                try:
                    prompt_path = resource_path('prompts/smm_analysis_v2.txt')
                    if check_resource_exists('prompts/smm_analysis_v2.txt'):
                        with open(prompt_path, 'r', encoding='utf-8') as f:
                            self.prompt_template = f.read()
                        logger.info("✓ Загружен улучшенный промпт v2")
                    else:
                        raise FileNotFoundError()
                except (FileNotFoundError, OSError):
                    # Если v2 не найден, используем оригинальный
                    prompt_path = resource_path('prompts/smm_analysis.txt')
                    if check_resource_exists('prompts/smm_analysis.txt'):
                        with open(prompt_path, 'r', encoding='utf-8') as f:
                            self.prompt_template = f.read()
                        logger.info("✓ Загружен стандартный промпт")
                    else:
                        raise FileNotFoundError("Не найден ни один файл промпта! Ожидаются: prompts/smm_analysis_v3.txt, prompts/smm_analysis_v2.txt или prompts/smm_analysis.txt")
        except Exception as e:
            logger.error(f"Ошибка загрузки промпта: {e}")
            logger.error(f"Проверочные пути:")
            logger.error(f"  v3: {resource_path('prompts/smm_analysis_v3.txt')}")
            logger.error(f"  v2: {resource_path('prompts/smm_analysis_v2.txt')}")
            logger.error(f"  v1: {resource_path('prompts/smm_analysis.txt')}")
            report_error('critical', f'Не удалось загрузить промпт: {e}')
            raise
    
    @openrouter_limiter
    @monitor_performance('ai_analysis_duration')
    def analyze_trends(self, niche: str, filtered_items: List[Dict], max_retries: int = 3, **kwargs) -> List[Dict]:
        """
        Анализирует отфильтрованные тренды и генерирует идеи
        
        Args:
            niche: Целевая ниша
            filtered_items: Отфильтрованные элементы с метриками
            max_retries: Максимальное количество попыток
        
        Returns:
            Список сгенерированных идей
        """
        if not filtered_items:
            logger.warning("✗ Нет данных для анализа")
            return []
        
        # Формируем данные трендов для промпта
        trends_data = self._format_trends_for_prompt(filtered_items)
        
        # Формируем финальный промпт с учетом новых параметров
        num_ideas = config.MAX_IDEAS_TO_GENERATE  # Генерируем всегда максимальное количество
        
        # Получаем дополнительные параметры из kwargs или используем значения по умолчанию
        target_audience = kwargs.get('target_audience', config.DEFAULT_TARGET_AUDIENCE.value)
        content_tone = kwargs.get('content_tone', config.DEFAULT_CONTENT_TONE.value)
        user_notes = kwargs.get('user_notes', config.DEFAULT_USER_NOTES)
        
        # Обогащаем промпт дополнительными параметрами
        enhanced_trends_data = f"""
{trends_data}

ДОПОЛНИТЕЛЬНЫЕ ПАРАМЕТРЫ:
• Целевая аудитория: {target_audience}
• Тон контента: {content_tone}
• Примечания пользователя: {user_notes if user_notes else 'Нет'}
"""
        
        prompt = self.prompt_template.format(
            niche=niche,
            trends_data=enhanced_trends_data,
            num_ideas=num_ideas
        )
        
        logger.info(f"🤖 Генерация идей для ниши '{niche}'...")
        
        # Вызываем AI с повторными попытками
        for attempt in range(max_retries):
            try:
                logger.info(f"🔄 Попытка {attempt + 1}/{max_retries} запроса к AI (модель: {self.model_id})")
                
                response = self.session.post(
                    f"{self.base_url}/chat/completions",
                    json={
                        "model": self.model_id,
                        "messages": [
                            {
                                "role": "system",
                                "content": "Ты эксперт по SMM и вирусному контенту. ВАЖНО: Отвечай ТОЛЬКО на русском языке. Отвечай только валидным JSON без комментариев."
                            },
                            {
                                "role": "user",
                                "content": prompt
                            }
                        ],
                        "temperature": 0.3,  # Низкая температура для стабильности JSON
                        "max_tokens": 4000,
                        "response_format": {"type": "json_object"}
                    },
                    timeout=config.AI_TIMEOUT
                )
                
                response.raise_for_status()
                result = response.json()

                # Безопасное извлечение контента с проверкой структуры
                try:
                    if not isinstance(result, dict):
                        raise ValueError(f"Ожидается dict, получен {type(result)}")

                    if 'choices' not in result:
                        raise ValueError("В ответе отсутствует поле 'choices'")

                    if not result['choices'] or len(result['choices']) == 0:
                        raise ValueError("Массив 'choices' пуст")

                    if 'message' not in result['choices'][0]:
                        raise ValueError("В choices[0] отсутствует поле 'message'")

                    if 'content' not in result['choices'][0]['message']:
                        raise ValueError("В message отсутствует поле 'content'")

                    content = result['choices'][0]['message']['content']

                    if not content or not isinstance(content, str):
                        raise ValueError(f"Контент пуст или не строка: {type(content)}")

                except (KeyError, IndexError, ValueError) as e:
                    logger.error(f"Структура ответа AI некорректна: {e}")
                    logger.error(f"Полученный ответ: {str(result)[:500]}...")
                    raise ValueError(f"Не удалось извлечь контент из ответа AI: {e}")

                logger.info(f"📥 Получен ответ от AI: {len(content)} символов")
                
                # Парсим JSON
                ideas_data = self._parse_ai_response(content)
                
                if ideas_data:
                    logger.info(f"✓ Сгенерировано {len(ideas_data)} идей")
                    
                    # Проверяем количество идей
                    if len(ideas_data) < num_ideas:
                        logger.warning(f"⚠ Сгенерировано меньше идей ({len(ideas_data)}) чем запрошено ({num_ideas})")
                        
                        # Если это первая попытка и идей меньше, чем нужно, пробуем еще раз
                        if attempt == 0 and len(ideas_data) > 0:
                            logger.info("🔄 Пробуем сгенерировать недостающие идеи...")
                            # Добавляем в промпт информацию о том, что нужно больше идей
                            prompt = prompt.replace(f"СГЕНЕРИРУЙ ТОЧНО {num_ideas} ИДЕЙ",
                                               f"СГЕНЕРИРУЙ ТОЧНО {num_ideas} ИДЕЙ. ВЫ СГЕНЕРИРОВАЛИ ТОЛЬКО {len(ideas_data)}. НУЖНО БОЛЬШЕ!")
                            continue
                    
                    return ideas_data
                else:
                    logger.warning(f"⚠ Попытка {attempt + 1}: Не удалось распарсить ответ AI")
                    # Сохраняем проблемный ответ для анализа
                    with open(f'debug_ai_response_attempt_{attempt + 1}.txt', 'w', encoding='utf-8') as f:
                        f.write(f"Model: {self.model_id}\nAttempt: {attempt + 1}\nResponse:\n{content}")
                    
                    if attempt < max_retries - 1:
                        # Пробуем упрощенный промпт при ошибках парсинга
                        if attempt == 0:
                            prompt = self._create_simplified_prompt(niche, filtered_items, num_ideas)
                            logger.info("🔄 Используем упрощенный промпт для следующей попытки")
                        continue
                
            except requests.exceptions.Timeout:
                logger.warning(f"⚠ Таймаут запроса к AI (попытка {attempt + 1}/{max_retries})")
                report_error('api_error', 'Таймаут при запросе к OpenRouter', {
                    'model': self.model_id,
                    'attempt': attempt + 1,
                    'timeout': config.AI_TIMEOUT
                })
                if attempt < max_retries - 1:
                    import time
                    time.sleep(5)  # Увеличенная пауза при таймауте
                    continue
                    
            except requests.exceptions.RequestException as e:
                # Проверяем, не недоступна ли модель
                if hasattr(e, 'response') and hasattr(e.response, 'status_code') and e.response.status_code in [400, 404]:
                    logger.warning(f"⚠ Модель {self.model_id} недоступна, выбираю новую...")
                    self._slow_models.add(self.model_id)
                    self.model_id = self.model_selector.get_best_model(
                        force_benchmark=True,
                        exclude_models=list(self._slow_models)
                    )
                    logger.info(f"✓ Выбрана новая модель: {self.model_id}")
                    if attempt < max_retries - 1:
                        continue
                else:
                    logger.error(f"✗ Ошибка запроса к AI: {e}")
                    report_error('api_error', f'Ошибка OpenRouter API: {e}', {
                        'model': self.model_id,
                        'attempt': attempt + 1,
                        'error_type': type(e).__name__
                    })
                    if attempt < max_retries - 1:
                        import time
                        time.sleep(2 ** attempt)
                        continue
                        
            except Exception as e:
                logger.error(f"✗ Неожиданная ошибка: {e}")
                logger.error(f"Тип ошибки: {type(e).__name__}")
                logger.error(f"Модель: {self.model_id}")
                report_error('critical', f'Критическая ошибка AI: {e}', {
                    'model': self.model_id,
                    'attempt': attempt + 1,
                    'error_type': type(e).__name__,
                    'traceback': traceback.format_exc()
                })
                if attempt < max_retries - 1:
                    import time
                    time.sleep(2 ** attempt)
                    continue
        
        logger.error("✗ Не удалось проанализировать тренды после всех попыток")
        return []
    
    def _format_trends_for_prompt(self, items: List[Dict]) -> str:
        """
        Форматирует тренды для промпта
        """
        formatted = []
        
        for i, item in enumerate(items[:20], 1):  # Берем топ-20
            # Санитизация текста
            title = sanitize_text(item.get('title', 'N/A'), max_length=500)
            
            trend_text = f"""
TREND #{i}:
Title: {title}
URL: {item.get('url', 'N/A')}
Views: {item.get('views', 0):,}
Likes: {item.get('likes', 0):,}
Engagement: {item.get('engagement_ratio', 0):.2%}
Source: {item.get('source_type', 'unknown')}
"""
            
            # Добавляем текст/описание если есть
            if item.get('text'):
                text_content = sanitize_text(item['text'], max_length=200)
                trend_text += f"Description: {text_content}...\n"
            
            formatted.append(trend_text)
        
        return "\n".join(formatted)
    
    def _parse_ai_response(self, content: str) -> List[Dict]:
        """Парсит ответ AI - УЛУЧШЕННАЯ ВЕРСИЯ с множественными попытками исправления"""
        try:
            logger.info(f"📥 Получен ответ: {len(content)} символов")
            original = content
            
            # Сохраняем для отладки с таймстемпом
            import datetime
            timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            with open(f'debug_ai_response_{timestamp}.txt', 'w', encoding='utf-8') as f:
                f.write(f"Model: {self.model_id}\nTimestamp: {timestamp}\nContent:\n{content}")
            
            # МНОЖЕСТВЕННЫЕ ПОПЫТКИ ИСПРАВЛЕНИЯ JSON
            json_content = self._extract_json_content(content)
            
            if not json_content:
                logger.error("❌ Не удалось извлечь JSON из ответа")
                logger.error(f"Начало ответа: {original[:200]}")
                return []
            
            logger.debug(f"Извлечен JSON: {len(json_content)} символов")
            
            # Парсим с восстановлением при ошибках
            try:
                data = json.loads(json_content)
            except json.JSONDecodeError as e:
                logger.warning(f"⚠ Первичная ошибка JSON: {e}")
                # Пытаемся исправить частые ошибки
                fixed_content = self._fix_common_json_errors(json_content, e)
                if fixed_content:
                    logger.info("🔄 Попытка исправить JSON ошибки")
                    data = json.loads(fixed_content)
                else:
                    raise
            
            ideas = data.get('ideas', [])
            
            if not ideas:
                logger.warning("⚠ Пустой массив ideas")
                return []
            
            logger.info(f"✓ Найдено {len(ideas)} идей")
            
            # Валидация с восстановлением
            valid = []
            for i, idea in enumerate(ideas):
                if self._validate_idea(idea):
                    valid.append(idea)
                else:
                    logger.debug(f"Идея {i+1} невалидна, пытаюсь исправить")
                    fixed_idea = self._fix_idea_structure(idea)
                    if fixed_idea and self._validate_idea(fixed_idea):
                        valid.append(fixed_idea)
                        logger.info(f"✓ Идея {i+1} исправлена")
            
            logger.info(f"✓ Валидных идей: {len(valid)}")
            return valid
            
        except json.JSONDecodeError as e:
            logger.error(f"❌ Финальная JSON ошибка: {e}")
            logger.error(f"Позиция: строка {e.lineno}, колонка {e.colno}")
            return []
        except Exception as e:
            logger.error(f"❌ Критическая ошибка парсинга: {e}")
            logger.error(f"Тип: {type(e).__name__}")
            return []
    
    def _extract_json_content(self, content: str) -> str:
        """Извлекает JSON из текста с множественными подходами"""
        # Очистка
        content = content.strip()
        
        # Удаляем markdown
        content = content.replace('```json', '').replace('```', '')
        
        # Метод 1: поиск первого JSON объекта
        start = content.find('{')
        end = content.rfind('}') + 1
        if start != -1 and end > start:
            return content[start:end]
        
        # Метод 2: поиск между markers
        import re
        match = re.search(r'\{.*\}', content, re.DOTALL)
        if match:
            return match.group(0)
        
        return None
    
    def _fix_common_json_errors(self, content: str, error: json.JSONDecodeError) -> str:
        """Исправляет частые ошибки в JSON"""
        fixed = content
        
        # Исправление незакрытых кавычек
        if 'Expecting property name enclosed in double quotes' in str(error):
            # Добавляем кавычки где нужно
            fixed = re.sub(r'(\w+):', r'"\1":', fixed)
        
        # Исправление лишних запятых
        if 'Expecting \',\' delimiter' in str(error):
            # Удаляем запятые перед закрывающей скобкой
            fixed = re.sub(r',(\s*[}\]])', r'\1', fixed)
        
        # Исправление переносов строк в строках
        if 'Invalid control character' in str(error):
            # Экранируем переносы строк
            fixed = re.sub(r'\n', r'\\n', fixed)
            fixed = re.sub(r'\r', r'\\r', fixed)
        
        return fixed
    
    def _fix_idea_structure(self, idea: Dict) -> Dict:
        """Пытается исправить структуру идеи"""
        if not isinstance(idea, dict):
            return None
        
        # Гарантируем наличие обязательных полей
        if 'video_script' not in idea:
            idea['video_script'] = {}
        
        script = idea['video_script']
        if not isinstance(script, dict):
            idea['video_script'] = {}
            script = idea['video_script']
        
        # Добавляем отсутствующие поля в script
        required_script_fields = ['hook', 'main_part', 'ending']
        for field in required_script_fields:
            if field not in script:
                script[field] = ""
        
        # Добавляем отсутствующие поля в idea
        required_idea_fields = ['trend_description', 'why_works', 'adaptation', 'why_viral']
        for field in required_idea_fields:
            if field not in idea:
                idea[field] = ""
        
        # Добавляем source_metrics если нет
        if 'source_metrics' not in idea:
            idea['source_metrics'] = {'views': 0, 'engagement': 0}
        
        return idea

    def _validate_idea(self, idea: Dict) -> bool:
        """
        Проверяет, что идея содержит все необходимые поля (базовая валидация)
        """
        required_fields = [
            'trend_description',
            'why_works',
            'adaptation',
            'video_script',
            'why_viral'
        ]

        # Базовая проверка полей
        for field in required_fields:
            if field not in idea or not idea[field]:
                logger.debug(f"Отсутствует поле: {field}")
                return False

        # Проверяем структуру video_script
        if not isinstance(idea['video_script'], dict):
            logger.debug("video_script не dict")
            return False

        script_fields = ['hook', 'main_part', 'ending']
        for field in script_fields:
            if field not in idea['video_script']:
                logger.debug(f"Отсутствует поле video_script: {field}")
                return False

        # Базовые проверки качества (более мягкие)
        # 1. Минимальная длина хука (5 символов вместо 10)
        hook = idea['video_script']['hook']
        if len(hook.strip()) < 5:
            logger.debug("Слишком короткий хук")
            return False

        # 2. Минимальная длина основной части (15 символов вместо 30)
        main_part = idea['video_script']['main_part']
        if len(main_part.strip()) < 15:
            logger.debug("Слишком короткая основная часть")
            return False

        return True
    
    def format_idea_for_display(self, idea: Dict, index: int) -> str:
        """
        Форматирует идею для красивого отображения
        """
        script = idea.get('video_script', {})
        metrics = idea.get('source_metrics', {})
        
        formatted = f"""
{'='*80}
ИДЕЯ #{index}
{'='*80}

ТРЕНД:
{idea.get('trend_description', 'N/A')}

ПОЧЕМУ РАБОТАЕТ:
{idea.get('why_works', 'N/A')}

АДАПТАЦИЯ:
{idea.get('adaptation', 'N/A')}

СЦЕНАРИЙ ВИДЕО:

   ХУК (0-3 сек):
   {script.get('hook', 'N/A')}
   
   ОСНОВНАЯ ЧАСТЬ:
   {script.get('main_part', 'N/A')}
   
   КОНЦОВКА:
   {script.get('ending', 'N/A')}
   
   ЧТО СНИМАТЬ:
   {script.get('visual_details', 'N/A')}

ПОЧЕМУ ЗАЛЕТИТ:
{idea.get('why_viral', 'N/A')}

МЕТРИКИ ИСТОЧНИКА:
Просмотры: {metrics.get('views', 0):,}
Вовлечение: {metrics.get('engagement', 0):,}

ИСТОЧНИК:
{idea.get('source_url', 'N/A')}

"""
        return formatted
    
    def _create_simplified_prompt(self, niche: str, filtered_items: List[Dict], num_ideas: int) -> str:
        """
        Создает упрощенный промпт при ошибках парсинга JSON
        """
        # Берем только топ 5 самых релевантных элементов
        top_items = sorted(filtered_items, key=lambda x: x.get('relevance_score', 0), reverse=True)[:5]
        
        trends_text = ""
        for i, item in enumerate(top_items, 1):
            trends_text += f"{i}. {item.get('title', '')}\n"
        
        # Всегда генерируем запрошенное количество идей, а не min(num_ideas, 3)
        simplified_prompt = f"""
Создай {num_ideas} идей для ниши "{niche}".

Тренды:
{trends_text}

Требования:
1. Каждая идея должна решать реальную проблему
2. Используй сильный хук (1-2 предложения)
3. Опиши проблему и решение
4. Добавь призыв к действию
5. Создай ТОЧНО {num_ideas} идей, не меньше

Формат ответа (СТРОГО JSON):
{{
  "ideas": [
"""
        
        # Добавляем шаблоны для каждой идеи
        for i in range(num_ideas):
            simplified_prompt += f"""
    {{
      "trend_description": "Описание тренда #{i+1}",
      "why_works": "Почему работает #{i+1}",
      "adaptation": "Адаптация под нишу #{i+1}",
      "video_script": {{
        "hook": "Хук #{i+1}",
        "main_part": "Проблема и решение #{i+1}",
        "ending": "Призыв к действию #{i+1}"
      }},
      "why_viral": "Почему залетит #{i+1}",
      "source_url": "URL #{i+1}",
      "source_metrics": {{
        "views": 0,
        "engagement": 0
      }}
    }}{" ," if i < num_ideas - 1 else ""}"""
        
        simplified_prompt += """
  ]
}
"""
        return simplified_prompt
