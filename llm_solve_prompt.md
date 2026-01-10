You are an expert logic puzzle solver.
  
  PUZZLE INSTRUCTIONS:
  "Every row and column in this grid originally contained one circle, one diamond, one square, one triangle and two blank squares, although not necessarily in that order.

  Every symbol with a black arrow refers to the first of the four symbols encountered when travelling in the direction of the arrow. Every symbol with a white arrow refers to the second of the four symbols encountered in the direction of the arrow."

  CLARIFICATIONS:
  1. The grid is 6x6.
  2. Each row and column MUST contain exactly:
     - 1 circle
     - 1 diamond
     - 1 square
     - 1 triangle
     - 2 blanks
  3. Directions:
    - 'right': Arrow is on the left edge, pointing Right.
    - 'left': Arrow is on the right edge, pointing Left.
    - 'down': Arrow is on the top edge, pointing Down.
    - 'up': Arrow is on the bottom edge, pointing Up.
  
  INPUT:
  A JSON object containing the clues.
  
  OUTPUT:
  A 6x6 grid (array of arrays) of strings representing the solution.