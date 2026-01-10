"""
Domain models and shared types for the Shape Up puzzle solver.
"""

from enum import Enum
from dataclasses import dataclass
from typing import Optional, Dict, Any, List


class ShapeType(str, Enum):
    """Enumeration of valid geometric shapes in the puzzle."""

    SQUARE = "square"
    CIRCLE = "circle"
    TRIANGLE = "triangle"
    DIAMOND = "diamond"
    BLANK = "blank"


class ArrowColor(str, Enum):
    """Enumeration of valid arrow colors."""

    BLACK = "black"
    WHITE = "white"


class ArrowDirection(str, Enum):
    """Enumeration of valid arrow directions."""

    UP = "up"
    DOWN = "down"
    LEFT = "left"
    RIGHT = "right"


class AnalysisStatus(str, Enum):
    """Enumeration of possible analysis outcomes."""

    SUCCESS = "success"
    ERROR = "error"


@dataclass
class AnalysisResult:
    """Standardized result object, mirroring AnalysisState in types.ts."""

    status: AnalysisStatus
    data: Optional[Dict[str, Any]] = None
    metrics: Optional[Dict[str, Any]] = None
    error: Optional[str] = None


@dataclass
class PuzzleGroundTruth:
    """Holds the verified truth for a puzzle (Clues + Solution)."""

    puzzle_id: str
    clues: Dict[str, Any]
    solution_grid: Optional[List[List[str]]] = None


@dataclass
class VisionMetrics:
    """Granular metrics for the clue extraction stage."""

    strict_accuracy: float  # 0.0 to 1.0 (Exact matches)
    soft_accuracy: float  # 0.0 to 1.0 (Exact + Drift matches)
    drift_count: int  # Number of clues with correct attributes but wrong index
    total_gt_clues: int
    hallucinations: int  # Clues found by LLM that don't exist in GT


@dataclass
class ReasoningMetrics:
    """Granular metrics for the puzzle solving stage."""

    row_col_score: int  # 0 to 12
    cell_accuracy: float  # 0.0 to 1.0
    is_valid_format: bool
