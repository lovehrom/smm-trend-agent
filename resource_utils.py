#!/usr/bin/env python3
"""
Утилиты для работы с путями к ресурсам в PyInstaller
Позволяет корректно загружать файлы как в development, так и в упакованном exe
"""
import sys
import os
from pathlib import Path
from typing import Optional


def resource_path(relative_path: str) -> str:
    """
    Получить абсолютный путь к ресурсу, работающий в dev и в PyInstaller

    Args:
        relative_path: Относительный путь к файлу ресурса

    Returns:
        Абсолютный путь к файлу

    Examples:
        >>> # Для доступа к файлу в директории проекта
        >>> prompt_path = resource_path('prompts/smm_analysis_v3.txt')
        >>> with open(prompt_path, 'r', encoding='utf-8') as f:
        >>>     content = f.read()
    """
    try:
        # PyInstaller создает временную папку и хранит путь в _MEIPASS
        base_path = sys._MEIPASS
    except AttributeError:
        # В режиме разработки используем директорию скрипта
        base_path = str(Path(__file__).parent.absolute())

    return str(Path(base_path) / Path(relative_path))


def resource_path_safe(relative_path: str) -> Optional[str]:
    """
    Безопасное получение пути к ресурсу с проверкой существования

    Args:
        relative_path: Относительный путь к файлу ресурса

    Returns:
        Абсолютный путь к файлу или None если файл не существует
    """
    try:
        full_path = resource_path(relative_path)
        if os.path.exists(full_path):
            return full_path
        return None
    except Exception:
        return None


def get_base_dir() -> str:
    """
    Получить базовую директорию приложения

    Returns:
        Абсолютный путь к базовой директории
    """
    try:
        # В PyInstaller
        if hasattr(sys, '_MEIPASS'):
            return sys._MEIPASS
    except Exception:
        pass

    # В development
    return str(Path(__file__).parent.absolute())


def get_data_dir() -> str:
    """
    Получить директорию для данных приложения

    Returns:
        Путь к директории данных (для БД, кэша и т.д.)
    """
    # Для данных используем директорию рядом с exe
    if hasattr(sys, 'frozen'):
        # Запущено как exe
        exe_dir = str(Path(sys.executable).parent.absolute())
    else:
        # Development режим
        exe_dir = str(Path(__file__).parent.absolute())

    return exe_dir


def get_env_file_path() -> str:
    """
    Получить путь к файлу .env

    Returns:
        Путь к .env файлу
    """
    base_dir = get_data_dir()
    return str(Path(base_dir) / '.env')


def get_db_path() -> str:
    """
    Получить путь к файлу базы данных

    Returns:
        Путь к SQLite базе данных
    """
    data_dir = get_data_dir()
    return str(Path(data_dir) / 'smm_trends.db')


def ensure_data_dir_exists():
    """Убедиться что директория для данных существует"""
    data_dir = get_data_dir()
    Path(data_dir).mkdir(parents=True, exist_ok=True)


def list_resource_files(directory: str, pattern: str = "*") -> list:
    """
    Получить список файлов в директории ресурсов

    Args:
        directory: Относительный путь к директории
        pattern: Шаблон для фильтрации файлов (по умолчанию все)

    Returns:
        Список полных путей к файлам
    """
    try:
        base_path = resource_path(directory)
        if not os.path.exists(base_path):
            return []

        if pattern == "*":
            files = os.listdir(base_path)
        else:
            import fnmatch
            all_files = os.listdir(base_path)
            files = [f for f in all_files if fnmatch.fnmatch(f, pattern)]

        return [str(Path(base_path) / f) for f in files]
    except Exception:
        return []


def check_resource_exists(relative_path: str) -> bool:
    """
    Проверить существование ресурса

    Args:
        relative_path: Относительный путь к ресурсу

    Returns:
        True если ресурс существует, иначе False
    """
    try:
        full_path = resource_path(relative_path)
        return os.path.exists(full_path)
    except Exception:
        return False


# Совместимость с существующим кодом
def get_prompt_path(prompt_name: str) -> Optional[str]:
    """
    Получить путь к файлу промпта

    Args:
        prompt_name: Имя файла промпта (например, 'smm_analysis_v3.txt')

    Returns:
        Полный путь к файлу промпта или None если не найден
    """
    path = resource_path_safe(f'prompts/{prompt_name}')
    if path:
        return path

    # Пробуем также в корневой директории
    path = resource_path_safe(prompt_name)
    return path


# Для отладки
def debug_paths():
    """Вывести отладочную информацию о путях"""
    print("=" * 60)
    print("DEBUG PATHS:")
    print(f"  Base dir: {get_base_dir()}")
    print(f"  Data dir: {get_data_dir()}")
    print(f"  Env file: {get_env_file_path()}")
    print(f"  DB path: {get_db_path()}")
    print(f"  _MEIPASS: {getattr(sys, '_MEIPASS', 'Not set')}")
    print(f"  Frozen: {getattr(sys, 'frozen', 'Not set')}")
    print(f"  Executable: {getattr(sys, 'executable', 'Not set')}")
    print("=" * 60)


if __name__ == "__main__":
    # Тестирование
    debug_paths()

    # Проверка промптов
    print("\nChecking prompts:")
    for prompt_file in ['smm_analysis.txt', 'smm_analysis_v2.txt', 'smm_analysis_v3.txt']:
        exists = check_resource_exists(f'prompts/{prompt_file}')
        print(f"  prompts/{prompt_file}: {'✓ Found' if exists else '✗ Not found'}")

    # Проверка .env
    print(f"\n  .env file: {get_env_file_path()}")
    print(f"  DB path: {get_db_path()}")
