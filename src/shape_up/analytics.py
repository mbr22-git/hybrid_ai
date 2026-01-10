"""
Handles verification of extracted clues against ground truth data.
"""

import json
import logging
from pathlib import Path
from typing import Dict, Any, Optional

from shape_up.models import PuzzleGroundTruth, VisionMetrics, ReasoningMetrics

logger = logging.getLogger(__name__)


class Verifier:
    """Compares extracted puzzle data against a known ground truth."""

    @staticmethod
    def verify_accuracy(
        extracted_data: Dict[str, Any],
        ground_truth_path: str,
        puzzle_id: str = "puzzle_47",
    ) -> bool:
        """Verifies that the extracted data matches the ground truth."""
        logger.info("\n🔍 VERIFYING ACCURACY...")

        try:
            with open(ground_truth_path, "r", encoding="utf-8") as f:
                ground_truth_all = json.load(f)
                # Look up the specific puzzle ID, defaulting to empty if not found
                gt = ground_truth_all.get(puzzle_id, {})
        except Exception as e:  # pylint: disable=broad-exception-caught
            logger.error("❌ Verification Error: Could not load ground truth: %s", e)
            return False

        # Helper to hash a clue for comparison (ignoring order)
        def clue_to_set(clue_list):
            return set(
                (c["index"], c["dir"], c["color"], c["shape"]) for c in clue_list
            )

        all_match = True
        # The extracted data structure from LLM usually has "llm_extracted_puzzle" key
        # containing "rows" and "cols".

        # Handle case where extracted_data might be the inner dict or outer dict
        # Based on main.py usage: puzzle_data = result.data
        # result.data = {"llm_extracted_puzzle": ...}

        data_source = extracted_data.get("llm_extracted_puzzle", extracted_data)

        for side in ["rows", "cols"]:
            ex_list = data_source.get(side, [])
            gt_list = gt.get(side, [])

            ex_set = clue_to_set(ex_list)
            gt_set = clue_to_set(gt_list)

            missing = gt_set - ex_set
            hallucinated = ex_set - gt_set

            if not missing and not hallucinated:
                logger.info("✅ %s: Perfect Match.", side.upper())
            else:
                all_match = False
                if missing:
                    logger.warning("❌ %s MISSING: %s", side.upper(), missing)
                if hallucinated:
                    logger.warning("⚠️  %s EXTRA: %s", side.upper(), hallucinated)

        return all_match


class GroundTruthLoader:
    """Loads verified puzzle data (clues and solutions) from disk."""

    @staticmethod
    def get_id_from_filename(file_path: str) -> str:
        """Extracts the puzzle ID (e.g., 'puzzle_47') from a filename."""
        return Path(file_path).stem.lower()

    def __init__(self, clues_path: str, solutions_path: str):
        self.clues_path = Path(clues_path)
        self.solutions_path = Path(solutions_path)

    def load(self, puzzle_id: str) -> Optional[PuzzleGroundTruth]:
        """Loads clues and solution for a specific puzzle."""
        clues_data = self._load_json(self.clues_path)
        solutions_data = self._load_json(self.solutions_path)

        clues = clues_data.get(puzzle_id)
        if not clues:
            logger.warning("⚠️  Ground Truth clues not found for %s", puzzle_id)
            return None

        # Solutions might be partial or missing, which is okay
        solution_entry = solutions_data.get(puzzle_id, {})
        grid = solution_entry.get("grid")

        return PuzzleGroundTruth(puzzle_id=puzzle_id, clues=clues, solution_grid=grid)

    def _load_json(self, path: Path) -> Dict[str, Any]:
        if not path.exists():
            return {}
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:  # pylint: disable=broad-exception-caught
            logger.error("❌ Failed to load JSON from %s: %s", path, e)
            return {}


