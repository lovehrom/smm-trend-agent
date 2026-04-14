import threading
import time
import uuid
from datetime import datetime, timedelta
from typing import Dict, List, Optional
from dataclasses import dataclass, field
from enum import Enum

class TaskStatus(Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"

@dataclass
class Task:
    id: str
    niche: str
    status: TaskStatus = TaskStatus.PENDING
    progress: int = 0
    current_step: str = ""
    total_steps: List[str] = field(default_factory=list)
    created_at: datetime = field(default_factory=datetime.now)
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    error_message: Optional[str] = None
    result: Optional[List[Dict]] = None

class TaskMonitor:
    """
    Система мониторинга и управления задачами
    """
    
    def __init__(self):
        self.tasks: Dict[str, Task] = {}
        self.lock = threading.Lock()
        self._cleanup_interval = 3600  # Чистка старых задач каждый час
        
    def create_task(self, niche: str, total_steps: List[str]) -> str:
        """Создает новую задачу"""
        task_id = str(uuid.uuid4())
        
        with self.lock:
            task = Task(
                id=task_id,
                niche=niche,
                total_steps=total_steps
            )
            self.tasks[task_id] = task
        
        return task_id
    
    def start_task(self, task_id: str):
        """Начинает выполнение задачи"""
        with self.lock:
            if task_id in self.tasks:
                task = self.tasks[task_id]
                task.status = TaskStatus.RUNNING
                task.started_at = datetime.now()
                task.progress = 0
                task.current_step = task.total_steps[0] if task.total_steps else ""
    
    def update_progress(self, task_id: str, step_index: int, step_description: str = ""):
        """Обновляет прогресс задачи"""
        with self.lock:
            if task_id in self.tasks:
                task = self.tasks[task_id]
                if step_index < len(task.total_steps):
                    task.current_step = step_description or task.total_steps[step_index]
                    # Прогресс рассчитывается как (текущий шаг + 1) / общее количество шагов
                    task.progress = int(((step_index + 1) / len(task.total_steps)) * 100)
                else:
                    task.current_step = step_description
                    task.progress = 100
    
    def complete_task(self, task_id: str, result: List[Dict]):
        """Завершает задачу успешно"""
        with self.lock:
            if task_id in self.tasks:
                task = self.tasks[task_id]
                task.status = TaskStatus.COMPLETED
                task.completed_at = datetime.now()
                task.progress = 100
                task.current_step = "Завершено"
                task.result = result
    
    def fail_task(self, task_id: str, error_message: str):
        """Отмечает задачу как неудачную"""
        with self.lock:
            if task_id in self.tasks:
                task = self.tasks[task_id]
                task.status = TaskStatus.FAILED
                task.completed_at = datetime.now()
                task.error_message = error_message
                task.current_step = f"Ошибка: {error_message}"
    
    def cancel_task(self, task_id: str):
        """Отменяет задачу"""
        with self.lock:
            if task_id in self.tasks:
                task = self.tasks[task_id]
                task.status = TaskStatus.CANCELLED
                task.completed_at = datetime.now()
                task.current_step = "Отменено"
    
    def get_task(self, task_id: str) -> Optional[Task]:
        """Получает задачу по ID"""
        with self.lock:
            return self.tasks.get(task_id)
    
    def get_all_tasks(self) -> List[Task]:
        """Получает все задачи"""
        with self.lock:
            return list(self.tasks.values())
    
    def get_active_tasks(self) -> List[Task]:
        """Получает активные задачи"""
        with self.lock:
            return [task for task in self.tasks.values() 
                   if task.status in [TaskStatus.PENDING, TaskStatus.RUNNING]]
    
    def get_recent_tasks(self, limit: int = 10) -> List[Task]:
        """Получает последние задачи"""
        with self.lock:
            sorted_tasks = sorted(
                self.tasks.values(),
                key=lambda x: x.created_at,
                reverse=True
            )
            return sorted_tasks[:limit]
    
    def cleanup_old_tasks(self, max_age_hours: int = 24):
        """Удаляет старые задачи"""
        cutoff_time = datetime.now() - timedelta(hours=max_age_hours)
        
        with self.lock:
            old_task_ids = [
                task_id for task_id, task in self.tasks.items()
                if task.created_at < cutoff_time and 
                   task.status in [TaskStatus.COMPLETED, TaskStatus.FAILED, TaskStatus.CANCELLED]
            ]
            
            for task_id in old_task_ids:
                del self.tasks[task_id]
            
            if old_task_ids:
                print(f"🧹 Удалено {len(old_task_ids)} старых задач")
    
    def start_cleanup_thread(self):
        """Запускает фоновый поток для очистки старых задач"""
        def cleanup():
            while True:
                time.sleep(self._cleanup_interval)
                self.cleanup_old_tasks()
        
        cleanup_thread = threading.Thread(target=cleanup, daemon=True)
        cleanup_thread.start()

# Глобальный монитор задач
task_monitor = TaskMonitor()
task_monitor.start_cleanup_thread()