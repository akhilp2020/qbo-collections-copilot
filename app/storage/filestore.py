"""File storage abstraction layer for PDFs.

This module provides a pluggable interface for storing and retrieving PDFs.
Currently implements LocalFileStore, but can be extended to S3 or other backends.
"""
import logging
from abc import ABC, abstractmethod
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)


class FileStore(ABC):
    """Abstract interface for file storage operations."""

    @abstractmethod
    async def store(self, key: str, data: bytes) -> None:
        """Store data under the given key."""
        pass

    @abstractmethod
    async def retrieve(self, key: str) -> Optional[bytes]:
        """Retrieve data by key. Returns None if not found or expired."""
        pass

    @abstractmethod
    async def exists(self, key: str) -> bool:
        """Check if a file exists and is not expired."""
        pass

    @abstractmethod
    async def delete(self, key: str) -> None:
        """Delete a file by key."""
        pass

    @abstractmethod
    async def cleanup_expired(self) -> int:
        """Remove expired files. Returns count of deleted files."""
        pass


class LocalFileStore(FileStore):
    """Local filesystem storage implementation with TTL support."""

    def __init__(self, base_path: Path, ttl_minutes: int = 0):
        """
        Initialize local file store.

        Args:
            base_path: Root directory for storing files
            ttl_minutes: Time-to-live in minutes. 0 = no caching (default)
        """
        self.base_path = base_path
        self.ttl_minutes = ttl_minutes
        self.enabled = ttl_minutes > 0

        if self.enabled:
            try:
                self.base_path.mkdir(parents=True, exist_ok=True)
                logger.info(f"PDF cache enabled: {base_path} (TTL: {ttl_minutes}m)")
            except OSError as e:
                logger.warning(f"PDF cache disabled: cannot create cache directory {base_path}: {e}")
                self.enabled = False
        else:
            logger.info("PDF cache disabled (TTL=0)")

    def _get_file_path(self, key: str) -> Path:
        """Get full file path for a given key."""
        # key format: "{tenant_id}/{qbo_invoice_id}.pdf"
        return self.base_path / key

    def _is_expired(self, file_path: Path) -> bool:
        """Check if file is expired based on modification time."""
        if not self.enabled or self.ttl_minutes <= 0:
            return True

        if not file_path.exists():
            return True

        mtime = datetime.fromtimestamp(file_path.stat().st_mtime)
        expiry_time = mtime + timedelta(minutes=self.ttl_minutes)
        return datetime.now() >= expiry_time

    async def store(self, key: str, data: bytes) -> None:
        """Store PDF data to disk."""
        if not self.enabled:
            return

        file_path = self._get_file_path(key)
        file_path.parent.mkdir(parents=True, exist_ok=True)

        try:
            file_path.write_bytes(data)
            logger.info(f"Cached PDF: {key} ({len(data)} bytes)")
        except Exception as e:
            logger.error(f"Failed to cache PDF {key}: {e}")

    async def retrieve(self, key: str) -> Optional[bytes]:
        """Retrieve PDF data from disk if not expired."""
        if not self.enabled:
            return None

        file_path = self._get_file_path(key)

        if not file_path.exists():
            return None

        if self._is_expired(file_path):
            logger.debug(f"Cache expired: {key}")
            # Delete expired file
            try:
                file_path.unlink()
            except Exception as e:
                logger.warning(f"Failed to delete expired cache {key}: {e}")
            return None

        try:
            data = file_path.read_bytes()
            logger.info(f"Cache hit: {key} ({len(data)} bytes)")
            return data
        except Exception as e:
            logger.error(f"Failed to read cached PDF {key}: {e}")
            return None

    async def exists(self, key: str) -> bool:
        """Check if file exists and is not expired."""
        if not self.enabled:
            return False

        file_path = self._get_file_path(key)
        return file_path.exists() and not self._is_expired(file_path)

    async def delete(self, key: str) -> None:
        """Delete a cached file."""
        if not self.enabled:
            return

        file_path = self._get_file_path(key)
        try:
            if file_path.exists():
                file_path.unlink()
                logger.info(f"Deleted cache: {key}")
        except Exception as e:
            logger.error(f"Failed to delete cache {key}: {e}")

    async def cleanup_expired(self) -> int:
        """Remove all expired PDF files."""
        if not self.enabled or not self.base_path.exists():
            return 0

        deleted_count = 0
        try:
            for file_path in self.base_path.rglob("*.pdf"):
                if self._is_expired(file_path):
                    try:
                        file_path.unlink()
                        deleted_count += 1
                    except Exception as e:
                        logger.warning(f"Failed to delete {file_path}: {e}")

            # Clean up empty directories
            for dir_path in sorted(self.base_path.rglob("*"), reverse=True):
                if dir_path.is_dir() and not any(dir_path.iterdir()):
                    try:
                        dir_path.rmdir()
                    except Exception:
                        pass

            if deleted_count > 0:
                logger.info(f"Cleaned up {deleted_count} expired PDF cache files")

        except Exception as e:
            logger.error(f"Error during cache cleanup: {e}")

        return deleted_count
