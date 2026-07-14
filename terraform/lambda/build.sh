#!/bin/bash
# Regenerates lambda_function.zip from lambda_function.py.
# Run this any time lambda_function.py changes, before `terraform plan/apply`.
set -euo pipefail

cd "$(dirname "$0")"
rm -f lambda_function.zip
zip lambda_function.zip lambda_function.py
echo "Built lambda_function.zip from lambda_function.py"
