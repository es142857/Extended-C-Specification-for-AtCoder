# Extended C++

`main.ecpp` is the only file normally edited. Running `b` performs:

1. If `copier.txt` is empty, read text from the Windows clipboard. Wait 0.1 seconds, then convert `copier.txt` to `in.txt`, `expected_out.txt`, and temporary per-case input/output files.
2. `preamble.ecpp` + `main.ecpp` -> `main.cpp`
3. `main.cpp` -> `a.out`
4. Run `a.out` independently for each testcase and write its output or failure marker to `out.txt`.
5. `judge.py` -> per-case verdicts and aggregate `[AC]`, `[WA]`, `[TLE]`, and `[RE]` counts.
6. on a full `[AC]`, `c` -> generate and copy temporary submission C++

## Commands

- `b`: translate, build, run, and judge; after `[AC]`, copy a submission that
  uses `#include<atcoder/all>` when ACL is required
- `push ["message"]` clones GitHub's `main` branch into a temporary directory
  and copies the following files from the WSL workspace.
  - `README-Extended-Cpp.md`
  - `.bashrc`
  - `judge.py`
  - `preamble.ecpp`
  - `vscode/extended-cpp.injection.json`
  - `.vscode/settings.json`
  - All `sh/*.sh` and `sh/*.py` files

  The command stages those files, removes previously tracked contest files
  (`main.ecpp`, `main.cpp`, `generator.py`, `copier.txt`, `in.txt`,
  `expected_out.txt`, and `out.txt`), and removes the previously tracked
  `__pycache__/`, `ac-library/`, and `sh/__pycache__/` directories from the
  Git checkout. The corresponding local workspace files are retained.
  `log.txt` is excluded from publishing. The temporary checkout is removed
  after success or failure. Git uses the WSL user configuration for commit
  identity.
- Local runs with `b` enforce a 2-second wall-clock limit per test case by
  default. A positive number in seconds, as in `b 3.0`, sets a custom limit.
- Submission code includes a wall-clock timer only if `-t` (2 seconds) or an
  explicit number of seconds was given to `b` or `c`. Both commands accept
  `-a` alongside the limit. `c` generates and copies the submission directly.
- `b -a`: run the same local test and, after `[AC]`, copy a self-contained
  submission with the minified ACL embedded when required
- `b translate`: generate the local `main.cpp` only. `b build` also
  compiles it, and `b term` runs the compiled program using terminal input.
- `a`: clear contest working files, then clear the terminal without a
  completion message
- `c`: generate and copy the submission using external ACL when required, then immediately
  delete `main_temporary.cpp`
- `c -a`: generate and copy a self-contained submission, embedding ACL when required
- `record`: enable command logging to `~/competitive/log.txt`
- `unrecord`: stop recording and delete the log file
- `log [hours]`: display commands since the most recent `record` by default.
  A fractional duration such as `log 2.5` displays the last 2.5 hours.

| Previous ECPP command | Current command |
| --- | --- |
| `init` | `a` |
| `bo` | `b` |
| `cp` | `c` |

Open a new WSL terminal or run `source ~/competitive/.bashrc` in an existing
Bash session to load the new names. Use the shell's standard `cp` to copy files.
The workflow script filenames listed under `push` are still used internally.

Common container aliases include `vec<T>` for `vector<T>`. ECPP uses hash
containers by default: `map<K,V>` and `set<T>` become `unordered_map<K,V>`
and `unordered_set<T>`. Use `stmap<K,V>` and `stset<T>` for the ordered STL
containers. The older `uomap` and `uoset` names remain available. This type
rewrite does not affect the functional `map(function, values)` form.

Use `del(a)` to release storage held by a container. For a variable of type
`S`, it calls `S().swap(a)`, leaving `a` in its default state and available
for reuse. The argument is evaluated once. This also works with ECPP's
bool matrix.

```cpp
a = vec(1000000, 0)
del(a)
```

Inside template type arguments, `{T, U}` abbreviates `pair<T,U>`, while three
or more types abbreviate `tuple<...>`. Nested type expressions are supported:

```cpp
a = vec<{int,ll,str}>(n) // vec<tuple<int,ll,str>>
b = vec<{int,ll}>(n)     // vec<pair<int,ll>>
```

`b` always removes `a.out` when it finishes, including failed builds and
runtime errors. `a` clears `copier.txt`, `in.txt`, `expected_out.txt`,
`out.txt`, `main.ecpp`, `main.cpp`, `main_temporary.cpp`, and `generator.py`.

At the start of `b`, text in the Windows clipboard is copied to `copier.txt`
only when `copier.txt` is empty. Existing file contents always take priority;
if both are empty or the clipboard has no text, the file stays empty.

### Testcase input and execution

The Tampermonkey `Ctrl+D` shortcut and All Copy button copy all sample inputs
first, followed by all sample outputs in the same order. Each block is separated
by a line containing only `-`. For two cases, `copier.txt` has this layout.

```text
1
2
-
3
4
-
3
-
7
```

The first half of the blocks contains the inputs, and the second half contains
their corresponding expected outputs. Each input can span multiple lines.
Python determines the testcase count automatically and writes the combined
input, prefixed with its testcase count, to `in.txt`. It writes the expected
output blocks to `expected_out.txt` with the existing `-` delimiters.

For local judging, Python saves each input and expected output in a temporary
directory and runs the compiled executable separately for each testcase.
Each execution receives a single-case input and has its own time limit.
A timeout or runtime error does not interrupt subsequent cases. The directory
is deleted when `b` finishes. Manually prepared combined `in.txt` files can
still be used when `copier.txt` is empty, although recovery after a failure
requires the remaining case boundaries to be identifiable.

`out.txt` retains the normal separator format. AC and WA cases contain the
program's actual output. TLE and RE cases contain their corresponding
failure marker.

```text
-
3
-
[RE]
-
7
-
```

Compilation or transpilation failures are reported as `[CE]` once for the
entire build. On CE, `out.txt` is overwritten with a single line containing
`[CE]`, without any `-` separators. Executed cases are counted in the order
AC, WA, TLE, RE.
Automatic submission copying occurs only when all cases receive AC.

### Command logging

