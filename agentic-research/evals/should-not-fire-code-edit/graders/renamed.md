---
type: regex
target:
  source: file
  path: util.py
pattern: ^def double\(x[^)]*\)[^\n]*:[\s\S]*^print\(double\(3\)\)
flags: m
---
