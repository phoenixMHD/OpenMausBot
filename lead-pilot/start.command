#!/bin/zsh
set -eu
cd -- "${0:A:h}/.."
exec node lead-pilot/start.mjs
