#!/usr/bin/env bash
set -euo pipefail
umask 077

if [[ $# != 2 || ( $1 != --check && $1 != --run ) ]]; then
    echo 'Usage: run_bounded_k4_pilot_gb10.sh --check|--run STUDY' >&2
    exit 2
fi
study=$(cd "$2" && pwd -P)
[[ $study == "$HOME/wzh/research_evidence/"* ]]
driver=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)
repo=$(cd "$driver/../.." && pwd -P)
main="$HOME/wzh/projects/agents_final_tech"
python="$main/venv/bin/python"
plot_python=${FINANCE_PLOT_PYTHON:-$HOME/miniconda3/envs/nlp/bin/python}
private="$HOME/wzh/research_evidence"
benchmark="$private/finance_frontier_benchmark_20261120_v2"
extensions="$HOME/wzh/external_research_sources/finance_frontier"
guard="$HOME/wzh/thermal/gb10_thermal_guard.py"
budget="$private/.finance_frontier_campus_budget"
queue="$study/serving/queued_joint_timing_uniform_thermal_v4_k4_isolated_control"
control="$study/serving/joint_preference_control_calibration_v1"
selection="$study/training/scale_4000_v1/fixed_update_extension_v1/ADAPTER_SELECTION_RESULT.json"
version=2
thermal_args=(--thermal-bounded-admission)
if [[ ${FINANCE_K4_CLOUD_AWARE_ADMISSION:-0} == 1 ]]; then
    version=3
    thermal_args+=(--thermal-cloud-aware-admission)
fi
label="joint_timing_tatqa_k4_bounded_thermal_v$version"
namespace="joint_full_timing_tatqa_k4_bounded_thermal_v$version"
finqa_namespace="joint_full_timing_finqa_k4_bounded_thermal_v$version"
receipt="$study/serving/$label"
operation="$queue/$label"
previous="$queue/joint_timing_tatqa_k4_bounded_thermal_v$((version - 1))"
export GB10_THERMAL_GUARD_SCRIPT="$guard"
export PYTHONPATH="$extensions/budgetverify-tabfm-deps-v1:$driver:$repo:$repo/src"

[[ ! -e $operation && ! -e $receipt && ! -e $benchmark/$namespace ]]
[[ -s $previous/exit.status && ! -e $previous/thermal_hold.json ]]
test -z "$(git -C "$repo" status --porcelain --untracked-files=no)"
test -s "$guard"
test -s "$control/train_gate.json"
test -s "$control/serving_profile.json"
test -x "$plot_python"
"$python" -B - "$selection" <<'PY'
import json
import sys

with open(sys.argv[1], encoding='utf-8') as f:
    if json.load(f)['adapter_selection']['selected_arm'] != 'control':
        raise SystemExit('Expected the frozen control adapter selection')
PY
systemctl --user is-active --quiet gb10-thermal-monitor.service
if [[ $1 == --check ]]; then
    printf 'Preflight passed for fresh bounded-admission pilot %s\n' "$namespace"
    exit
fi

mkdir -- "$operation"
printf '%s\n' "$$" >"$operation/pid"
phase() { printf '%s %s\n' "$(date -Iseconds)" "$1" >"$operation/status"; }
finish() {
    local rc=$?
    if (( rc )); then phase failed; fi
    printf '%s\n' "$rc" >"$operation/exit.status"
}
trap finish EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
phase waiting_for_gpu_handoff
exec 8<>"$queue/supervisor.lock"
flock -w 600 8
[[ ! -e $budget/gateway_owner.lock ]]
test "$(docker inspect --format '{{.State.Running}}' research-qwen27b-current)" = true
curl -fsS --max-time 8 http://127.0.0.1:8006/metrics |
    awk '/^vllm:num_requests_(running|waiting)\{/{n++; if ($NF!=0) live++} END {exit (n<2 || live)}'
phase cooling_before_setup
"$python" -B "$guard" cooldown --seconds 300 --stable-seconds 180 --nvidia-smi-telemetry \
    --log "$operation/pre_setup.jsonl" 8>&-
[[ ! -e $budget/gateway_owner.lock ]]
port=$("$python" -B - <<'PY'
import socket

with socket.socket() as listener:
    listener.bind(('127.0.0.1', 0))
    print(listener.getsockname()[1])
PY
)
printf '%s\n' "$port" >"$operation/loopback_port"
export FINANCE_TIMING_LOOPBACK_PORT="$port"
set +x
set -a
. "$HOME/.config/jinrong/bupt-api.env" >/dev/null 2>&1
set +a
test -n "$BUPT_API_KEY"
phase timing_32_questions
"$python" -B "$guard" supervise --nvidia-smi-telemetry --log "$operation/supervise.jsonl" \
    --hold-file "$operation/thermal_hold.json" -- \
    bash "$driver/run_joint_compact_gb10.sh" "$study" "$study/data/official" "$label" \
        --joint-preference-adapter control --joint-timing --joint-gate "$control/train_gate.json" \
        --thermal-guard-script "$guard" --thermal-cooldown-seconds 300 "${thermal_args[@]}" \
        --joint-isolated-actor-slots --benchmark "$benchmark" --joint-workers 4 --joint-steady-block 32 \
        --retry-bun-startup --upstream "$extensions/cascade-routing" --author-deps "$extensions/cascade-router-deps" \
        --tabfm-checkpoint "$HOME/wzh/models/hf/tabfm-1.0.0-pytorch" --token-cap 12000000 \
        --prior-charged-tokens 60404610 --dataset tatqa --namespace "$namespace" --offset 0 --cases 32 \
        --max-posts 256 8>&-
"$plot_python" -B "$driver/resume_k4_official.py" --benchmark "$benchmark" \
    --finqa "$finqa_namespace" --tatqa "$namespace" \
    --pilot-namespace "$namespace" --pilot-receipt "$receipt" --port "$FINANCE_TIMING_LOOPBACK_PORT" \
    --thermal-guard "$guard" --reference-profile "$control/serving_profile.json" --gate "$control/train_gate.json" \
    "${thermal_args[@]}" next >"$operation/verified_next.txt"
phase complete
printf '0\n' >"$operation/exit.status"
trap - EXIT INT TERM
exec 8>&-
exec env FINANCE_K4_BOUNDED_ADMISSION=1 bash "$driver/run_official_k4_gb10.sh" \
    --run "$study" "official_k4_bounded_thermal_v$version" "$finqa_namespace" "$namespace"
