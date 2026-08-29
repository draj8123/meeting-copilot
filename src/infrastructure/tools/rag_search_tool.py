from typing import Dict, Any
from src.application.interfaces.tool_registry import ITool
from src.application.interfaces.vector_db import IVectorDB

class RAGSearchTool(ITool):
    def __init__(self, vector_db: IVectorDB, default_collection: str = "enterprise_docs"):
        self.vector_db = vector_db
        self.default_collection = default_collection

    @property
    def name(self) -> str:
        return "rag_search"

    @property
    def description(self) -> str:
        return "Search the enterprise knowledge base / technical documentation for relevant guidelines or answers."

    @property
    def parameters_schema(self) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Semantic query terms to search for (e.g. 'oauth configuration token lifetime')"
                },
                "collection": {
                    "type": "string",
                    "description": "Optional name of document namespace. Defaults to enterprise docs."
                }
            },
            "required": ["query"]
        }

    async def execute(self, arguments: Dict[str, Any]) -> str:
        query = arguments.get("query")
        if not query:
            return "Error: query parameter is required."
        
        collection = arguments.get("collection", self.default_collection)
        
        results = await self.vector_db.query(
            collection_name=collection,
            query_text=query,
            n_results=3
        )
        
        if not results:
            return f"No documentation matches found in '{collection}' for query: '{query}'"
            
        formatted_results = []
        for idx, doc in enumerate(results):
            formatted_results.append(f"[Match {idx+1}]:\n{doc}")
            
        return "\n\n".join(formatted_results)