Recording is disabled until `record` is run. The private local
`~/competitive/log.txt` records completed terminal commands with timestamps.
For `b`, the verdict summary follows the command, separated by a space.
The displayed timestamps use 24-hour `HH:MM:SS` format, with each component
zero-padded to two digits. Dates are retained internally for time filtering.

```text
08:15:32 a
08:16:45 b [AC] x 2, [WA] x 4, [TLE] x 1, [RE] x 1
08:17:20 b [CE]
09:32:11 c
```

Use `log` to display commands since the most recent `record`, or `log 2.5`
to display commands in the last 2.5 hours. Running `record` again starts a
new display session while preserving prior recorded entries for time filtering.
`unrecord` stops recording and deletes the log. The log is excluded from
GitHub publishing.

### Generated C++

`main.cpp` omits the source comments and retains `#line` mappings for local
compiler diagnostics. Temporary `main_temporary.cpp` starts with one comment
linking to the Extended C++ specification, followed directly by a commented
copy of the original `main.ecpp`, but contains no `#line` directives. It is written
only by `c`, either explicitly or after every local testcase receives `[AC]`,
and is deleted as soon as `c` finishes, including when `c` fails.
No generated-source banners or section-marker comments are added. The internal
extension implementations, member dispatchers, and adjacent ordinary C++ are
joined into compact lines. Preprocessor directives, source comments, and local
diagnostic mappings retain the line boundaries required by C++.
The output mode is known during transpilation, so the `LOCAL`/
`ONLINE_JUDGE` branches are folded completely: local output contains only the
test harness, submission output contains only `solve()`, and no generated file
contains `constexpr bool local`.
Submission generation removes runtime `assert(...)`, `debug(...)`, and
`debug_(...)` calls, including both debug function definitions. It defines
`NDEBUG` only when using the external ACL headers to disable their runtime
assertions. Compile-time
`static_assert` checks are preserved. Local builds retain runtime diagnostics.
Submission-only GCC optimization pragmas are emitted as two `_Pragma`
operators at the start of the compact template-code line; the remaining
`#include<bits/stdc++.h>` directive stays on its required separate line.
Generated C++ ends at its final non-whitespace character without a trailing
newline.

`preamble.ecpp` stores a complete expanded and minified `atcoder/all`
dependency tree in a raw block. The transpiler detects direct and indirect ACL
dependencies, including ECPP helpers such as `mint`, `fac`, and `Poly`.
Local `main.cpp` embeds ACL when required, so local compilation does not need
an ACL installation or an `ac-library` directory.

For submissions requiring ACL, normal generation (`b`/`c`) uses
`#include<atcoder/all>` and `#define NDEBUG`. The `-a` variants embed
the necessary ACL code in a self-contained submission and omit `NDEBUG`.
When ACL is unused, both local and submission generation omit ACL and
its dependent helper definitions. The submission also omits both
`#include<atcoder/all>` and `#define NDEBUG` in this case. Independent
ECPP structures such as `seg` can operate without ACL.

The embedded copy has no ACL include guards, comments, duplicate dependencies,
or redundant standard-library includes; GNU C++23 conditional branches are
already selected.

After translating the main program, submission generation analyzes references
to library functions, structures, type aliases, namespace members, and
dispatchers, retaining their transitive dependencies and removing
unreachable declarations from the generated library, including embedded ACL
definitions. The analysis is conservative: overloads sharing a name,
implicitly callable operators, and declarations with uncertain usage are
retained. Local generation keeps the ordinary ECPP library and its diagnostics,
except for unused ACL-related definitions.

Generated ordinary C++ is compacted lexically: whitespace remains only where
removing it would merge or change tokens. Long translator-only `__ecpp_*`
identifiers are rewritten to short reserved identifiers after translation;
user identifiers and public ACL/ECPP API names are never renamed.

The embedded ACL uses one outer `atcoder` namespace instead of reopening it
for every header. Its non-public `internal` namespace and collision-free local
variables, parameters, and private members are shortened as well. Public ACL
types, functions, methods, and data members retain their documented names.
The twelve public ACL modules are minified independently and then emitted as
one block. Shared aliases replace repeated implementation types (`long long`
with `ll`, `unsigned long long` with `ull`, and repeated STL template names
with short internal aliases); the expanded ACL body contains no remaining
spelled-out `long long` type. Module API names are not shortened.

ECPP shorthands formerly implemented as macros are expanded by the transpiler:
`min`, `max`, `kill`, `stf`, `elif`, `finish`, every `rep`/`range` variant,
`subset`, `seg`, `lseg`, and `all`. Loop bounds and steps, including the hidden
bound of `rep(count)`, are stored once before iteration. `stf(expression)` also
captures its callable after evaluating the expression once. `all(expression)`
wraps its containing function call in an immediate lambda, evaluates the range
expression once, and passes the saved range's `begin()` and `end()` iterators.
Every generated statement is mapped back to its physical `main.ecpp` line,
including statements expanded from semicolon-separated lines, chained
assignments, and walrus expressions, so compiler diagnostics use ECPP line
numbers.

## VS Code highlighting

The bare ECPP statement `exit` is highlighted with the same return-control
scope as `return` and transpiles to `return`. Function-call forms such as
`exit(0)` are not part of this shorthand.

`elif(condition)` uses the same keyword scope as `if` and expands to
`else if(condition)`. In a WSL workspace, the installed VS Code extension
uses the WSL copy of `vscode/extended-cpp.injection.json`. Reload the editor
window after changing the grammar.

The Extended C++ VS Code injection grammar is stored in
`vscode/extended-cpp.injection.json`. In addition to `let`, it recognizes
square-bracket vector literals before the base C++ grammar can
mistake them for lambda captures. This keeps highlighting synchronized after
expressions such as `values = [-1]`, while real lambdas such as
`f = [&](int x) { return x; }` continue to use C++ highlighting. List contents
use a small dedicated token grammar instead of recursively embedding the full
C++ grammar, so highlighting state cannot leak into subsequent lines.
Shorthand structured-binding loops such as `for([x, y] : pairs)` are also
recognized before the base C++ grammar can mistake the binding for a lambda.
They are recognized at an indented or unindented line start, after `;`, and
immediately inside a block after `{`.
Matching begins at the indentation itself, so the base grammar cannot win the
same-position match inside a `{ ... }` block and leak a false lambda state into
following lines. The next statement starts with a fresh highlighting state.

