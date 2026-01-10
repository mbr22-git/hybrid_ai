"""
Handles the visualization of the puzzle grid.
"""

from shape_up.models import ShapeType


class Visualizer:
    """A simple utility class to display the puzzle grid in the console."""

    @staticmethod
    def display(grid_data):
        """Prints a 2D list representing the grid using iconic characters."""
        if not grid_data:
            print("No grid to display.")
            return

        # Map text to visual icons
        icons = {
            ShapeType.CIRCLE.value: "●",
            ShapeType.SQUARE.value: "■",
            ShapeType.TRIANGLE.value: "▲",
            ShapeType.DIAMOND.value: "◆",
            ShapeType.BLANK.value: "·",
        }

        print("\n" + "┌" + "─" * 18 + "┐")
        for row in grid_data:
            line = "  ".join([icons.get(cell, "?") for cell in row])
            print(f"│ {line} │")
        print("└" + "─" * 18 + "┘")
