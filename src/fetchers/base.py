from abc import ABC, abstractmethod
from datetime import datetime

from src.models import RawItem


class BaseFetcher(ABC):
    @abstractmethod
    async def fetch(self, since: datetime) -> list[RawItem]:
        """Fetch items published since `since`. Returns list of RawItem."""
        ...
