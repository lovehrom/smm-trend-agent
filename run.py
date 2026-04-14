#!/usr/bin/env python3
"""
SMM Trend Agent - Launcher
Запуск главного приложения с GUI интерфейсом
"""

import sys
import os
from pathlib import Path

# Добавляем текущую директорию в путь для импортов
current_dir = Path(__file__).parent
sys.path.insert(0, str(current_dir))

try:
    from gui_premium import main
    main()
except ImportError as e:
    print(f"Ошибка импорта: {e}")
    print("Убедитесь, что установлены все зависимости:")
    print("pip install -r requirements.txt")
    sys.exit(1)
except Exception as e:
    print(f"Ошибка запуска приложения: {e}")
    sys.exit(1)