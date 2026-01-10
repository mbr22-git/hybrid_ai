"""
Handles AI-based image analysis and clue extraction.
"""

import json
import re
import datetime
import logging
import time
from pathlib import Path
from typing import Optional

try:
    from PIL import Image
    from google import genai
    from google.genai import types

    HAS_GENAI = True
except ImportError:
    HAS_GENAI = False

from shape_up.models import (
    ShapeType,
    ArrowColor,
    ArrowDirection,
    AnalysisStatus,
    AnalysisResult,
)

logger = logging.getLogger(__name__)

AI_MODEL_NAME = "gemini-3-pro-preview"


class ImageClueExtractor:
    """Extracts puzzle clues from images using Google GenAI."""

    def __init__(
        self,
        api_key: Optional[str],
        system_prompt_path: Path,
        solve_prompt_path: Path,
        log_dir: Path,
    ):
        self.api_key = api_key
        self.system_prompt_path = system_prompt_path
        self.solve_prompt_path = solve_prompt_path
        self.log_dir = log_dir
        self.client = None

        if self.api_key and HAS_GENAI:
            self.client = genai.Client(api_key=self.api_key)

    def _get_extraction_schema(self):
        """Returns the JSON schema for the LLM response."""
        clue_details_schema = {
            "type": "OBJECT",
            "properties": {
                "shape": {
                    "type": "STRING",
                    "enum": [
                        e.value for e in ShapeType if e.value != ShapeType.BLANK.value
                    ],
                    "description": "The geometric shape of the symbol.",
                },
                "color": {
                    "type": "STRING",
                    "enum": [e.value for e in ArrowColor],
                    "description": "The fill color of the arrow/symbol.",
                },
                "visualDirection": {
                    "type": "STRING",
                    "enum": [e.value for e in ArrowDirection],
                    "description": "The direction the arrow visually points. MUST point into the grid.",
                },
            },
            "required": ["shape", "color", "visualDirection"],
        }

        details_prop = clue_details_schema.copy()
        details_prop["nullable"] = True

        slot_schema = {
            "type": "OBJECT",
            "properties": {
                "isPresent": {"type": "BOOLEAN"},
                "details": details_prop,
            },
            "required": ["isPresent"],
        }

        return {
            "type": "OBJECT",
            "properties": {
                "spatial_calibration": {"type": "STRING"},
                "top": {"type": "ARRAY", "items": slot_schema},
                "bottom": {"type": "ARRAY", "items": slot_schema},
                "left": {"type": "ARRAY", "items": slot_schema},
                "right": {"type": "ARRAY", "items": slot_schema},
            },
            "required": ["spatial_calibration", "top", "bottom", "left", "right"],
        }

    def _process_side(self, raw_data, side_name, target_list):
        """Parses and validates a single side of the grid."""
        side_data = raw_data.get(side_name, [])
        for i, slot in enumerate(side_data):
            if slot.get("isPresent") and slot.get("details"):
                det = slot["details"]
                try:
                    s = ShapeType(det["shape"])
                    c = ArrowColor(det["color"])
                    d = ArrowDirection(det["visualDirection"])

                    target_list.append(
                        {
                            "index": i + 1,
                            "dir": d.value,
                            "color": c.value,
                            "shape": s.value,
                        }
                    )
                except ValueError as e:
                    logger.warning(
                        "⚠️  Skipping invalid clue in %s index %d: %s", side_name, i, e
                    )

    def _save_audit_log(self, stats, raw_data):
        """Appends the full interaction to a log file."""
        self.log_dir.mkdir(parents=True, exist_ok=True)
        log_path = self.log_dir / "llm_audit_log.json"

        log_entry = {
            "meta": stats,
            "raw_response": raw_data,
        }

        try:
            with open(log_path, "a", encoding="utf-8") as f:
                f.write(json.dumps(log_entry, ensure_ascii=True) + "\n")
        except Exception as e:  # pylint: disable=broad-exception-caught
            logger.error("❌ Failed to write to audit log: %s", e)

    def extract(self, image_path: str) -> AnalysisResult:
        """Prod Mode: Sends image to LLM and returns an AnalysisResult."""
        if not HAS_GENAI or not self.client:
            return AnalysisResult(
                status=AnalysisStatus.ERROR,
                error="AI libraries missing or API Key not set.",
            )

        logger.info("👁️  Analyzing Image: %s", image_path)
        try:
            img = Image.open(image_path)
            if max(img.size) > 1024:
                original_size = img.size
                img.thumbnail((1024, 1024), Image.Resampling.LANCZOS)
                logger.info("📉 Resized image from %s to %s", original_size, img.size)

            output_schema = self._get_extraction_schema()

            try:
                with open(self.system_prompt_path, "r", encoding="utf-8") as f:
                    sys_prompt = f.read()
            except FileNotFoundError:
                sys_prompt = "Extract logic clues."

            user_prompt = "Extract the exterior clues. Do this twice or three times and compare your results before output one set of verified results."

            gen_config = types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=output_schema,
                temperature=0.0,
                max_output_tokens=8192,
                thinking_config=types.ThinkingConfig(thinking_budget=2048),
            )

            # Retry Logic with Exponential Backoff
            max_retries = 3
            response = None
            start_time = datetime.datetime.now()

            for attempt in range(max_retries):
                try:
                    response = self.client.models.generate_content(
                        model=AI_MODEL_NAME,
                        contents=[sys_prompt, user_prompt, img],
                        config=gen_config,
                    )
                    break
                except Exception as e:  # pylint: disable=broad-exception-caught
                    if attempt == max_retries - 1:
                        raise e
                    logger.warning(
                        "⚠️  LLM request failed (attempt %d/%d). Retrying in %ds... Error: %s",
                        attempt + 1,
                        max_retries,
                        2**attempt,
                        e,
                    )
                    time.sleep(2**attempt)

            duration = (datetime.datetime.now() - start_time).total_seconds()

            usage = response.usage_metadata if response else None
            prompt_tokens = usage.prompt_token_count if usage else 0
            response_tokens = usage.candidates_token_count if usage else 0
            total_tokens = usage.total_token_count if usage else 0

            stats = {
                "timestamp": datetime.datetime.now().isoformat(),
                "action": "extract",
                "image_path": str(image_path),
                "duration_sec": duration,
                "prompt_tokens": prompt_tokens,
                "response_tokens": response_tokens,
                "total_tokens": total_tokens,
                "model": AI_MODEL_NAME,
            }

            self._save_audit_log(stats, response.text if response else "")

            text = response.text if response else ""
            if not text:
                return AnalysisResult(
                    status=AnalysisStatus.ERROR, error="LLM returned empty response."
                )

            if text.strip().startswith("```"):
                text = re.sub(r"^```(json)?\s*", "", text.strip())
                text = re.sub(r"\s*```$", "", text)

            dense_data = json.loads(text)

            if "spatial_calibration" in dense_data:
                logger.info(
                    "🤔 AI Reasoning: %s...", dense_data["spatial_calibration"][:100]
                )

            rows = []
            cols = []

            self._process_side(dense_data, "left", rows)
            self._process_side(dense_data, "right", rows)
            self._process_side(dense_data, "top", cols)
            self._process_side(dense_data, "bottom", cols)

            return AnalysisResult(
                status=AnalysisStatus.SUCCESS,
                data={"llm_extracted_puzzle": {"rows": rows, "cols": cols}},
                metrics=stats,
            )

        except Exception as e:  # pylint: disable=broad-exception-caught
            logger.error("❌ LLM Error: %s", e)
            return AnalysisResult(status=AnalysisStatus.ERROR, error=str(e))

    def solve_from_clues(self, clues_data, puzzle_id: Optional[str] = None):
        """
        Step 2: Solves puzzle based on provided JSON clues (Text-only).
        """
        if not HAS_GENAI or not self.client:
            logger.error("❌ GenAI client not initialized.")
            return None

        logger.info("🔹 Sending extracted clues to LLM for solving...")

        try:
            with open(self.solve_prompt_path, "r", encoding="utf-8") as f:
                system_prompt = f.read()
        except FileNotFoundError:
            logger.warning("⚠️  Solve prompt file not found. Using default.")
            system_prompt = "You are an expert logic puzzle solver."

        # Format clues for the prompt
        clues_json_str = json.dumps(clues_data, indent=2)

        valid_shapes_str = ", ".join([f'"{e.value}"' for e in ShapeType])

        user_prompt = f"""Here are the extracted clues for a Shape Up puzzle in JSON format:
{clues_json_str}

Based ONLY on these clues, solve the puzzle.
Output the final 6x6 grid in JSON format.
The JSON must have a key "grid" which is a list of lists.

IMPORTANT: Please use the full shape names in the JSON output to match the system:
{valid_shapes_str}."""

        # Define strict schema for the solver output
        solve_schema = {
            "type": "OBJECT",
            "properties": {
                "grid": {
                    "type": "ARRAY",
                    "items": {
                        "type": "ARRAY",
                        "items": {
                            "type": "STRING",
                            "enum": [e.value for e in ShapeType],
                        },
                    },
                }
            },
            "required": ["grid"],
        }

        # Retry Logic with Exponential Backoff (Matches llmSolver.ts)
        max_retries = 3
        response = None
        start_time = time.time()

        for attempt in range(max_retries):
            try:
                response = self.client.models.generate_content(
                    model=AI_MODEL_NAME,
                    contents=[system_prompt, user_prompt],
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json",
                        response_schema=solve_schema,
                        thinking_config=types.ThinkingConfig(thinking_budget=16384),
                    ),
                )
                break
            except Exception as e:  # pylint: disable=broad-exception-caught
                if attempt == max_retries - 1:
                    logger.error("❌ Error in solve_from_clues after retries: %s", e)
                    return None
                logger.warning(
                    "⚠️  LLM solve request failed (attempt %d/%d). Retrying in %ds... Error: %s",
                    attempt + 1,
                    max_retries,
                    2**attempt,
                    e,
                )
                time.sleep(2**attempt)

        try:
            duration = time.time() - start_time

            usage = response.usage_metadata if response else None
            stats = {
                "timestamp": datetime.datetime.now().isoformat(),
                "action": "solve",
                "duration_sec": duration,
                "prompt_tokens": usage.prompt_token_count if usage else 0,
                "response_tokens": usage.candidates_token_count if usage else 0,
                "total_tokens": usage.total_token_count if usage else 0,
                "model": AI_MODEL_NAME,
                "puzzle_id": puzzle_id,
            }
            self._save_audit_log(stats, response.text if response else "")

            return {
                "response": response,
                "duration": duration,
            }

        except Exception as e:  # pylint: disable=broad-exception-caught
            logger.error("❌ Error in solve_from_clues: %s", e)
            return None

    def solve_direct(self, image_path: str):
        """
        Pathway B: Two-step LLM Solve (Extract + Solve).
        """
        if not HAS_GENAI or not self.client:
            logger.error("❌ GenAI client not initialized. Cannot run LLM-only solve.")
            return None

        # Step 1: Extract Clues
        logger.info("🔹 Step 1: Extracting clues from image for LLM solver...")
        extraction_result = self.extract(image_path)

        if extraction_result.status != AnalysisStatus.SUCCESS:
            logger.error("❌ Extraction failed during LLM-only solve.")
            return None

        if extraction_result.data is None:
            logger.error("❌ Extraction succeeded but returned no data.")
            return None

        clues_data = extraction_result.data.get("llm_extracted_puzzle", {})
        extraction_metrics = extraction_result.metrics

        # Step 2: Solve with LLM (Text only)
        solve_result = self.solve_from_clues(clues_data)

        if not solve_result:
            return None

        total_duration = (
            extraction_metrics["duration_sec"] if extraction_metrics else 0
        ) + solve_result["duration"]

        return {
            "response": solve_result["response"],
            "duration": total_duration,
            "extraction_metrics": extraction_metrics,
        }
