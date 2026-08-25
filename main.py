import os
import time
import requests
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

app = FastAPI(title="GlowUp AI Backend", version="1.0.0")

BFL_API_KEY = os.getenv("BFL_API_KEY")
BFL_ENDPOINT = os.getenv(
    "BFL_ENDPOINT",
    "https://api.bfl.ai/v1/flux-2-pro-preview"
)


class GenerateRequest(BaseModel):
    prompt: str = Field(min_length=1)
    width: int = Field(default=1024, ge=256, le=2048)
    height: int = Field(default=1024, ge=256, le=2048)


@app.get("/health")
def health():
    return {
        "status": "ok",
        "service": "GlowUp AI Backend"
    }


@app.post("/generate")
def generate_image(request: GenerateRequest):
    if not BFL_API_KEY:
        raise HTTPException(
            status_code=500,
            detail="BFL_API_KEY is not configured"
        )

    headers = {
        "accept": "application/json",
        "x-key": BFL_API_KEY,
        "Content-Type": "application/json",
    }

    payload = {
        "prompt": request.prompt,
        "width": request.width,
        "height": request.height,
    }

    try:
        response = requests.post(
            BFL_ENDPOINT,
            headers=headers,
            json=payload,
            timeout=60
        )
        response.raise_for_status()
        task = response.json()

    except requests.RequestException as exc:
        raise HTTPException(
            status_code=502,
            detail=f"BFL request failed: {exc}"
        )

    polling_url = task.get("polling_url")

    if not polling_url:
        raise HTTPException(
            status_code=502,
            detail="BFL did not return a polling URL"
        )

    for _ in range(120):
        time.sleep(0.5)

        try:
            result_response = requests.get(
                polling_url,
                headers={
                    "accept": "application/json",
                    "x-key": BFL_API_KEY
                },
                timeout=30
            )
            result_response.raise_for_status()
            result = result_response.json()

        except requests.RequestException as exc:
            raise HTTPException(
                status_code=502,
                detail=f"BFL polling failed: {exc}"
            )

        status = result.get("status")

        if status == "Ready":
            sample = (result.get("result") or {}).get("sample")

            return {
                "status": "ready",
                "image_url": sample,
                "task_id": task.get("id")
            }

        if status in {
            "Error",
            "Failed",
            "Content Moderated",
            "Request Moderated"
        }:
            raise HTTPException(
                status_code=502,
                detail=result
            )

    raise HTTPException(
        status_code=504,
        detail="Image generation timed out"
    )


@app.get("/")
def root():
    return {
        "service": "GlowUp AI Backend",
        "health": "/health"
    }