class VisionScorer:
    """Scores the accuracy of extracted clues against ground truth."""

    @staticmethod
    def score(
        extracted_data: Dict[str, Any], ground_truth: Dict[str, Any]
    ) -> VisionMetrics:
        """
        Compares extracted clues to ground truth.
        Prioritizes Exact Matches first, then looks for Drift Matches.
        """
        # Normalize input (handle wrapper if present)
        extracted = extracted_data.get("llm_extracted_puzzle", extracted_data)

        # Flatten clues for easier comparison
        # Format: {'side': 'rows', 'index': 1, 'data': {...}}
        gt_clues = []
        ex_clues = []

        for side in ["rows", "cols"]:
            for c in ground_truth.get(side, []):
                gt_clues.append({"side": side, **c})
            for c in extracted.get(side, []):
                ex_clues.append({"side": side, **c})

        total_gt = len(gt_clues)
        if total_gt == 0:
            return VisionMetrics(0, 0, 0, 0, len(ex_clues))

        # Track used indices to avoid double counting
        matched_gt_indices = set()
        matched_ex_indices = set()

        strict_matches = 0
        drift_matches = 0

        # Pass 1: Strict Matches (Index + Attributes)
        for i, gt in enumerate(gt_clues):
            for j, ex in enumerate(ex_clues):
                if j in matched_ex_indices:
                    continue

                # Check strict equality of critical fields
                if (
                    gt["side"] == ex["side"]
                    and gt["index"] == ex["index"]
                    and gt["shape"] == ex["shape"]
                    and gt["color"] == ex["color"]
                    and gt["dir"] == ex["dir"]
                ):

                    strict_matches += 1
                    matched_gt_indices.add(i)
                    matched_ex_indices.add(j)
                    break

        # Pass 2: Drift Matches (Attributes match, Index differs)
        for i, gt in enumerate(gt_clues):
            if i in matched_gt_indices:
                continue

            for j, ex in enumerate(ex_clues):
                if j in matched_ex_indices:
                    continue

                if (
                    gt["side"] == ex["side"]
                    and gt["shape"] == ex["shape"]
                    and gt["color"] == ex["color"]
                    and gt["dir"] == ex["dir"]
                ):

                    # It's a match, but the index is wrong (Drift)
                    drift_matches += 1
                    matched_gt_indices.add(i)
                    matched_ex_indices.add(j)
                    break

        hallucinations = len(ex_clues) - len(matched_ex_indices)

        return VisionMetrics(
            strict_accuracy=strict_matches / total_gt,
            soft_accuracy=(strict_matches + drift_matches) / total_gt,
            drift_count=drift_matches,
            total_gt_clues=total_gt,
            hallucinations=hallucinations,
        )


class GridScorer:
    """Scores the accuracy of a generated grid against the solution."""

    @staticmethod
    def score(generated_grid: Any, solution_grid: Any) -> ReasoningMetrics:
        """
        Compares a generated grid against the solution grid.
        Returns metrics on row/column matches and individual cell accuracy.
        """
        if not isinstance(generated_grid, list) or not isinstance(solution_grid, list):
            return ReasoningMetrics(0, 0.0, False)

        if len(generated_grid) != 6 or any(len(row) != 6 for row in generated_grid):
            return ReasoningMetrics(0, 0.0, False)

        correct_cells = 0
        correct_rows = 0
        correct_cols = 0

        # Check Rows and Cells
        for r in range(6):
            if generated_grid[r] == solution_grid[r]:
                correct_rows += 1
            for c in range(6):
                if generated_grid[r][c] == solution_grid[r][c]:
                    correct_cells += 1

        # Check Columns
        for c in range(6):
            gen_col = [generated_grid[r][c] for r in range(6)]
            sol_col = [solution_grid[r][c] for r in range(6)]
            if gen_col == sol_col:
                correct_cols += 1

        return ReasoningMetrics(
            row_col_score=correct_rows + correct_cols,
            cell_accuracy=correct_cells / 36.0,
            is_valid_format=True,
        )
