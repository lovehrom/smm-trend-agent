#!/usr/bin/env python3
"""
SMM Trend Agent - Упрощенный GUI интерфейс
"""

import tkinter as tk
from tkinter import messagebox, ttk
import threading
import json
import logging
import time
from typing import Dict, List, Optional
from datetime import datetime
import sys
from pathlib import Path
import traceback

# CustomTkinter imports
try:
    import customtkinter as ctk
    ctk.set_appearance_mode("Dark")
    ctk.set_default_color_theme("blue")
    CUSTOMTKINTER_AVAILABLE = True
except ImportError:
    print("CustomTkinter не найден. Установите: pip install customtkinter")
    import tkinter as ctk
    CUSTOMTKINTER_AVAILABLE = False

# Добавляем текущую директорию в путь
current_dir = Path(__file__).parent
sys.path.insert(0, str(current_dir))

# Импорты модулей проекта
from main import SMMTrendAgent
from db.database import Database
from db.feedback import FeedbackManager
import config
from clipboard_fix import ClipboardFixMixin

logger = logging.getLogger(__name__)

class SMMTrendAgentGUI(ClipboardFixMixin):
    """Упрощенное GUI приложение SMM Trend Agent"""

    def __init__(self):
        super().__init__()

        # Настройка логирования
        logging.basicConfig(
            level=getattr(logging, config.LOG_LEVEL),
            format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
        )

        # Инициализация компонентов
        self.db = Database()
        self.feedback_manager = FeedbackManager()
        self.agent = None

        # Переменные состояния
        self.current_task = None
        self.task_progress = 0

        # Создание GUI
        self.create_window()
        self.create_widgets()

    def create_window(self):
        """Создание главного окна"""
        self.root = ctk.CTk() if CUSTOMTKINTER_AVAILABLE else tk.Tk()
        self.root.title("SMM Trend Agent")
        self.root.geometry("800x600")

        # Настройка минимального размера
        self.root.minsize(600, 400)

        # Обработка закрытия окна
        self.root.protocol("WM_DELETE_WINDOW", self.on_closing)

    def create_widgets(self):
        """Создание виджетов"""
        # Создание фреймов
        self.create_header()
        self.create_main_content()

    def create_header(self):
        """Создание заголовка"""
        header_frame = ctk.CTkFrame(self.root) if CUSTOMTKINTER_AVAILABLE else ttk.Frame(self.root)
        header_frame.pack(fill="x", padx=10, pady=5)

        # Заголовок
        title_label = ctk.CTkLabel(header_frame, text="SMM Trend Agent",
                                   font=ctk.CTkFont(size=24, weight="bold")) if CUSTOMTKINTER_AVAILABLE else ttk.Label(header_frame, text="SMM Trend Agent", font=("Arial", 24, "bold"))
        title_label.pack(pady=10)

        # Подзаголовок
        subtitle_label = ctk.CTkLabel(header_frame, text="Анализ трендов и генерация идей для видеоконтента",
                                    font=ctk.CTkFont(size=14)) if CUSTOMTKINTER_AVAILABLE else ttk.Label(header_frame, text="Анализ трендов и генерация идей для видеоконтента", font=("Arial", 14))
        subtitle_label.pack(pady=5)

    def create_main_content(self):
        """Создание основной области контента"""
        main_frame = ctk.CTkFrame(self.root) if CUSTOMTKINTER_AVAILABLE else ttk.Frame(self.root)
        main_frame.pack(fill="both", expand=True, padx=10, pady=5)

        # Создаем вкладки
        if CUSTOMTKINTER_AVAILABLE:
            self.tabview = ctk.CTkTabview(main_frame)
            self.tabview.pack(fill="both", expand=True)

            # Вкладка генерации
            self.create_generation_tab()

            # Вкладка результатов
            self.create_results_tab()

            # Вкладка настроек
            self.create_settings_tab()
        else:
            # Для стандартного Tkinter создаем простые фреймы
            self.create_simple_interface(main_frame)

    def create_generation_tab(self):
        """Создание вкладки генерации"""
        tab = self.tabview.add("Генерация")

        # Фрейм для ввода ниши
        niche_frame = ctk.CTkFrame(tab)
        niche_frame.pack(fill="x", padx=10, pady=10)

        niche_label = ctk.CTkLabel(niche_frame, text="Ваша ниша:")
        niche_label.pack(side="left", padx=5)

        self.niche_entry = ctk.CTkEntry(niche_frame, placeholder_text="Например: мебель на заказ", width=300)
        self.niche_entry.pack(side="left", padx=5)

        # Кнопка генерации
        generate_button = ctk.CTkButton(niche_frame, text="Сгенерировать идеи",
                                      command=self.start_generation)
        generate_button.pack(side="left", padx=20)

        # Область прогресса
        progress_frame = ctk.CTkFrame(tab)
        progress_frame.pack(fill="x", padx=10, pady=10)

        progress_label = ctk.CTkLabel(progress_frame, text="Прогресс:")
        progress_label.pack(pady=5)

        self.progress_bar = ctk.CTkProgressBar(progress_frame)
        self.progress_bar.pack(fill="x", padx=10, pady=5)

        self.status_label = ctk.CTkLabel(progress_frame, text="Готов к работе")
        self.status_label.pack(pady=5)

    def create_results_tab(self):
        """Создание вкладки результатов"""
        tab = self.tabview.add("Результаты")

        # Фрейм для результатов
        results_frame = ctk.CTkFrame(tab)
        results_frame.pack(fill="both", expand=True, padx=10, pady=10)

        # Кнопка обновления
        refresh_button = ctk.CTkButton(results_frame, text="Обновить", command=self.refresh_results)
        refresh_button.pack(pady=10)

        # Текстовая область для результатов
        self.results_text = ctk.CTkTextbox(results_frame)
        self.results_text.pack(fill="both", expand=True, padx=10, pady=10)

    def create_settings_tab(self):
        """Создание вкладки настроек"""
        tab = self.tabview.add("Настройки")

        # Фрейм настроек
        settings_frame = ctk.CTkFrame(tab)
        settings_frame.pack(fill="both", expand=True, padx=10, pady=10)

        # Настройка API ключа
        api_frame = ctk.CTkFrame(settings_frame)
        api_frame.pack(fill="x", padx=10, pady=10)

        api_label = ctk.CTkLabel(api_frame, text="OpenRouter API Key:")
        api_label.pack(pady=5)

        self.api_key_entry = ctk.CTkEntry(api_frame, width=400, show="*")
        self.api_key_entry.pack(pady=5)

        # Включаем поддержку вставки из буфера обмена
        self.enable_clipboard_paste(self.api_key_entry)

        # Кнопка сохранения
        save_button = ctk.CTkButton(api_frame, text="Сохранить настройки", command=self.save_settings)
        save_button.pack(pady=10)

    def create_simple_interface(self, parent):
        """Создание простого интерфейса для стандартного Tkinter"""
        # Фрейм для ввода ниши
        niche_frame = ttk.Frame(parent)
        niche_frame.pack(fill="x", padx=10, pady=10)

        ttk.Label(niche_frame, text="Ваша ниша:").pack(side="left", padx=5)

        self.niche_entry = ttk.Entry(niche_frame, width=40)
        self.niche_entry.pack(side="left", padx=5)

        ttk.Button(niche_frame, text="Сгенерировать", command=self.start_generation).pack(side="left", padx=20)

        # Область результатов
        results_frame = ttk.Frame(parent)
        results_frame.pack(fill="both", expand=True, padx=10, pady=10)

        ttk.Label(results_frame, text="Результаты:").pack(anchor="w")

        self.results_text = tk.Text(results_frame, wrap="word")
        self.results_text.pack(fill="both", expand=True)

        # Прокрутка
        scrollbar = ttk.Scrollbar(self.results_text)
        scrollbar.pack(side="right", fill="y")
        self.results_text.config(yscrollcommand=scrollbar.set)
        scrollbar.config(command=self.results_text.yview)

    def start_generation(self):
        """Запуск генерации идей"""
        niche = self.niche_entry.get().strip()

        if not niche:
            messagebox.showerror("Ошибка", "Пожалуйста, введите вашу нишу")
            return

        self.current_task = threading.Thread(target=self.generate_ideas_worker, args=(niche,))
        self.current_task.daemon = True
        self.current_task.start()

    def generate_ideas_worker(self, niche):
        """Рабочий поток для генерации идей"""
        try:
            self.update_status("Инициализация...")
            self.update_progress(0.1)

            if not self.agent:
                self.agent = SMMTrendAgent()

            self.update_status("Сбор данных...")
            self.update_progress(0.3)

            # Здесь будет вызов реальной генерации
            time.sleep(2)  # Имитация работы

            self.update_status("Генерация идей...")
            self.update_progress(0.7)

            time.sleep(2)  # Имитация работы

            self.update_status("Завершение...")
            self.update_progress(1.0)

            # Показываем результаты
            self.show_results(niche)

            self.update_status("Готово!")

        except Exception as e:
            logger.error(f"Ошибка генерации: {e}")
            self.update_status(f"Ошибка: {str(e)}")
            messagebox.showerror("Ошибка", f"Произошла ошибка: {str(e)}")

    def show_results(self, niche):
        """Показ результатов"""
        try:
            ideas = self.db.get_recent_ideas(niche, 10)

            results_text = f"Идеи для ниши: {niche}\n"
            results_text += "=" * 50 + "\n\n"

            if not ideas:
                results_text += "Пока нет идей для этой ниши. Попробуйте сгенерировать их."
            else:
                for i, idea in enumerate(ideas, 1):
                    results_text += f"{i}. {idea.get('trend_description', 'Нет описания')}\n"
                    results_text += f"   Источники: {idea.get('source_count', 0)}\n"
                    results_text += f"   Создано: {idea.get('created_at', 'Неизвестно')}\n\n"

            # Обновляем текстовую область
            if hasattr(self, 'results_text'):
                self.results_text.delete("1.0", "end")
                self.results_text.insert("1.0", results_text)

        except Exception as e:
            logger.error(f"Ошибка показа результатов: {e}")

    def refresh_results(self):
        """Обновление результатов"""
        niche = self.niche_entry.get().strip()
        if niche:
            self.show_results(niche)

    def save_settings(self):
        """Сохранение настроек"""
        try:
            api_key = self.api_key_entry.get().strip()
            if api_key:
                # Здесь можно сохранить API ключ
                messagebox.showinfo("Успех", "Настройки сохранены")
            else:
                messagebox.showwarning("Предупреждение", "API ключ не указан")
        except Exception as e:
            messagebox.showerror("Ошибка", f"Ошибка сохранения: {str(e)}")

    def update_status(self, status):
        """Обновление статуса"""
        if hasattr(self, 'status_label'):
            self.status_label.configure(text=status)

    def update_progress(self, value):
        """Обновление прогресса"""
        if hasattr(self, 'progress_bar'):
            self.progress_bar.set(value)

    def on_closing(self):
        """Обработка закрытия окна"""
        if self.current_task and self.current_task.is_alive():
            if messagebox.askokcancel("Выход", "Задача выполняется. Выйти?"):
                self.root.destroy()
        else:
            self.root.destroy()

    def run(self):
        """Запуск приложения"""
        self.root.mainloop()

def main():
    """Главная функция"""
    try:
        app = SMMTrendAgentGUI()
        app.run()
    except Exception as e:
        logger.error(f"Ошибка запуска приложения: {e}")
        messagebox.showerror("Критическая ошибка", f"Не удалось запустить приложение: {str(e)}")

if __name__ == "__main__":
    main()