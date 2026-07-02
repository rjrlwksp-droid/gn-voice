#!/usr/bin/env bash
# gn-voice 설치 — 스킬·에이전트를 ~/.claude 에 심링크
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

mkdir -p ~/.claude/skills ~/.claude/agents
ln -sfn "$ROOT" ~/.claude/skills/gn-voice
ln -sf "$ROOT/agents/gn-voice-monolith.md" ~/.claude/agents/gn-voice-monolith.md
ln -sf "$ROOT/agents/gn-voice-composer.md" ~/.claude/agents/gn-voice-composer.md

echo "OK: gn-voice 설치 완료"
echo "  skill : ~/.claude/skills/gn-voice -> $ROOT"
echo "  agents: gn-voice-monolith, gn-voice-composer"
