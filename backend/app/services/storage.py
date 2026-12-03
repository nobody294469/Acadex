import shutil
from abc import ABC, abstractmethod
from pathlib import Path
from app.core.config import settings


class StorageBackend(ABC):
    @abstractmethod
    def save_file(self, student_id: int, subject_id: int, filename: str, content: bytes) -> str:
        """Saves a file and returns its path/identifier."""
        pass

    @abstractmethod
    def get_file(self, file_path: str) -> bytes | None:
        """Retrieves raw file bytes."""
        pass

    @abstractmethod
    def delete_file(self, file_path: str) -> bool:
        """Deletes a single file."""
        pass

    @abstractmethod
    def delete_subject_directory(self, student_id: int, subject_id: int) -> bool:
        """Deletes all stored files and the directory for a subject."""
        pass


class LocalStorageBackend(StorageBackend):
    def __init__(self, base_dir: str | None = None):
        self.base_dir = Path(base_dir or settings.UPLOAD_DIR)
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def _get_subject_dir(self, student_id: int, subject_id: int) -> Path:
        path = self.base_dir / str(student_id) / str(subject_id)
        path.mkdir(parents=True, exist_ok=True)
        return path

    def save_file(self, student_id: int, subject_id: int, filename: str, content: bytes) -> str:
        subject_dir = self._get_subject_dir(student_id, subject_id).resolve()
        safe_name = Path(filename).name
        if not safe_name or safe_name in (".", "..") or "\x00" in filename:
            raise ValueError("Invalid storage filename.")
        target_path = (subject_dir / safe_name).resolve()
        if not target_path.is_relative_to(subject_dir):
            raise ValueError("Path traversal detected in storage filename.")
        target_path.write_bytes(content)
        return str(target_path)

    def get_file(self, file_path: str) -> bytes | None:
        p = Path(file_path).resolve()
        if not p.is_relative_to(self.base_dir.resolve()):
            return None
        if p.exists() and p.is_file():
            return p.read_bytes()
        return None

    def delete_file(self, file_path: str) -> bool:
        p = Path(file_path).resolve()
        if not p.is_relative_to(self.base_dir.resolve()):
            return False
        if p.exists() and p.is_file():
            p.unlink()
            return True
        return False

    def delete_subject_directory(self, student_id: int, subject_id: int) -> bool:
        path = self.base_dir / str(student_id) / str(subject_id)
        if path.exists() and path.is_dir():
            shutil.rmtree(path, ignore_errors=True)
            return True
        return False


# Singleton instance
_storage_instance: StorageBackend = LocalStorageBackend()


def get_storage() -> StorageBackend:
    return _storage_instance