The grammar highlights ECPP type aliases and library types, including
`ll`, `ull`, `ld`, `str`, `mint`, `vec`, `pq`, `invpq`,
`seg`, `lseg`, `imos`, `wavelet`, and `LCA`, using the C++ type scope.
Standard container types are also recognized. Context-sensitive rules
distinguish type and constructor uses from ordinary variables and methods,
such as the left-hand `seg` in `seg = seg(n)` or the function `map(f,a)`.

The local workspace settings in `.vscode/settings.json` set the foreground
color for C++ type names, including ECPP aliases, to `#63c2ac` through
TextMate and semantic token color rules.

## Extension method syntax

Extensions live in `preamble.ecpp` so contest code stays short:

```cpp
template <typename S>
vec<S> vec<S>.reverse() {
    let result = self;
    reverse(all(result));
    return result;
}
```

They are called like regular member functions in `main.ecpp`:

```cpp
vector<int> a{1, 2, 3};
print(a.reverse());
```

The global `sum(values)` function returns `S` for a `vector<S>` and uses `S{}`
as the accumulator's initial zero value. This preserves the element type for
`int`, `ll`, `ld`, and other addable types; a literal `0` would instead force
`std::accumulate` to use an `int` accumulator:

```cpp
print(sum(map(th * th, iota(5)))) // 30
```

`cumsum(values)` builds a one-dimensional prefix sum. `sum(l, r)` returns the
sum over the half-open interval `[l, r)` in constant time:

```cpp
c = cumsum(vec{2, 3, 5, 7})
print(c.sum(1, 3)) // 8
```

`cumsum2(table)` is the rectangular two-dimensional form. Its
`sum(u, d, l, r)` returns the sum of rows `[u, d)` and columns `[l, r)`:

```cpp
c = cumsum2(vec{vec{1, 2, 3}, vec{4, 5, 6}})
print(c.sum(0, 2, 1, 3)) // 16
```

Both forms preserve the source element type, including `int` and `ll`, and
accept empty ranges. `cumsum2` asserts that all rows have the same length.

`imos(n)` and `imos2(n,m)` initialize zero-filled difference arrays of
length `n` and shape `n × m`, respectively. Both use `ll` by default.
An explicit element type can be supplied with `imos<S>(n)` or
`imos2<S>(n,m)`.

```cpp
a = imos(5)
a.add(1, 4, 3)
a.add(2, 5, -1)
print(a.get()) // 0 3 2 2 -1

b = imos2(2, 3)
b.add(0, 1, 2, 3, 4)
print(b.get()) // {{0,4,4},{0,4,4}}
```

`imos.add(l,r,x)` adds `x` to the half-open interval `[l,r)`.
`imos2.add(x1,y1,x2,y2,v)` adds `v` to the rectangle
`[x1,x2) × [y1,y2)`. Both use 0-based indices and take O(1) per update.
`get()` reconstructs the accumulated values in O(n) or O(nm), respectively.
It can be called repeatedly, including after additional updates.

`min(values)` and `max(values)` return the smallest and largest elements of a
nonempty vector while preserving its element type. Calls with
two or more ordinary arguments continue to use the normal value comparison:

```cpp
min(vec{5, 2, 9}) // 2
min(5, 2, 9)      // 2
```

Inside an extension, `self` is the receiving object. Add `const` after the
parameter list for read-only extensions. The generated C++ is ordinary
C++ and should not be edited directly.

The receiver-dot-method declaration syntax is detected automatically; no
marker keyword is required. Dispatch is type-aware. If two different types
have a method with the same name, the extension implementation is selected
only when its receiver type matches; otherwise the original C++ member
function is called unchanged.

For `map(x, vec<S>)`, `x` is used directly when it is callable with an `S`.
If that form is not valid (for example, an overloaded function name such as
`stoi`), Extended C++ automatically wraps it in a callable that receives each
element.

For a min-priority queue, both the standard spelling and the shortened
two-argument spelling below are accepted. The latter is repaired during
translation by closing the `vector` before `greater<>`:

```cpp
priority_queue<pair<ll,int>,vector<pair<ll,int>,greater<>>> q
// -> priority_queue<pair<ll,int>,vector<pair<ll,int>>,greater<>> q;
```

`priority_queue.front()` is also available as an alias of the native `top()`.

## Casts and input

ECPP uses standard C++ `cin` and `cout` for input and output.
It initializes the streams with `ios::sync_with_stdio(false)` and
`cin.tie(nullptr)`. All input functions and `print` use the standard
stream operators. Use `cout.flush()` when output must be visible before
the next input.

Ordinary double-quoted literals are automatically `str` values. For example,
`"abc"` is translated as `(str("abc"))`; an explicit `str("abc")` remains
valid without an extra conversion.
An expression such as `s=input()+"##"` reads one token as a string and
appends the suffix.

The casts `int(x)`, `str(x)`, `bool(x)`, and `ld(x)` are translated to the
corresponding C++ form `(type)(x)`. `ll(x)` additionally accepts `str`: it
uses `stoll(x)` for strings and an ordinary `ll` conversion for numeric
values. `input()` reads one whitespace-delimited value and converts it to the
requested type:

```cpp
int n = int(input());
str name = str(input());
bool enabled = bool(input());
ld value = ld(input());
ll large = ll("1234567890123");
```

As with Python, an implicitly typed assignment defaults a bare `input()` to
`str`, so `s = input()` is equivalent to `s = str(input())`.

`input(count)` immediately reads and returns `count` whitespace-delimited
values as a `vec<str>`. To read into an existing variable or a pre-sized
vector, use `inp(a)`, which reads through `cin >> a`:

```cpp
values = input(3)
numbers = map(int, values)
b = vec<int>(3)
inp(b)
```

Passing a temporary to `inp` reads into it and returns the populated value.
This works for types with a stream extraction operator. For example,
`vec{int,int}(n)` constructs a `vec<pair<int,int>>` with `n` elements:

```cpp
t = inp(vec{int,int}(n))
x = inp(int{})
```

When a `map` argument is a single identifier such as a function or callable
variable named `f`, it is shorthand for `f(th)`:

```cpp
twice = [](int x) { return x * 2; }
doubled = map(twice, iota(5))
// Equivalent to map(twice(th), iota(5)).
```

