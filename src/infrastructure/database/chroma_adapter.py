import chromadb
from typing import List, Dict, Any, Optional
from src.application.interfaces.vector_db import IVectorDB
from src.application.interfaces.llm_gateway import ILLMGateway
from src.infrastructure.logger import get_logger

logger = get_logger("ChromaAdapter")

class ChromaAdapter(IVectorDB):
    def __init__(
        self,
        llm_gateway: ILLMGateway,
        chroma_url: Optional[str] = None,
        chroma_db_path: str = "./data/chroma"
    ):
        self.llm_gateway = llm_gateway
        if chroma_url:
            logger.info(f"Connecting to remote Chroma DB at {chroma_url}")
            # Remote client (e.g. inside Docker compose network)
            # URL format is like: http://chromadb:8000
            host_clean = chroma_url.replace("http://", "").replace("https://", "")
            if ":" in host_clean:
                host, port_str = host_clean.split(":")
                port = int(port_str)
            else:
                host = host_clean
                port = 8000
            self.client = chromadb.HttpClient(host=host, port=port)
        else:
            logger.info(f"Connecting to local persistent Chroma DB at {chroma_db_path}")
            # Local persistent client
            self.client = chromadb.PersistentClient(path=chroma_db_path)

    async def add_documents(
        self,
        collection_name: str,
        documents: List[str],
        metadatas: List[Dict[str, Any]],
        ids: List[str]
    ) -> None:
        """
        Fetch embeddings from Kong AI Gateway asynchronously and store them.
        """
        try:
            collection = self.client.get_or_create_collection(name=collection_name)
            
            embeddings = []
            for doc in documents:
                emb = await self.llm_gateway.get_embeddings(doc)
                embeddings.append(emb)
                
            collection.add(
                ids=ids,
                documents=documents,
                embeddings=embeddings,
                metadatas=metadatas
            )
            logger.info(f"Successfully stored {len(documents)} documents in Chroma collection '{collection_name}'")
        except Exception as e:
            logger.error(f"Error adding documents to Chroma: {e}")
            raise e

    async def query(self, collection_name: str, query_text: str, n_results: int = 3) -> List[str]:
        """
        Generate query vector via Kong AI Gateway and search Chroma collection.
        """
        try:
            collection = self.client.get_collection(name=collection_name)
        except Exception:
            logger.warning(f"Chroma collection '{collection_name}' does not exist.")
            return []

        try:
            # Generate query vector via Kong AI Gateway
            query_vector = await self.llm_gateway.get_embeddings(query_text)
            
            results = collection.query(
                query_embeddings=[query_vector],
                n_results=n_results
            )
            
            documents = results.get("documents", [[]])
            return documents[0] if documents else []
        except Exception as e:
            logger.error(f"Error querying Chroma collection '{collection_name}': {e}")
            return []

    async def delete_collection(self, collection_name: str) -> None:
        try:
            self.client.delete_collection(name=collection_name)
            logger.info(f"Deleted Chroma collection '{collection_name}'")
        except Exception as e:
            logger.error(f"Failed to delete Chroma collection '{collection_name}': {e}")
