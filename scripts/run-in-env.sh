#!/usr/bin/env bash
set -euo pipefail

# Run a build command inside the prebuilt Docker build environment (with identical host
# UID:GID and identical /workdir, /tmp, and GITHUB_WORKSPACE paths), or directly on host
# when USE_DOCKER != true.
#
# Usage:
#   run-in-env.sh "<bash command string>"

CMD="${1:?Usage: run-in-env.sh <command>}"
WORKDIR="${RUN_WORKDIR:-${ZWRT_DIR:-/workdir/zwrt}}"

if [ "${USE_DOCKER:-false}" = "true" ]; then
  : "${BUILD_IMAGE:?Missing BUILD_IMAGE}"
  mkdir -p /workdir/.home
  DOCKER_ARGS=(
    --rm
    --user "$(id -u):$(id -g)"
    -v /etc/passwd:/etc/passwd:ro
    -v /etc/group:/etc/group:ro
    -v /workdir:/workdir
    -v /tmp:/tmp
    -w "$WORKDIR"
    -e HOME=/workdir/.home
    -e LANG=C.UTF-8
    -e LC_ALL=C.UTF-8
    -e TZ=UTC
    -e ZWRT_DIR="${ZWRT_DIR:-/workdir/zwrt}"
    -e CCACHE_COMPILERCHECK="${CCACHE_COMPILERCHECK:-content}"
    -e CCACHE_BASEDIR="${CCACHE_BASEDIR:-/workdir/zwrt}"
  )
  # Only pass optional ccache vars when non-empty. Critically, ccache treats ANY
  # set boolean env var (even CCACHE_DISABLE="") as true.
  [ -n "${CCACHE_SLOPPINESS:-}" ] && DOCKER_ARGS+=(-e "CCACHE_SLOPPINESS=${CCACHE_SLOPPINESS}")
  [ -n "${CCACHE_MAXSIZE:-}" ] && DOCKER_ARGS+=(-e "CCACHE_MAXSIZE=${CCACHE_MAXSIZE}")
  [ -n "${SR1010_UBOOT_BIN:-}" ] && DOCKER_ARGS+=(-e "SR1010_UBOOT_BIN=${SR1010_UBOOT_BIN}")
  [ -n "${SR1010_HEADER_BIN:-}" ] && DOCKER_ARGS+=(-e "SR1010_HEADER_BIN=${SR1010_HEADER_BIN}")
  if [ "${CCACHE_DISABLE:-}" = "1" ] || [ "${CCACHE_DISABLE:-}" = "true" ]; then
    DOCKER_ARGS+=(-e CCACHE_DISABLE=1)
  fi
  if [ -n "${GITHUB_WORKSPACE:-}" ] && [ -d "${GITHUB_WORKSPACE}" ]; then
    DOCKER_ARGS+=(-v "${GITHUB_WORKSPACE}:${GITHUB_WORKSPACE}" -e "GITHUB_WORKSPACE=${GITHUB_WORKSPACE}")
  fi
  exec docker run "${DOCKER_ARGS[@]}" "$BUILD_IMAGE" bash -euo pipefail -c "$CMD"
else
  # Guard host fallback mode against empty/falsy CCACHE_DISABLE="" too.
  if [ -z "${CCACHE_DISABLE:-}" ] || [ "${CCACHE_DISABLE:-}" = "0" ] || [ "${CCACHE_DISABLE:-}" = "false" ]; then
    unset CCACHE_DISABLE
  fi
  cd "$WORKDIR"
  exec bash -euo pipefail -c "$CMD"
fi