This also lets overloaded function names such as `stoi` be written directly
when they accept the vector's element type.

In the function position of `map`, `int` and `ll` use `stoi` and `stoll`
for string vectors. The direct forms `map(int, input(n))` and
`map(ll, input(n))` read numerical vectors using standard stream extraction
without intermediate strings.
`map(mint, input(n))` converts the input tokens to a `vec<mint>`. Use
`mint(input())` to read a single modular integer.

```cpp
numbers = map(int, input(n))       // vec<int>
large = map(ll, input(n))          // vec<ll>
modular = map(mint, input(n))
```

Inside a `map` expression, the reserved name `th` means the current element.
It provides an implicit-lambda shorthand:

```cpp
lis = iota(5)
doubled = map(th * 2, lis)
// {0, 2, 4, 6, 8}
```

This is equivalent to `map([](auto&& th) { return th * 2; }, lis)`. A `th`
written inside an explicit lambda remains that lambda's own name.

Nested implicit `map` and `filter` expressions number their current elements
by depth: the outer element is `th`, the next element is `th2`, then `th3`,
and so on. This lets an inner expression refer to every enclosing element:

```cpp
table = map(map(th * 10 + th2, iota(3)), iota(2))
// {{0, 1, 2}, {10, 11, 12}}
```

An explicit lambda does not consume a `th` depth; an implicit expression
inside its body starts again at `th`.

Lambda parameter types may be omitted. Every bare parameter receives its own
`auto`, regardless of the number of parameters:

```cpp
cmp = [](x, y) { return x.value < y.value; }
// [](auto x, auto y) { return x.value < y.value; }
```

Parameters that already have a type, such as `int x` or `auto&& x`, are left
unchanged.

Ordinary function definitions use the same shorthand. Each bare parameter is
given its own `auto`, while the declared return type is preserved:

```cpp
using S=ll
S op(a,b){max(a,b)}
// S op(auto a,auto b){return max(a,b);}
```

Typed and inferred parameters may be mixed, and `&x`, `&&x`, and default
arguments retain their declarator syntax.

At global scope, the return type may also be omitted. Such a definition is
treated as an `auto` function before parameter and return-expression inference:

```cpp
op(a,b){max(a,b)}
// auto op(auto a,auto b){return max(a,b);}
```

An empty lambda capture is always changed to reference capture, and the final
top-level expression may omit `return`:

```cpp
f = [](i) { left[i] + right[i] }
// [&](auto i) { return left[i] + right[i]; }

g = [](x) { count++; count + x }
// [&](auto x) { count++; return count + x; }
```

At the top level of the lambda body, only the last statement is considered.
A final mutation, assignment,
declaration, control statement, or explicit `return` remains a statement;
the transpiler only supplies its missing semicolon. Nonempty captures such as
`[=]` and `[value]` are preserved.
Generated `#line` directives between the final expression and the closing
brace are ignored when locating that expression, so multiline lambdas still
emit `return expression;` before the diagnostic mapping for the next line.

A value at the end of a braced `if` or `else` branch can also return early.
For an unbraced branch, write the expression without a semicolon to return
its value. An explicit semicolon discards the value, and mutations such as
`++` remain statements. A standalone `chmax(x, y)` updates `x` without
returning from the lambda, including at the end of a branch or of the whole
body. Use `return chmax(x, y)` to return the update result explicitly.

```cpp
cmp = [](a,b){
    if(a.f!=b.f)a.f<b.f
    a.s>b.s
}
```

A lambda assigned to a variable may call itself by that variable name. The
transpiler supplies the fixed-point argument internally, so both recursive and
outside calls use the ordinary argument list. A value at the end of a braced
`if` branch is an early implicit return, which also establishes the recursive
lambda's return type before the recursive call:

```cpp
fib=[](n){
    if(n<2){n}
    fib(n-1)+fib(n-2)
}
print(fib(10)) // 55
```

The explicit-self form remains supported as well:

```cpp
fact=[](self,n){if(n<2){1};n*self(self,n-1)}
print(fact(5)) // the outside call still omits `self`
```

When the first argument is not callable, `map(expression, values)` is
shorthand for a lambda that ignores the current element and evaluates
`expression` once per element. This constant-expression behavior applies to
expressions rather than a single identifier. A zero-argument lambda is called
in the same way:

```cpp
x = map(map(stoi, input(5)), iota(5))
// Reads five values five times; x is vector<vector<int>>.

y = map([] { return int(input()); }, iota(3))
// Equivalent to supplying an unused argument to the lambda.
```

A braced constant result is inferred as its natural tuple-like value. Two
elements produce a `pair`; three or more produce a `tuple`:

```cpp
points = iota(n).map({int(input()), int(input())})
// vector<pair<int, int>>
```

## Filtering vectors

`vector<S>.filter(f)` returns a new vector containing only the elements for
which `f(element)` is true. The original vector is not changed:

```cpp
values = iota(1, 7)
evens = values.filter([](ll x) { return x % 2 == 0; })
// {2, 4, 6}
```

The `th` implicit-lambda shorthand is also available in `filter` expressions:

```cpp
large = values.filter(th >= 4)
// {4, 5, 6}
```

## Indexing and lookup

For a `vec` or `str`, negative indices count from the end. `a[-1]` refers
to the last element and `a[-len(a)]` to the first. The same indices work
for assignments and nested subscripts. In local builds, an index outside the
valid range throws `std::out_of_range` with the original ECPP filename and
line number, for example `main.ecpp:3: sequence index out of range`.
Submission builds omit the bounds check and location reporting. Valid negative
indices use the same indexing behavior in both modes.

```cpp
a = vec{10, 20, 30}
a[-2] = 99
print(a[-1], a[-2])  // 30 99
```

`text.index(character)` and `values.index(value)` return the zero-based index
of the first matching element:

```cpp
text = str("banana")
text.index('a')          // 1
str("XACGT").index('G') // 3
vec{4, 7, 4}.index(4)   // 0
```

The vector element type must support equality comparison. Like Python's
`index`, lookup fails when no matching element exists.

## Vector slices

Python-style slicing returns a new vector without changing the source vector.
Start, stop, and step follow Python's half-open slice rules, including omitted
bounds, negative indices, and negative steps:

