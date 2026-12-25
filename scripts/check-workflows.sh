#!/usr/bin/env bash
# Validate action.yml and the workflows before pushing them.
#
# Exists because of one specific failure: embedded Python inside a `run: |`
# block had lines at column zero, which ends a YAML block scalar, so the runner
# read `import json, sys` as a new top-level key. The error surfaced only on a
# runner, as "could not find expected ':'".
#
# Needs ruby (for YAML) and, if present, actionlint.
set -euo pipefail

cd "$(dirname "$0")/.."
status=0

echo '== YAML parses =='
for file in action.yml .pre-commit-hooks.yaml .github/workflows/*.yml; do
  if ruby -ryaml -e 'YAML.load_file(ARGV[0])' "$file" 2>/tmp/yamlerr; then
    printf '  ok    %s\n' "$file"
  else
    printf '  FAIL  %s\n    %s\n' "$file" "$(head -2 /tmp/yamlerr | tr '\n' ' ')"
    status=1
  fi
done

echo
echo '== action.yml has the keys a runner needs =='
missing=$(ruby -ryaml -e '
  doc = YAML.load_file("action.yml")
  needed = ["name", "description", "runs"]
  missing = needed.reject { |k| doc.key?(k) }
  missing << "runs.using" unless doc.dig("runs", "using")
  missing << "runs.steps" unless doc.dig("runs", "steps")
  puts missing.join(" ")
')
if [[ -z ${missing// /} ]]; then
  echo '  ok    name, description, runs.using, runs.steps'
else
  printf '  FAIL  missing: %s\n' "$missing"
  status=1
fi

echo
echo '== every composite step declares a shell =='
bad=$(ruby -ryaml -e '
  steps = YAML.load_file("action.yml").dig("runs", "steps") || []
  steps.each_with_index do |s, i|
    puts "step #{i} (#{s["name"] || "unnamed"})" if s.key?("run") && !s.key?("shell")
  end
')
if [[ -z $bad ]]; then
  echo '  ok'
else
  printf '  FAIL  %s\n' "$bad"
  status=1
fi

if command -v actionlint >/dev/null; then
  echo
  echo '== actionlint =='
  actionlint || status=1
fi

exit $status
