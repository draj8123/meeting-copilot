import asyncio
from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Query, Depends
from src.presentation.dependencies import get_container, AppContainer
from src.infrastructure.logger import get_logger

logger = get_logger("AudioStreamWS")
router = APIRouter(prefix="/ws", tags=["websockets"])

@router.websocket("/meetings/{meeting_id}/stream")
async def audio_stream_endpoint(
    websocket: WebSocket,
    meeting_id: str,
    speaker: str = "Unknown",
    container: AppContainer = Depends(get_container)
):
    await websocket.accept()
    logger.info(f"WebSocket client connected for meeting={meeting_id}, speaker={speaker}")
    
    # 2 seconds of 16kHz 16-bit mono PCM = 16000 * 2 bytes/sample * 2 seconds = 64000 bytes
    BUFFER_SIZE = 64000
    audio_buffer = bytearray()

    meeting = container.memory_store.get_meeting(meeting_id)
    if not meeting:
        # Auto-create session if missing
        from src.domain.entities.meeting import MeetingSession
        meeting = MeetingSession(id=meeting_id)
        container.memory_store.save_meeting(meeting)

    try:
        while True:
            # Receive binary audio data chunk (PCM Mono)
            data = await websocket.receive_bytes()
            audio_buffer.extend(data)

            if len(audio_buffer) >= BUFFER_SIZE:
                # Extract chunk to transcribe
                chunk_to_process = bytes(audio_buffer[:BUFFER_SIZE])
                # Shift buffer
                audio_buffer = audio_buffer[BUFFER_SIZE:]

                # Transcribe chunk synchronously or in ThreadPoolExecutor since Whisper is CPU-bound
                loop = asyncio.get_running_loop()
                text = await loop.run_in_executor(
                    None,
                    container.process_audio_use_case.execute,
                    meeting_id,
                    chunk_to_process,
                    speaker
                )

                if text:
                    # Echo transcribed text back to client
                    await websocket.send_json({
                        "type": "transcript",
                        "speaker": speaker,
                        "text": text
                    })
                    logger.info(f"Transcribed for {meeting_id}: {text}")

                    # Trigger copilot suggestion generation asynchronously
                    # This guarantees the websocket remains responsive and doesn't block on LLM calls
                    asyncio.create_task(
                        trigger_hints_generation(websocket, meeting_id, container)
                    )

    except WebSocketDisconnect:
        logger.info(f"WebSocket disconnected for meeting={meeting_id}")
    except Exception as e:
        logger.error(f"WebSocket connection error in meeting={meeting_id}: {e}")
        try:
            await websocket.close()
        except Exception:
            pass

async def trigger_hints_generation(websocket: WebSocket, meeting_id: str, container: AppContainer):
    """
    Asynchronously retrieves the current active persona, triggers the hints use case,
    and pushes the generated copilot suggestions to the user.
    """
    try:
        meeting = container.memory_store.get_meeting(meeting_id)
        if not meeting:
            return

        persona = container.personas.get(meeting.persona_key)
        if not persona:
            return

        # Execute Hints Use Case (this calls Kong AI Gateway RAG + LLM)
        suggestion = await container.generate_hints_use_case.execute(
            meeting_id=meeting_id,
            persona=persona
        )

        if suggestion:
            await websocket.send_json({
                "type": "suggestion",
                "suggestion": {
                    "id": suggestion.id,
                    "suggestion_type": suggestion.suggestion_type,
                    "content": suggestion.content,
                    "source_doc_links": suggestion.source_doc_links,
                    "created_at": suggestion.created_at
                }
            })
            logger.info(f"Pushed suggestion to client for meeting={meeting_id}")
            
    except Exception as e:
        logger.error(f"Background hints generation failed: {e}")