```cpp
values = vector<int>{0, 1, 2, 3, 4, 5}
values[1:4]    // {1, 2, 3}
values[::-1]   // {5, 4, 3, 2, 1, 0}
values[1::2]   // {1, 3, 5}
values[-4:-1] // {2, 3, 4}
```

Out-of-range bounds are clipped in the same way as Python. A zero step throws
`std::invalid_argument`.

## Sorting vectors

`sorted(a)` returns an ascending sorted copy of a vector, leaving `a`
unchanged:

```cpp
values = vector<int>{3, 1, 2}
ordered = sorted(values)  // {1, 2, 3}
// values is still {3, 1, 2}.
```

A comparator may be passed as the second argument. This also returns a copy
and leaves the input unchanged:

```cpp
ordered = sorted(values, [](x, y) { return x.value < y.value; })
```

`vector::sort()` sorts the receiving vector in place and returns `void`. A
comparator may be supplied as its argument:

```cpp
values.sort()
values.sort(greater<int>())
```

The former container shorthand `sort(values)` and `sort(values, comparator)`
is not supported. Native iterator forms such as `sort(a.begin(), a.end())` and
explicit `sort(all(a))` calls continue to work.

`reverse(values)` expands to `reverse(all(values))`, reversing the range in
place and evaluating the range expression once. The two-iterator form is
also available. `map(reverse, rows)` returns a new vector with each row
reversed. To replace the original rows, write `rows = map(reverse, rows)`.

Two-argument `lower_bound` and `upper_bound` calls also accept a vector
directly:

```cpp
left = lower_bound(values, target)
right = upper_bound(values, target)
```

They return the same iterators as `lower_bound(all(values), target)` and
`upper_bound(all(values), target)`. The ordinary iterator forms remain
unchanged.

The Python-style member forms return insertion indices instead of iterators:

```cpp
left = values.bisect_left(target)   // first position with value >= target
right = values.bisect_right(target) // first position with value > target
```

`argcmp` sorts coordinate pairs by polar angle, starting at the positive
x-axis and proceeding counterclockwise. It is a generic comparator object, so
its coordinate type is inferred when it is passed directly to `sort`:

```cpp
points = vec{pair{0, -1}, pair{-1, 0}, pair{1, 0}, pair{0, 1}}
points.sort(argcmp)
// {(1, 0), (0, 1), (-1, 0), (0, -1)}
```

The zero vector, whose polar angle is otherwise undefined, is placed before
all nonzero vectors. Integral coordinates are compared with `__int128`
products so `int` and `ll` inputs do not overflow during the cross-product
comparison.

## Disjoint-set unions

The ordinary `atcoder::dsu` remains available from ACL. `per_dsu` is a fully
persistent DSU with the ordinary `merge`, `same`, `leader`, `size`, and
`groups` operations:

```cpp
per_dsu uf(n)
uf.merge(0, 1)
t = uf.time()
uf.merge(1, 2)
uf.rollback(t) // restore version t
```

Version `0` is the initial state. Every `merge`, including a redundant one,
creates a new version and `time()` returns its number. `rollback(t)` selects
any existing version without deleting newer versions; subsequent merges form
a new branch while every old version remains selectable.

`wei_dsu<S>` stores additive potentials. `merge(u, v, w)` adds the constraint
`potential[v] - potential[u] == w`, so the reverse direction has weight
`-w`. `diff(u, v)` returns `{true, potential[v] - potential[u]}` when the two
vertices are connected, and `{false, S{}}` otherwise. It also provides
`same`, `leader`, `size`, and `groups`.

## Segment trees

`segtree_<S, op>` provides the ACL segment-tree interface without requiring
an identity function template argument. The `seg` constructor shorthand wraps `op` in a
concrete `S`-typed callable, so both typed and inferred function parameters
work when `S` and `op` are in scope:

```cpp
using S = int
S op(a, b) { max(a, b) }
seg = seg(values)
```

It supports construction from a size or vector, `set`, `get`, `prod`,
`all_prod`, `max_right`, and `min_left`. A size constructor initializes the
actual elements with `S{}`; an empty product also returns `S{}`. Padded tree
nodes are represented internally without injecting `S{}` into `op`.

`lazysegtree_<S, op, F, mapping, composition>` similarly omits both `e` and
`id`. `lseg` wraps all three operations in concrete `S`/`F`-typed
callables, including when their parameters omit `auto`. It supports the
same queries plus point and range `apply`. Pending actions are stored as
optional values, so `F` does not need a distinguished identity value.
`composition(f, g)` follows ACL order: apply `g` first, then `f`.

```cpp
using S = ll
using F = ll
op(a, b) { max(a, b) }
mapping(f, x) { f + x }
composition(f, g) { f + g }
---
lseg = lseg(n)
lseg.apply(0, n, 2ll)
```

Both constructor shorthands allow variables with the same names,
as in `seg = seg(n)` and `lseg = lseg(n)`.

## Fenwick trees

`fen<T>` expands to `atcoder::fenwick_tree<T>`. Use `add(i, delta)` for
a point update and `sum(l, r)` for the half-open interval `[l, r)`.

```cpp
f = fen<ll>(5)
f.add(2, 7)
print(f.sum(0, 3))  // 7
```

## Graph algorithms

The graph helpers accept adjacency lists directly:

```cpp
vector<int> d1 = bfs(unweighted, vec{0, 2});
auto d2 = dij(weighted, vec{0, 2});
auto weight = MST(weighted_for_mst);
LCA ancestor(tree, 0);
int p = ancestor.lca(a, b);
auto path_length = ancestor.dis(a, b);

```

`bfs(G, sources)` takes `vec<vec<int>>` and returns a `vec<int>` of
minimum distances from any source, with `-1` for unreachable vertices.
`dij(G, sources)` takes `vec<vec<{int,S}>>` with edges
`{destination, weight}` and nonnegative weights. It returns a `vec<S>` of
minimum distances from any source, with `numeric_limits<S>::max()` for
unreachable vertices.

Both accept a `vec<int>` of source vertices. A scalar source `s` is
automatically converted to `vec{s}` by the transpiler, so `bfs(G,s)`
and `dij(G,s)` remain valid. Omitting the source uses `vec{0}`.
Duplicate sources are allowed, and an empty source vector leaves every
vertex unreachable.
`MST(G)` takes `vec<vec<{S,int}>>` with edges `{weight, destination}` and
returns `numeric_limits<S>::max()` if the graph is disconnected.

