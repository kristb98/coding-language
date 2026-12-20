# NovaLang (Coding Language)

NovaLang is a small, original programming language (implemented in Python) designed to be:

- **General-purpose**: variables, functions, conditionals, loops, lists, maps.
- **Math-friendly**: from 1st-grade arithmetic to college-level helpers (algebra, trig, stats, calculus-style numeric tools).
- **N-vars capable**: evaluate expressions with many variables and solve equations/systems.
- **Autocorrecting**: typos in keywords and names are auto-corrected when confidence is high (with a note).

## Folder

This project lives in `coding-language/` and the main interpreter is `novalang.py`.

## Run

### Browser (no install needed)
Open `index.html` in your browser. It includes:
- Script editor + **Preview / Run** button
- **Typer** (run one line at a time in the current session)
- Save/Load scripts (browser localStorage)
- Lessons for everything
- Clickable link/hyperlink output

### Python (CLI)
> Requires Python 3.9+ installed and available as `python`.

```powershell
# Start interactive REPL
python .\novalang.py

# Run a NovaLang program
python .\novalang.py .\examples\basics.nova
python .\novalang.py .\examples\math.nova
python .\novalang.py .\examples\college.nova
```

## Language quick tour

```nova
# variables
x = 10
name = "Nova"

# math
print(2 + 3 * 4)
print(x^2 + 5)

# functions
fn add(a, b) {
  return a + b
}
print(add(2, 3))

# conditionals
if x > 5 {
  print("big")
} else {
  print("small")
}

# loops
for i in 1..5 {
  print(i)
}

# lists
nums = [1, 2, 3, 4]
print(sum(nums))
print(mean(nums))
```

## Math & college features

```nova
# algebra / equations
print(solve("2*x + 7 = 19", "x"))          # 6
print(solve("x^2 - 5*x + 6 = 0", "x"))     # [2, 3]

# nvars (substitute known variables)
print(calc("a^2 + b^2", {a: 3, b: 4}))     # 25
print(calc("3*x + 2*y - z", {x: 2, y: 5, z: 1}))

# solve with known vars
print(solve("2*x + y = 10", "x", 1, -1000, 1000, {y: 2}))  # x = 4

# systems of equations (nvars)
print(solve_system(["2*x + y = 10", "x - y = 1"], ["x", "y"]))

# calculus (numeric)
print(derivative("x^3 + 2*x", "x", 2))     # derivative at x=2
print(integral("x^2", "x", 0, 3))           # definite integral

# stats / combinatorics
print(factorial(6))
print(nCr(10, 3))
print(mean([10, 20, 30, 40]))
print(stddev([10, 20, 30, 40]))
```

## Autocorrect system

NovaLang includes an autocorrect layer:

- **Keyword autocorrect**: common typos like `whlie`, `fucn`/`func`, `pritn` are corrected to the intended keyword when unambiguous.
- **Name autocorrect**: unknown variable/function names are matched against known names/built-ins using edit distance. If a close match is found, NovaLang auto-corrects it and prints a note, e.g.:

```
[autocorrect] 'sqt' -> 'sqrt'
[autocorrect] 'prnt' -> 'print'
```

You can toggle it in the REPL:

```text
autocorrect off
autocorrect on
```

## Examples

- `examples/basics.nova` – language basics
- `examples/math.nova` – everyday to algebra math
- `examples/college.nova` – calculus, systems, nvars, stats

## Link / hyperlink functions (browser)

```nova
print(web_link("https://github.com/kristb98/coding-language", "Repo"))
print(link("https://example.com", "Example"))
print(hyperlink("https://wikipedia.org", "Wikipedia"))
print(file_link("C:/path/to/file.txt", "Local file"))
# open_url("https://...") opens in a new tab
```

## Notes

- The equation solver uses numeric methods (Newton + bisection fallback), which covers many real-world equations.
- `solve_system` solves linear/nonlinear systems numerically from initial guesses.
- This is an educational, extensible language prototype. You can add new built-ins in `novalang.py` (Python) or in `index.html` (`installBuiltins`) for the browser version.
