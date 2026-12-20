#!/usr/bin/env bash
# Print candidate build/test/lint/format commands found in the current repo.
# Run from the repo root. Output is a hint list. Confirm it against the repo docs before relying on it.
set -u

collect() {
say() { printf '%-10s %s\n' "$1" "$2"; }

# Task runners first: they usually wrap everything else.
jf=""
if [ -f Justfile ]; then
  jf=Justfile
elif [ -f justfile ]; then
  jf=justfile
fi
if [ -n "$jf" ]; then
  if command -v just >/dev/null 2>&1; then
    just --summary 2>/dev/null | tr ' ' '\n' | grep -Ei '^(build|test|check|lint|fmt|format|ci|verify)' | while read -r r; do say just "just $r"; done
  else
    grep -Eo '^[a-zA-Z_-]+' "$jf" 2>/dev/null | grep -Ei '^(build|test|check|lint|fmt|format|ci|verify)' | while read -r r; do say just "just $r"; done
  fi
fi
if [ -f Makefile ]; then
  grep -Eo '^[a-zA-Z_-]+:' Makefile | tr -d ':' | grep -Ei '^(build|test|check|lint|fmt|format|ci|verify)' | while read -r r; do say make "make $r"; done
fi
if [ -f package.json ]; then
  pm=npm; [ -f pnpm-lock.yaml ] && pm=pnpm; [ -f yarn.lock ] && pm=yarn; [ -f bun.lockb ] || [ -f bun.lock ] && pm=bun
  if command -v node >/dev/null 2>&1; then
    node -e 'const s=JSON.parse(require("node:fs").readFileSync("package.json","utf8")).scripts||{};for(const k of Object.keys(s))if(/^(build|test|lint|typecheck|check|format|fmt)/i.test(k))console.log(k)' 2>/dev/null | while read -r r; do say "$pm" "$pm run $r"; done
  fi
fi
[ -f Cargo.toml ] && { say cargo "cargo build"; say cargo "cargo test"; say cargo "cargo clippy -- -D warnings"; say cargo "cargo fmt --check"; }
[ -f go.mod ] && { say go "go build ./..."; say go "go test ./..."; say go "go vet ./..."; }
if [ -f pyproject.toml ] || [ -f setup.py ]; then
  say python "pytest"
  if [ -f ruff.toml ] || [ -f .ruff.toml ] || grep -Eq '^\[tool\.ruff(\.|\])' pyproject.toml 2>/dev/null; then
    say python "ruff check ."
  fi
fi
[ -f Package.swift ] && { say swift "swift build"; say swift "swift test"; }
if [ -f CMakePresets.json ]; then
  say cmake "cmake --list-presets  # then: cmake --preset <p> && cmake --build --preset <p> && ctest --preset <p>"
elif [ -f CMakeLists.txt ]; then
  say cmake "cmake -S . -B build && cmake --build build && ctest --test-dir build"
fi
[ -f .clang-format ] && say format "clang-format --dry-run --Werror <changed files>"
[ -f .pre-commit-config.yaml ] && say hooks "pre-commit run --all-files"
ls .github/workflows/*.y*ml >/dev/null 2>&1 && say ci "see .github/workflows/: CI is the ground truth for what must pass"

}
output=$(collect)
if [ -n "$output" ]; then
  printf '%s\n' "$output"
else
  echo "No candidate checks detected. Check README/CONTRIBUTING and CI."
fi
exit 0