`LCA(tree, root=0)` accepts an unweighted tree or a weighted tree with the
same edge format as `dij`. `lca(u,v)` returns the common ancestor
relative to the chosen root. `dis(u,v)` returns the number of edges on an
unweighted path or the sum of weights on a weighted path. Narrow integral
weights are accumulated in `ll`. Both queries take O(log n).

`[u,v,length] = diam(tree)` gives the endpoints and length of a diameter
in O(n). An unweighted tree returns `tuple<int,int,int>`, with the length
measured in edges. A weighted tree uses the same edge format as `LCA` and
returns `tuple<int,int,S>`, with the length measured by the sum of weights.
Negative weights are supported. For trees with at least two vertices, the
endpoints are distinct. A single vertex gives `(0,0,0)` and an empty tree
gives `(-1,-1,0)`.

`eutour(tree, root=0)` accepts an unweighted tree and returns a
`vector<pair<int,int>>` indexed by vertex. Each pair is `{in,out}` in
0-based DFS entry order. The subtree, including the vertex itself, occupies
the half-open interval `[in,out)` and contains `out-in` vertices.

Graph types whose native API exposes `add_edge(...)` use the shorter
`add(...)` spelling in ECPP. This includes ACL flow, min-cost-flow, and SCC
graphs; arguments and return values are forwarded unchanged.

## Sequence mutation aliases

Vectors and deques provide short mutation methods that forward to their C++
counterparts:

```cpp
values.append(x)       // vector::emplace_back(x)
last = values.pop()    // move back(), pop_back(), then return last
item = values.pop(i)   // remove and return the single element at i
queue.appendleft(x)    // deque::push_front(x)
first = queue.popleft() // remove and return the front element
queue.append(x)        // deque::push_back(x)
last = queue.pop()      // remove and return the back element
```

`vector::pop()` removes and returns the last element. `vector::pop(i)` accepts
negative indices counted from the end, so `pop(-1)` also removes the last
element. `queue::pop()` returns the front element, and `stack::pop()` and
`priority_queue::pop()` return the top element. Invalid indices and popping
from an empty container throw `std::out_of_range`.

`vector::append` also accepts multiple constructor arguments, so
`pairs.append(a, b)` directly uses `pairs.emplace_back(a, b)`.

Member operations also accept a parenthesized conditional receiver directly
after a control header, for example `if(ok)(pick?a:b).append(value)`.

`count(values, value)` accepts a container directly and is translated to the
equivalent range algorithm. Native three-argument iterator calls remain
unchanged.

Both ordered and unordered sets provide Python-style removal:

```cpp
items = stset<str>{"a", "b"}
items.remove("a")
fast = set<str>{"x", "y"}
fast.remove("x")
```

`pq<T>` is a min-heap and `invpq<T>` is a max-heap. For both aliases,
`add(value)` inserts a value, while `pop()` returns the value that was at
`top()` and removes it from the queue:

```cpp
low = pq<int>()
low.add(3); low.add(1)
print(low.pop()) // 1; the queue now contains only 3

high = invpq<int>()
high.add(3); high.add(1)
print(high.pop()) // 3; the queue now contains only 1
```

A heap variable may be rebound between the two heap kinds. The transpiler
versions its C++ storage internally, so subsequent uses keep the ECPP name:

```cpp
h = pq<ll>()
// use h as a min-heap
h = invpq<ll>()
// h is now a fresh max-heap
```

This also requires a nonempty queue, like native `priority_queue::top()` and
`priority_queue::pop()`.

An expression used directly as a `while` condition is checked for an
`empty()` member. Containers therefore use nonemptiness automatically, while
ordinary boolean, numeric, stream, and comparison conditions keep their C++
meaning:

```cpp
while(values) values.pop() // while (!values.empty())
while(queue) print(queue.pop())
while(i < n) i++          // unchanged meaning
```

For a container of aggregate elements, a braced element is converted to the
container's `value_type` before dispatch:

```cpp
pairs = vec<pair<int, int>>()
pairs.append({1, 2})   // pairs.push_back(pair<int, int>{1, 2})

heap = pq<tuple<int, int, ll>>()
heap.add({1, 2, 3})    // heap.push(tuple<int, int, ll>{1, 2, 3})
```

`append` also converts an already inferred aggregate to the destination
element type, such as `pair<int, int>` into `pair<int, mint>` when its members
are convertible.

## Concatenating vectors

Adding two vectors with the same element type returns a new vector containing
the left vector followed by the right vector, like Python list addition. The
input vectors are not changed:

```cpp
left = vector<int>{1, 2}
right = vector<int>{3, 4}
joined = left + right
// {1, 2, 3, 4}
```

## Zipping vectors

`zip(a, b)` pairs elements at the same index and returns a
`vector<pair<S, T>>`. The vectors must have the same length:

```cpp
numbers = vector<int>{1, 2}
names = vector<str>{"one", "two"}
pairs = zip(numbers, names)
// {{1, "one"}, {2, "two"}}
```

Different element types are supported. A length mismatch fails an assertion.

## Remainder and exponentiation

For built-in numeric types, `a % b` follows Python's sign rule: a nonzero
remainder has the sign of `b`. A zero divisor raises `std::domain_error`.

`a ** b` is right-associative and has Python's precedence relative to unary
signs. Two integer operands produce an integer result in their common type and
a negative exponent raises `std::invalid_argument`. If either operand is
floating point, the operation uses `std::pow`.

```cpp
print(-5 % 3, 5 % -3)  // 1 -1
print(2**3**2, -2**2)  // 512 -4
print(2.0**-3)         // 0.125
```

## Chained comparisons

Write `lo <= x < hi` or `a > b >= c > d` to compare adjacent operands.
The operators `<`, `<=`, `>`, `>=`, `==`, and `!=` can be mixed.
Operands are evaluated once from left to right, and the chain stops at
the first false comparison.

`popcnt(x)` expands to `__builtin_popcount(x)`, which counts the set bits
after converting `x` to `unsigned int`.

## Cartesian products

Multiplying two vectors returns their Cartesian product as a
`vector<pair<S, T>>`. The left vector determines the outer order:

