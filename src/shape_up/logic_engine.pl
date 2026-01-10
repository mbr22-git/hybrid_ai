% ==============================================================================
% SHAPE UP SOLVER
% ==============================================================================
% References: Bratko, Ch 3 (Lists) and Ch 4 (Structures).

:- dynamic row_clue/4.
:- dynamic col_clue/4.
:- dynamic universe/1.

% ------------------------------------------------------------------------------
% PUZZLE DATA (From Puzzle_47.jpg)
% NOTE: These facts allow this file to be run standalone for testing.
% When running via the Python bridge, these facts are retracted and replaced
% with the data extracted from the image.
% ------------------------------------------------------------------------------
% row_clue(Index, Direction, Type, Shape).
row_clue(2, right, white, circle).
row_clue(3, right, black, circle).
row_clue(4, right, black, circle).
row_clue(3, left,  white, square).
row_clue(4, left,  white, triangle).
row_clue(5, left,  white, circle).
row_clue(6, left,  black, square).

% col_clue(Index, Direction, Type, Shape).
col_clue(2, down, black, diamond).
col_clue(4, down, black, triangle).
col_clue(5, down, black, diamond).
col_clue(2, up,   black, triangle).
col_clue(3, up,   black, diamond).
col_clue(4, up,   white, diamond).
col_clue(6, up,   black, diamond).


% ------------------------------------------------------------------------------
% 1. DOMAIN DEFINITION (The "Atoms")
% ------------------------------------------------------------------------------
symbol(circle). symbol(square). symbol(triangle). symbol(diamond). 
symbol(blank). symbol(blank).

% ------------------------------------------------------------------------------
% 2. LIST PROCESSING PRIMITIVES (Bratko Ch 3)
% ------------------------------------------------------------------------------

% Generates the 'Universe' of all valid row permutations.
% (setof generates a unique and ordered, permutation is build-in predicate)
get_universe(Universe) :-
    findall(S, symbol(S), Symbols),
    setof(Row, permutation(Symbols, Row), Universe).

% ------------------------------------------------------------------------------
% 3. LOGIC & RULES (Bratko Ch 4)
% ------------------------------------------------------------------------------

% Does a specific Line satisfy a specific Clue?
satisfies_clue(Line, Direction, Colour, Target) :-
    view_from_direction(Line, Direction, View),
    remove_blanks(View, ShapesOnly),
    check_colour_rule(Colour, ShapesOnly, Target).

% Pure recursive list filtering
remove_blanks([], []).
remove_blanks([blank|T], R) :- remove_blanks(T, R).
remove_blanks([H|T], [H|R]) :- H \= blank, remove_blanks(T, R).

% Symbolic rules for the arrows
check_colour_rule(black, [First|_], First).        % First shape matches
check_colour_rule(white, [_, Second|_], Second).   % Second shape matches

% Adjust list order based on arrow direction
view_from_direction(L, right, L).
view_from_direction(L, left,  R) :- reverse(L, R).
view_from_direction(L, down,  L).
view_from_direction(L, up,    R) :- reverse(L, R).

% ------------------------------------------------------------------------------
% 4. THE SIEVE (Pre-processing Constraints)
% ------------------------------------------------------------------------------

% pre_filter_domains(+Universe, +Type, +Index, -ResultDomain)
% Creates the initial domain for a specific Row or Column by filtering the Universe.
pre_filter_domains([], _, _, []).
pre_filter_domains([Line|Rest], Type, Index, [Line|FilteredRest]) :-
    match_all_clues(Line, Type, Index),
    pre_filter_domains(Rest, Type, Index, FilteredRest).
pre_filter_domains([_|Rest], Type, Index, FilteredRest) :-
    % If match fails, skip this line
    pre_filter_domains(Rest, Type, Index, FilteredRest).

% Checks if a Line satisfies ALL clues for a specific Index/Type
match_all_clues(Line, row, Index) :-
    findall(c(D,C,S), row_clue(Index,D,C,S), Clues),
    check_clue_list(Line, Clues).
match_all_clues(Line, col, Index) :-
    findall(c(D,C,S), col_clue(Index,D,C,S), Clues),
    check_clue_list(Line, Clues).

check_clue_list(_, []).
check_clue_list(Line, [c(Dir, Col, Shp)|Rest]) :-
    satisfies_clue(Line, Dir, Col, Shp),
    check_clue_list(Line, Rest).

% ------------------------------------------------------------------------------
% 5. THE SOLVER (Pure Recursion)
% ------------------------------------------------------------------------------

solve(Grid) :-
    % 1. Generate Universe
    get_universe(Universe),
    
    % 2. Build Initial Domains (The Sieve)
    % We construct lists of valid candidates for every Row and every Column
    build_all_domains(row, 1, 6, Universe, RowDomains),
    build_all_domains(col, 1, 6, Universe, ColDomains),
    
    % 3. Recursive Solving
    solve_recursive(RowDomains, ColDomains, Grid).

% Helper to build domains for indices 1..6
build_all_domains(_, I, Max, _, []) :- I > Max.
build_all_domains(Type, I, Max, Universe, [Domain|Rest]) :-
    I =< Max,
    pre_filter_domains(Universe, Type, I, Domain),
    Next is I + 1,
    build_all_domains(Type, Next, Max, Universe, Rest).

% --- The Core Engine ---

% Base Case: No more rows to place.
solve_recursive([], _, []).

% Recursive Step:
% Select a Row, Update Columns, Recurse.
solve_recursive([RowDom|RestRows], ColDoms, [Row|RestGrid]) :-
    
    % A. Generator: Pick a row from the valid domain
    member(Row, RowDom),
    
    % B. Tester: Update the column domains (Forward Checking)
    update_column_domains(Row, ColDoms, NextColDoms),
    
    % C. Recurse
    solve_recursive(RestRows, NextColDoms, RestGrid).

% update_column_domains(+Row, +CurrentColDoms, -NextColDoms)
% Purely recursive predicate to filter column domains.
% Takes the row we just placed [H|T] and the list of Column Domains.
% For each column, it keeps only the candidates that start with H.

update_column_domains([], [], []).
update_column_domains([H|T], [ColDom|RestColDoms], [NextDom|RestNext]) :-
    filter_col_domain(H, ColDom, NextDom),
    NextDom \= [],  % Pruning: Fail if a column becomes impossible
    update_column_domains(T, RestColDoms, RestNext).

% filter_col_domain(+Symbol, +Domain, -FilteredTails)
% Scans a list of lists. If a list starts with Symbol, keep its Tail.
filter_col_domain(_, [], []).
filter_col_domain(Sym, [[Sym|Tail]|Rest], [Tail|FilteredRest]) :-
    % Head matches Symbol -> Keep the Tail
    filter_col_domain(Sym, Rest, FilteredRest).
filter_col_domain(Sym, [[Other|_]|Rest], FilteredRest) :-
    % Head does not match -> Discard
    Sym \= Other,
    filter_col_domain(Sym, Rest, FilteredRest).