#!/usr/bin/env python3
"""
Скрипт для упаковки SMM Trend Agent в exe файл
"""
import os
import sys
import subprocess
import shutil
from pathlib import Path

def install_build_requirements():
    """Установка зависимостей для сборки"""
    print("🔧 Установка зависимостей для сборки...")
    try:
        subprocess.check_call([
            sys.executable, '-m', 'pip', 'install', '-r', 'build_requirements.txt'
        ])
        print("✅ Зависимости успешно установлены")
    except subprocess.CalledProcessError as e:
        print(f"❌ Ошибка установки зависимостей: {e}")
        return False
    return True

def install_project_dependencies():
    """Установка зависимостей проекта"""
    print("📦 Установка зависимостей проекта...")
    try:
        subprocess.check_call([
            sys.executable, '-m', 'pip', 'install', '-r', 'requirements.txt'
        ])
        print("✅ Зависимости проекта успешно установлены")
    except subprocess.CalledProcessError as e:
        print(f"❌ Ошибка установки зависимостей проекта: {e}")
        return False
    return True

def create_env_file():
    """Создание .env файла если отсутствует"""
    if not os.path.exists('.env'):
        print("📝 Создание шаблона .env файла...")
        shutil.copy('.env.example', '.env')
        print("⚠️  Необходимо отредактировать .env файл и добавить ваш OPENROUTER_API_KEY")

def build_executable():
    """Сборка exe файла с помощью PyInstaller"""
    print("🏗️  Сборка exe файла...")

    # Очистка предыдущих сборок
    if os.path.exists('dist'):
        shutil.rmtree('dist')
    if os.path.exists('build'):
        shutil.rmtree('build')

    try:
        # Запуск PyInstaller
        subprocess.check_call([
            sys.executable, '-m', 'PyInstaller',
            '--clean',
            '--noconfirm',
            'build_exe.spec'
        ])
        print("✅ Exe файл успешно создан в директории dist/")
        return True
    except subprocess.CalledProcessError as e:
        print(f"❌ Ошибка сборки exe файла: {e}")
        return False

def create_portable_package():
    """Создание переносного пакета с необходимыми файлами"""
    dist_dir = Path('dist')
    portable_dir = dist_dir / 'SMM_Trend_Agent_Portable'

    if portable_dir.exists():
        shutil.rmtree(portable_dir)

    portable_dir.mkdir(parents=True)

    # Копирование exe файла
    exe_files = list(dist_dir.glob('*.exe'))
    if not exe_files:
        print("❌ Exe файл не найден в dist/")
        return False

    shutil.copy2(exe_files[0], portable_dir / exe_files[0].name)

    # Копирование необходимых файлов
    essential_files = [
        '.env.example',
        'README.md',
        'CLAUDE.md'
    ]

    for file in essential_files:
        if os.path.exists(file):
            shutil.copy2(file, portable_dir / file)

    # Создание инструкции
    instructions = """
# SMM Trend Agent - Инструкция по установке

## Быстрый старт

1. **Настройка API ключа:**
   - Скопируйте файл `.env.example` в `.env`
   - Откройте `.env` в текстовом редакторе
   - Добавьте ваш API ключ: `OPENROUTER_API_KEY=sk-or-v1-ваш-ключ`

2. **Запуск программы:**
   - Запустите `SMM_Trend_Agent.exe`
   - Используйте премиум интерфейс для анализа трендов

## Системные требования
- Windows 10/11
- Интернет соединение для работы с API

## Параметры конфигурации (.env)
```
OPENROUTER_API_KEY=sk-or-v1-ваш-ключ
AI_MODEL=google/gemini-2.0-flash-exp:free  # Опционально
MAX_ITEMS_PER_SOURCE=50
MIN_VIEWS_THRESHOLD=1000
LOG_LEVEL=INFO
```

## Возможные проблемы

1. **Антивирус блокирует запуск:** Добавьте папку с программой в исключения антивируса
2. **Ошибка API ключа:** Проверьте правильность ключа в файле `.env`
3. **Программа не запускается:** Запустите от имени администратора

Поддержка и документация: https://github.com/your-repo
"""

    with open(portable_dir / 'ИНСТРУКЦИЯ.md', 'w', encoding='utf-8') as f:
        f.write(instructions)

    print(f"✅ Переносной пакет создан: {portable_dir}")
    return True

def main():
    """Основная функция сборки"""
    print("🚀 Сборка SMM Trend Agent в exe файл")
    print("=" * 50)

    # Проверка, что мы в правильной директории
    if not os.path.exists('run.py'):
        print("❌ Ошибка: Не найден файл run.py. Убедитесь, что вы в директории проекта")
        return

    # Установка зависимостей
    if not install_build_requirements():
        return

    if not install_project_dependencies():
        return

    # Создание .env файла
    create_env_file()

    # Сборка exe
    if build_executable():
        # Создание переносного пакета
        create_portable_package()

        print("\n" + "=" * 50)
        print("🎉 Сборка завершена успешно!")
        print("📁 Готовый файл: dist/SMM_Trend_Agent_Portable/")
        print("📖 Инструкция: dist/SMM_Trend_Agent_Portable/ИНСТРУКЦИЯ.md")
        print("\n⚠️  Не забудьте настроить .env файл с вашим API ключом!")

if __name__ == "__main__":
    main()