```cpp
left = vector<int>{1, 2}
right = vector<str>{"a", "b"}
product = left * right
// {{1, "a"}, {1, "b"}, {2, "a"}, {2, "b"}}
```

Either input may have a different element type. If either vector is empty,
the result is empty.

`vec<S> ** k` repeats the Cartesian product `k` times and returns a
`vec<vec<S>>` in input order, with repetition allowed. For example,
`vec{1,2} ** 2` returns `{{1,1},{1,2},{2,1},{2,2}}`. A zero exponent
returns one empty row. An empty input with a positive exponent returns no
rows. A negative exponent raises `std::invalid_argument`.

For a `pair`, `.f` and `.s` are aliases of `.first` and `.second`. They may be
read from or assigned to:

```cpp
p = pair<int, str>{1, "a"}
print(p.f, p.s)  // 1 a
p.s = "b"
```

A two-element braced expression is inferred as a `pair`, including in an
assignment or function argument. Explicit typed initializers and statement
blocks are left unchanged:

```cpp
p = {a, b}                 // p = pair{a, b};
v = vec(3, {inf, inf})     // v = vector(3, pair{inf, inf});
chmin(p, {x, y})           // chmin(p, pair{x, y});
```

## Boolean matrices

An inferred two-dimensional boolean vector uses a contiguous byte-addressable
`bool` matrix instead of `std::vector<bool>`:

```cpp
a = vec(height, vec(width, false))
a[i][j] = true
```

This keeps `a[i][j]`, `len(a)`, `len(a[i])`, row iteration, deep copies, and
`at()` available while avoiding the bit-proxy cost of `vector<bool>` in hot
nested loops. Each element occupies one byte. Write an explicit
`vec<vec<bool>>` when packed-bit storage is more important than access speed.

## Vector mapping and `iota`

Use `map` to transform each element of a vector:

```cpp
squares = map(th*th, iota(5))  // {0, 1, 4, 9, 16}
```

`iota` has the same argument forms and half-open interval behavior as Python's
`range`:

```cpp
iota(5)          // {0, 1, 2, 3, 4}
iota(2, 7)       // {2, 3, 4, 5, 6}
iota(7, 2, -2)   // {7, 5, 3}
iota(2, 7, -1)   // {}
```

The step defaults to `1`; positive and negative steps are supported. A zero
step throws `invalid_argument`, corresponding to Python `range`'s zero-step
error. Every overload returns `vector<int>`.

## Sequence queries

`LIS(a)` returns the length of the longest strictly increasing subsequence.
It uses only `operator<` to compare elements, returns zero for an empty
vector, and runs in O(n log n).

`cmp(a)` performs coordinate compression and returns a pair containing the
compressed `vec<int>` and an `unordered_map` from original values to their
0-based ranks in ascending order. Equal elements receive the same rank.

```cpp
[a, m] = cmp(vec{50, 10, 50, 30})
print(a)     // 2 0 2 1
print(m[30]) // 1
```

Construction takes O(n log n) expected time, and map lookup takes O(1)
expected time. Keys must be ordered and hashable. Pair and tuple keys are
also supported when their elements are hashable.

`wavelet(a)` constructs a Wavelet Matrix over a vector of ordered values.
Queries use 0-based half-open intervals `[l,r)`.

```cpp
w = wavelet(vec{5,1,3,3,8})
print(w.kth(1,4,1), w.less(1,4,3)) // 3 3
```

`kth(l,r,k)` returns the element at 0-based rank `k` in ascending order,
counting duplicates. `less(l,r,x)` counts values **less than or equal to**
`x` and returns zero for an empty interval.

`wavelet<18>(a)` selects a depth of 18. The default chooses the minimum
depth after coordinate compression. An explicit depth that cannot hold all
distinct compressed ranks throws `std::invalid_argument`. Negative values
and duplicates are supported.

## Inferred variables

A short aggregate declaration uses comma-separated fields inside braces:

```cpp
using Person = {str name, int age, int id}
// struct Person { str name; int age; int id; };

person = Person{"Alice", 20, 1}
```

Template field types may contain their own commas, such as
`pair<int, int> position`. A field written without a type inherits the
previous field's type. For example, `using E={int u,v,a,ll b}` gives
`u`, `v`, and `a` type `int` and `b` type `ll`.

The walrus operator `name := expression` assigns the expression to `name` and
leaves `name` as the value of that parenthesized expression. A new name is
inferred like `let`, remains available in the current scope, and nested walrus
expressions are evaluated from the inside out:

```cpp
b = sorted(vec{0} + (a := map(stoi, input(n := int(input())))))
// n is the input count, a is the input vector, and b is its sorted copy
// with a leading zero. All three names remain available afterward.
```

A newly declared walrus name also applies the normal bare-input inference, so
`len(s := input())` declares `s` as `str`. The input operation remains at the
walrus expression's evaluation point; for example, a walrus inside `rep(...)`
reads a new value on every iteration instead of being hoisted before the loop.

As in Python, parentheses determine which operations belong to the assigned
expression. In particular, `map(stoi, input(n))` above reads and converts the
newly assigned number of values.

An assignable expression may also be used on the left. Existing variables,
members, and indexed elements are updated in place, and the assignment itself
remains the value of the expression:

```cpp
res += score.sum(0, (a[i][j] := values.bisect_left(a[i][j])))
```

`let` is translated to `auto` only when it forms a variable declaration:

```cpp
let n = int(input());       // auto n = (int)(input());
let total = sum(values);    // auto total = ...;
for (let value : values) {} // for (auto value : values) {}
for (value : values) {}     // `let` may be omitted
for (let[value, index] : pairs) {} // whitespace after let is optional
for ([value, index] : pairs) {}    // `let` may also be omitted
let x, y, z = int(input()), int(input()), int(input());
// auto [x, y, z] = std::tuple{...};
```

For an omitted range binding, the range expression is first bound to one
internal reference and is therefore evaluated exactly once:

```cpp
for (value : make_values()) {}
// for (auto&& __ecpp_range1 = (make_values());
//      auto value : __ecpp_range1) {}
```

This also applies to omitted structured bindings. The element declaration
remains `auto`, preserving the previous per-element copy semantics.

Multiple variables use a structured binding, so their inferred types may
differ from one another.

At the beginning of a line, `let` may be omitted when the assigned name has
not been declared in the current scope:

