#!/usr/bin/env bash
# Compatibility alias: publish the v2 controller AND scientific runtime.
exec bash "$(dirname "$0")/../docker-build-push.sh" "$@"
