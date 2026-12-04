import shutil
import uuid
from abc import ABC, abstractmethod
from pathlib import Path
import httpx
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
        """Deletes all stored files and the directory/prefix for a subject."""
        pass

    @abstractmethod
    def delete_student_directory(self, student_id: int) -> bool:
        """Deletes all stored files and the directory/prefix for a student."""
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

    def delete_student_directory(self, student_id: int) -> bool:
        path = self.base_dir / str(student_id)
        if path.exists() and path.is_dir():
            shutil.rmtree(path, ignore_errors=True)
            return True
        return False


class SupabaseStorageBackend(StorageBackend):
    """Private persistent object storage adapter for Supabase Storage REST API."""

    def __init__(
        self,
        supabase_url: str | None = None,
        service_role_key: str | None = None,
        bucket: str | None = None,
    ):
        self.base_url = (supabase_url or settings.SUPABASE_URL or "").rstrip("/")
        self.api_key = (service_role_key or settings.SUPABASE_SERVICE_ROLE_KEY or "").strip()
        self.bucket = (bucket or settings.SUPABASE_STORAGE_BUCKET or "acadex-materials").strip()
        if not self.base_url or not self.api_key:
            raise RuntimeError("SupabaseStorageBackend requires SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY.")

    def _headers(self, content_type: str | None = None) -> dict[str, str]:
        h: dict[str, str] = {"apikey": self.api_key}
        # New sb_secret_ keys must use the apikey header only (not Bearer JWT).
        if not self.api_key.startswith("sb_secret_"):
            h["Authorization"] = f"Bearer {self.api_key}"
        if content_type:
            h["Content-Type"] = content_type
        return h

    @staticmethod
    def _validate_key_for_student(object_key: str, student_id: int | None = None) -> str:
        clean = object_key.lstrip("/")
        if ".." in clean or "\x00" in clean or not clean:
            raise ValueError("Invalid object storage key.")
        if student_id is not None and not clean.startswith(f"{student_id}/"):
            raise ValueError("Cross-student storage access denied.")
        return clean

    def save_file(self, student_id: int, subject_id: int, filename: str, content: bytes) -> str:
        safe_name = Path(filename).name
        if not safe_name or safe_name in (".", "..") or "\x00" in filename:
            raise ValueError("Invalid storage filename.")
        obj_key = f"{student_id}/{subject_id}/{uuid.uuid4().hex[:12]}_{safe_name}"
        url = f"{self.base_url}/storage/v1/object/{self.bucket}/{obj_key}"
        with httpx.Client(timeout=30.0) as client:
            resp = client.post(
                url,
                content=content,
                headers={**self._headers("application/octet-stream"), "x-upsert": "true"},
            )
            if resp.status_code >= 400:
                raise RuntimeError(f"Supabase Storage upload failed ({resp.status_code}).")
        return obj_key

    def get_file(self, file_path: str) -> bytes | None:
        clean = self._validate_key_for_student(file_path)
        url = f"{self.base_url}/storage/v1/object/authenticated/{self.bucket}/{clean}"
        with httpx.Client(timeout=30.0) as client:
            resp = client.get(url, headers=self._headers())
            if resp.status_code == 200:
                return resp.content
        return None

    def create_signed_url(self, file_path: str, expires_in: int = 60) -> str | None:
        clean = self._validate_key_for_student(file_path)
        url = f"{self.base_url}/storage/v1/object/sign/{self.bucket}/{clean}"
        with httpx.Client(timeout=15.0) as client:
            resp = client.post(
                url,
                json={"expiresIn": max(15, min(300, int(expires_in)))},
                headers=self._headers("application/json"),
            )
            if resp.status_code == 200:
                signed_path = resp.json().get("signedURL")
                if signed_path:
                    return f"{self.base_url}/storage/v1{signed_path}" if signed_path.startswith("/") else signed_path
        return None

    def delete_file(self, file_path: str) -> bool:
        clean = self._validate_key_for_student(file_path)
        url = f"{self.base_url}/storage/v1/object/{self.bucket}"
        with httpx.Client(timeout=20.0) as client:
            resp = client.request("DELETE", url, json={"prefixes": [clean]}, headers=self._headers("application/json"))
            return resp.status_code < 400

    def _delete_prefix(self, prefix: str) -> bool:
        list_url = f"{self.base_url}/storage/v1/object/list/{self.bucket}"
        with httpx.Client(timeout=25.0) as client:
            resp = client.post(
                list_url,
                json={"prefix": prefix, "limit": 1000, "offset": 0},
                headers=self._headers("application/json"),
            )
            if resp.status_code >= 400:
                return False
            items = resp.json() or []
            keys = [f"{prefix}/{item['name']}" for item in items if isinstance(item, dict) and item.get("name")]
            if not keys:
                return True
            del_url = f"{self.base_url}/storage/v1/object/{self.bucket}"
            d_resp = client.request("DELETE", del_url, json={"prefixes": keys}, headers=self._headers("application/json"))
            return d_resp.status_code < 400

    def delete_subject_directory(self, student_id: int, subject_id: int) -> bool:
        return self._delete_prefix(f"{student_id}/{subject_id}")

    def delete_student_directory(self, student_id: int) -> bool:
        return self._delete_prefix(f"{student_id}")


_local_storage_instance: StorageBackend = LocalStorageBackend()
_supabase_storage_instance: StorageBackend | None = None


def get_storage() -> StorageBackend:
    global _supabase_storage_instance
    if (settings.STORAGE_BACKEND or "local").strip().lower() == "supabase":
        if _supabase_storage_instance is None:
            _supabase_storage_instance = SupabaseStorageBackend()
        return _supabase_storage_instance
    return _local_storage_instance