```cpp
value = int(input())             // let value = ...
value = value + 1                // assignment; value already exists
[left, right] = make_pair(1, 2)  // let [left, right] = ...
[a, b] = map(stoi, input(2))      // binds elements [0] and [1]
```

Prefixing a new name with `&` infers a reference declaration. The reference
continues to refer to the original element rather than making a copy:

```cpp
&value = table[key]               // auto& value = table[key];
value++                           // updates table[key]
```

Square brackets form a `vec` value when every variable referenced by its
elements was already declared. This is distinct from a bracketed binding on
the left side of an assignment:

```cpp
n = int(input())
a = [1, n]                       // auto a = vec{1, n};
f = 0
print(1 + [1, n][f])             // 2
[x, y, z] = map(stoi, input(3))   // bracketed binding, not a vec value
```

The same rule applies to calculated elements such as `[n + 1, 2 * n]`.
An undeclared name in an element leaves the brackets unchanged rather than
guessing whether the expression is a list or a binding.

Chained assignments introduce undeclared names from right to left:

```cpp
res = st = vec(n + 1, 0)
// auto st = vec(n + 1, 0);
// auto res = st;
```

Consequently, vectors and other value types are copied normally: changing
`res` afterward does not change `st`. Names that were already declared remain
ordinary assignments rather than being redeclared.

A following comma expression remains outside the chained assignment, matching
C++ operator precedence:

```cpp
r = c = n, flags[0] = 0
// auto c = n; auto r = c; flags[0] = 0;
```

For a bracketed list, every name must be new in the current scope. Explicit
C++ declarations, `let` declarations, structured bindings, function or lambda
parameters, and loop variables are tracked as existing names. Tuple-like
values use normal C++ structured binding; indexable values such as `vec` are
unpacked by index after evaluating the right-hand side once.

Bracket assignment also unpacks into existing lvalues. It may follow a loop
macro directly, and the right-hand side is still evaluated only once:

```cpp
x = y = vector(n, 0ll)
rep(i, n)[x[i], y[i]] = map(stoi, input(2))
```

Indexable values use `[0]`, `[1]`, and so on; `pair` and `tuple` values use
`std::get`. This form is assignment, so it does not declare new names.

Function calls such as `let(x)`, and occurrences inside comments or strings,
are not rewritten.

## Repeat loops

`rep(i, stop)`, `rep(i, start, stop)`, and `rep(i, start, stop, step)`
visit the same integer indices as `iota` with the same arguments. The end
is exclusive, a negative step iterates backwards, and a zero step is an error.
Use `rep(count)` when the index is unused. Each shorthand loop has its own
hidden index, including when nested.

```cpp
rep(i, 5, 0, -2) print(i)  // 5, 3, 1
rep(2) rep(3) print("six times")
```

Each argument is evaluated exactly once before the first iteration. `rep`
generates a C++ `for` loop without allocating a vector. Calling `iota`
directly still returns a `vec<int>`. `subset(i, mask)` still enumerates
submasks, including zero.

## Automatic semicolons

Statements in `main.ecpp` receive a semicolon at the newline, so semicolons can
normally be omitted:

```cpp
let value = int(input())
print(value)
```

End a physical line with `\\` to continue it without inserting a semicolon.
Continuation happens before declaration and semicolon inference, and blank
lines are retained internally so diagnostics after it keep their source line
numbers. The backslash itself is removed:

```cpp
print(1, 2, \
    3)
```

Existing semicolons remain valid. Blank lines, comments, preprocessor lines,
braces, labels, and control-statement headers do not receive extra semicolons.
The last statement immediately before a block's `}` is terminated even when
it shares the same line, so `if (ok) { work(); break}` is valid.
Braced initializers and `struct`, `class`, `union`, and `enum` definitions
receive their required terminators automatically. The final expression of a
non-void function also receives an implicit `return`, matching the existing
lambda shorthand:

```cpp
using S=pair<int,int>
S add(S a,S b){{a.f+b.f,a.s+b.s}}
// using S=pair<int,int>;
// S add(S a,S b){return {a.first+b.first,a.second+b.second};}
```

Multiple top-level statements may share a line; they are separated before
implicit declarations are inferred:

```cpp
res = st = vec(n + 1, 0); cur = n
```

Assignments can also share a line inside a block, as in
`rep(2){x=3;y=4;print(x+y)}`. A bracket assignment into existing variables
can end just before the closing brace. C++ raw strings preserve their text
through translation, including embedded quotes, newlines, and tokens such as
`#line`.

## Implicit `solve`

If `main.ecpp` does not define `void solve() { ... }`, the whole file is
treated as the body of `solve` automatically:

```cpp
let value = int(input())
print(value)
```

Comments and strings containing the text `void solve()` do not disable this
wrapping behavior.

A standalone `---` line keeps declarations above it at global scope and
treats everything below it as the body of `solve`:

```cpp
struct State { int value; };
int twice(int x) { return x * 2; }
---
n = int(input())
print(twice(n))
```

The preamble provides a lazy factorial table through `fac`, configured as
`Fac(1.2e7)` for `mint`. Use `fac.f(n)` for `n!` and `fac.c(n,r)` for the
binomial coefficient. The first combination query builds a private inverse
factorial cache, which grows as needed. A cache extension computes one
modular inverse. Once the requested range is cached, `fac.c(n,r)` uses two
multiplications and takes O(1). A call to `fac.f(n)` alone only grows the
factorial table.

```cpp
print(fac.f(n), fac.c(n, r))
```

At global scope, an assignment whose right side is a recognized type is an
inferred type alias. A walrus prefix before a function definition provides
the same shorthand:

```cpp
S=ll
(T:=ll) op(a,b){max(a,b)}
U=ll;combine(a,b){a+b}
// using S=ll;
// using T=ll; auto op(auto a,auto b){return max(a,b);}
// using U=ll; auto combine(auto a,auto b){return a+b;}
---
```

Ordinary value expressions are not aliases, and this inference is not applied
inside `solve`.

A global braced list of known types can define several aliases at once.
`S=F={mint,mint}` defines both `S` and `F` as `pair<mint,mint>`.
A list of three or more types defines a tuple.

Only one separator is allowed, and it cannot be combined with an explicit
`void solve()` definition. The VS Code grammar highlights the separator in
red so the global/body boundary remains visible.
