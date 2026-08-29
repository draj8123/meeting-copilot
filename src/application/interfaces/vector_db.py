from abc import ABC, abstractmethod
from typing import List, Dict, Any

class IVectorDB(ABC):
    @abstractmethod
    async def add_documents(self, collection_name: str, documents: List[str], metadatas: List[Dict[str, Any]], ids: List[str]) -> None:
        """
        Store embedded document segments into a named collection.
        """
        pass

    @abstractmethod
    async def query(self, collection_name: str, query_text: str, n_results: int = 3) -> List[str]:
        """
        Find top K semantically relevant documents for a given query text.
        """
        pass

    @abstractmethod
    async def delete_collection(self, collection_name: str) -> None:
        """
        Delete a collection.
        """
        pass
