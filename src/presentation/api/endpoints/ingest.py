from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from typing import List, Dict, Any, Optional
import uuid
from src.presentation.dependencies import get_container, AppContainer

router = APIRouter(prefix="/ingest", tags=["ingest"])

class DocumentItem(BaseModel):
    text: str = Field(..., description="Raw text content of the document segment.")
    id: Optional[str] = Field(default=None, description="Optional custom identifier.")
    metadata: Optional[Dict[str, Any]] = Field(default=None, description="Optional metadata key-values.")

class IngestRequest(BaseModel):
    collection: str = Field(default="enterprise_docs", description="Namespace/Collection target in Vector DB.")
    documents: List[DocumentItem] = Field(..., description="List of document segments to ingest.")

@router.post("", status_code=status.HTTP_200_OK)
async def ingest_documents(
    payload: IngestRequest,
    container: AppContainer = Depends(get_container)
):
    if not payload.documents:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Document list cannot be empty."
        )

    texts = [doc.text for doc in payload.documents]
    metadatas = [doc.metadata or {} for doc in payload.documents]
    ids = [doc.id or str(uuid.uuid4()) for doc in payload.documents]

    try:
        # Load through abstract vector database adapter
        await container.vector_db.add_documents(
            collection_name=payload.collection,
            documents=texts,
            metadatas=metadatas,
            ids=ids
        )
        return {
            "status": "success",
            "message": f"Successfully ingested {len(texts)} segments into collection '{payload.collection}'."
        }
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Ingestion failed: {str(e)}"
        )
