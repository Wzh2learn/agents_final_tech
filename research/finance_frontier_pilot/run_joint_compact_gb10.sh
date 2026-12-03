#!/usr/bin/env bash
# Serve a verified joint checkpoint on the established, single research GPU lease.
set -euo pipefail
umask 077

study=$(cd "${1:?study directory}" && pwd -P)
panel=$(cd "${2:?public and reference panel directory}" && pwd -P)
label=${3:?new run label}
shift 3
[[ $study == "$HOME/wzh/research_evidence/"* && $label =~ ^[a-z][a-z0-9_]+$ ]]
repo=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd -P)
driver="$repo/research/finance_frontier_pilot"
lease_repo="$HOME/wzh/projects/agents_final_tech"
python="$lease_repo/venv/bin/python"
original_train="$study/training/run"
train="$original_train"
plan_arm=
preference_arm=
selected_inputs=()
source_arm=
source_eval_arm=
source_experiment=0
case ${1:-} in
    --source-diversity-check)
        [[ $# == 1 ]]
        exec "$python" -B "$driver/run_source_diversity_train.py" "$study" check
        ;;
    --source-diversity-train)
        source_arm=${2:-}
        [[ $# == 2 && ( $source_arm == new_source || $source_arm == seen_source ) ]]
        shift 2
        ;;
    --source-diversity-adapter)
        source_eval_arm=${2:-}
        [[ $# == 2 && ( $source_eval_arm == new_source || $source_eval_arm == seen_source ) ]]
        shift 2
        ;;
    --hard-adapter)
        shift
        train="$study/training/hard_adapt_v1/run"
        ;;
    --planning-adapter)
        plan_arm=${2:?plain or planned}
        [[ $plan_arm == plain || $plan_arm == planned ]]
        shift 2
        train="$study/training/planning_v1/$plan_arm/run"
        ;;
    --joint-preference-adapter)
        preference_arm=${2:-}
        if [[ $preference_arm != control && $preference_arm != preference ]]; then
            echo '--joint-preference-adapter requires control or preference.' >&2
            exit 2
        fi
        shift 2
        train="$study/training/semantic_joint_preference_run_v1/$preference_arm/run"
        ;;
    --selected-fixed-update)
        if [[ $# -lt 7 || ${7:-} != --joint-timing || ! ${3:-} =~ ^[0-9a-f]{64}$ || ! ${6:-} =~ ^[0-9a-f]{64}$ ]]; then
            echo '--selected-fixed-update requires SELECTION SELECTION_SHA256 CALIBRATION_RUN GATE GATE_SHA256 --joint-timing.' >&2
            exit 2
        fi
        selected_inputs=("${@:2:5}")
        shift 6
        ;;
esac
if [[ -n $source_arm || -n $source_eval_arm ]]; then
    source_experiment=1
    source_queue="$study/serving/queued_joint_timing_uniform_thermal_v4_k4_isolated_control/supervisor.lock"
    test -f "$source_queue"
    exec {source_scheduler}<>"$source_queue"
    if ! flock -n "$source_scheduler"; then
        echo 'The official timing scheduler currently owns the research slot.' >&2
        exit 75
    fi
    if [[ -n $source_arm ]]; then
        test ! -e "$study/training/source_diversity_matched_v1/$source_arm/run"
        "$python" -B "$driver/run_source_diversity_train.py" "$study" check
        preference_arm=control
        train="$study/training/semantic_joint_preference_run_v1/control/run"
    else
        if [[ $panel != "$study/analysis/semantic_pair_extension_v1/panel" ||
                ${GB10_THERMAL_GUARD_SCRIPT:-} != "$HOME/wzh/thermal/gb10_thermal_guard.py" ||
                ! -s $GB10_THERMAL_GUARD_SCRIPT || ${GB10_THERMAL_HOLD_FILE:-} != "$study/serving/"* ||
                -e $GB10_THERMAL_HOLD_FILE || -L $GB10_THERMAL_HOLD_FILE ||
                -n ${FINANCE_TIMING_LOOPBACK_PORT:-} ]]; then
            echo 'Source-diversity evaluation requires the frozen TRAIN194 panel and its own thermal supervisor.' >&2
            exit 2
        fi
        adapter=$("$python" -B "$driver/run_source_diversity_train.py" "$study" adapter "$source_eval_arm")
        train="$study/training/source_diversity_matched_v1/$source_eval_arm/run"
        set -- --n 1 4 --workers 4 --max-tokens 80
    fi
fi
restore_status="$train/restore_teacher/status"
if [[ -n $plan_arm ]]; then
    restore_status="$study/training/planning_v1/restore_teacher/status"
    for flag in "$@"; do
        if [[ $flag == --planned ]]; then
            echo 'The planning adapter determines the prompt format.' >&2
            exit 2
        fi
    done
elif [[ -n $preference_arm ]]; then
    restore_status="$study/training/semantic_joint_preference_run_v1/restore_teacher/status"
    preference_options_start=1
    case ${1:-} in
        --joint-timing|--live-teacher) preference_options_start=2 ;;
    esac
    for flag in "${@:preference_options_start}"; do
        case $flag in
            --joint-timing|--live-teacher|--pl*)
                echo 'Use unplanned evaluation and place any timing mode immediately after the preference arm.' >&2
                exit 2
                ;;
        esac
    done
fi
if [[ $train != "$original_train" && -z $preference_arm ]]; then
    case ${1:-} in
        --joint-timing|--live-teacher)
            echo 'Continuation adapters use the compact evaluation mode.' >&2
            exit 2
            ;;
    esac
fi
model="$HOME/wzh/models/hf/ODA-Fin-RL-8B-948c22ea"
metric="$HOME/wzh/research_evidence/agent_learning_20261030/tools/tatqa/870accc41953dcde885aabeb963d94aabdc0fbc3"
out="$study/serving/$label"
image=sha256:734134467dc5b567845fdfc1cbe5b16e9761e3b6a059b35dc8de6d8147ac997f
alias=oda-compact-joint
port=18157
if [[ -n $source_eval_arm ]]; then
    port=$("$python" -B - <<'PY_SOURCE_PORT'
import socket

with socket.socket() as listener:
    listener.bind(('127.0.0.1', 0))
    print(listener.getsockname()[1])
PY_SOURCE_PORT
    )
fi
joint_reference=()
selected_gate=()
two_blocks=0
export PYTHONPATH="$driver:$repo:$repo/src" HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1

if ((${#selected_inputs[@]})); then
    if [[ -z ${FINANCE_TIMING_LOOPBACK_PORT:-} || -z ${GB10_THERMAL_HOLD_FILE:-} ||
            ! -s ${GB10_THERMAL_GUARD_SCRIPT:-} || -e $GB10_THERMAL_HOLD_FILE || -L $GB10_THERMAL_HOLD_FILE ]]; then
        echo 'Selected fixed-update timing requires a private port and an enclosing, unblocked thermal supervisor.' >&2
        exit 2
    fi
    selected=$("$python" -B "$driver/validate_selected_fixed_update.py" "$study" "${selected_inputs[@]}" \
        "$model" "$image" "$metric")
    mapfile -t selected_paths <<<"$selected"
    [[ ${#selected_paths[@]} == 4 ]]
    train=${selected_paths[0]}
    adapter=${selected_paths[1]}
    restore_status="$train/restore_teacher/status"
    joint_reference=(--joint-reference-profile "${selected_paths[2]}")
    selected_gate=(--joint-gate "${selected_paths[3]}")
fi
if [[ ${1:-} == --joint-timing && ${2:-} == --two-isolated-blocks ]]; then
    two_blocks=1
    set -- "$1" "${@:3}"
    if [[ -z ${FINANCE_TIMING_LOOPBACK_PORT:-} || -z ${GB10_THERMAL_HOLD_FILE:-} ||
            ! -s ${GB10_THERMAL_GUARD_SCRIPT:-} ]]; then
        echo 'Two isolated blocks require a private port and an enclosing thermal supervisor.' >&2
        exit 2
    fi
fi
if [[ -n ${FINANCE_TIMING_LOOPBACK_PORT:-} ]]; then
    port=$FINANCE_TIMING_LOOPBACK_PORT
    if [[ ( $preference_arm != control && ${#selected_inputs[@]} == 0 ) || ${1:-} != --joint-timing || ! $port =~ ^[1-9][0-9]{3,4}$ ||
            " ${*:2} " != *' --joint-workers 4 '* ]] ||
            ((port < 1024 || port > 65535 || port == 18157)); then
        echo 'A fixed private loopback port requires control or selected fixed-update joint timing.' >&2
        exit 2
    fi
    for flag in "${@:2}"; do
        case $flag in
            --next-joint-timing|--ba*|--joint-ref*)
                echo 'Use a single timing shard and the launcher-selected transport profile.' >&2
                exit 2
                ;;
            --joint-g*)
                if ((${#selected_inputs[@]})); then
                    echo 'Selected fixed-update timing uses the launcher-validated gate.' >&2
                    exit 2
                fi
                ;;
        esac
    done
    if ((!${#selected_inputs[@]})); then
        archive="$study/serving/joint_preference_control_calibration_v1/serving_profile.json"
        test -s "$archive"
        joint_reference=(--joint-reference-profile "$archive")
    fi
    "$python" -B - "$port" <<'PY_PORT_CHECK'
import socket
import sys

with socket.socket() as listener:
    listener.bind(('127.0.0.1', int(sys.argv[1])))
PY_PORT_CHECK
fi
base="http://127.0.0.1:$port/v1"

joint_timing_batches() (
    local mode=$1
    shift
    local tabfm_deps="$HOME/wzh/external_research_sources/finance_frontier/budgetverify-tabfm-deps-v1"
    cd "$repo"
    PYTHONPATH="$tabfm_deps:$PYTHONPATH" "$python" -B - "$mode" "$driver" "$base" "$metric" "$out" \
        "${cid:-000000000000}" "$@" <<'PY'
from pathlib import Path
import subprocess
import sys

mode, driver, base, metric, output, container, *arguments = sys.argv[1:]
groups = [[]]
for token in arguments:
    if token == '--next-joint-timing':
        groups.append([])
    else:
        groups[-1].append(token)
if len(groups) < 2 or not all(groups):
    raise SystemExit('Separate two or more nonempty timing argument groups with --next-joint-timing.')

script = str(Path(driver) / 'live_policy_timing.py')
profile = str(Path(output) / 'serving_profile.json')
common = ['--stage', 'eval', '--base', base, '--compare-baselines', '--compact-container', container,
          '--joint-serving-profile', profile, '--metric-dir', metric]

if mode == 'check':
    sys.path.insert(0, driver)
    import live_policy_timing as timing

    def check(args, benchmark, ledger_root):
        if args.joint_gate is None or not args.joint_gate.is_file():
            raise SystemExit('Each timing group requires an existing --joint-gate file.')
        if not args.tabfm_checkpoint.exists():
            raise SystemExit('Each timing group requires an existing --tabfm-checkpoint.')

    # Reuse the driver's normal CLI validation without entering the live runner.
    timing.run = check
    for index, group in enumerate(groups, 1):
        if set(group) & {'-h', '--help'}:
            raise SystemExit(f'Timing group {index} must contain driver arguments.')
        sys.argv = [script, *group, *common]
        try:
            timing.main()
        except SystemExit as error:
            print(f'Invalid timing argument group {index}.', file=sys.stderr)
            if error.code == 0:
                raise SystemExit(2) from None
            raise
else:
    for index, group in enumerate(groups, 1):
        with (Path(output) / f'eval_{index:02d}.log').open('x', encoding='utf-8') as log:
            result = subprocess.run([sys.executable, '-B', '-u', script, *group, *common],
                                    stdout=log, stderr=subprocess.STDOUT)
        if result.returncode:
            raise SystemExit(result.returncode if result.returncode > 0 else 128 - result.returncode)
PY
)

joint_batch=0
if [[ ${1:-} == --joint-timing ]]; then
    # A separator opts in; an ordinary timing invocation keeps its original log and command.
    for flag in "${@:2}"; do
        if [[ $flag == --next-joint-timing ]]; then
            joint_batch=1
            joint_timing_batches check "${@:2}"
            break
        fi
    done
fi

isolated_timing_check() {
    local mode=$1 profile=$2 identity=$3
    shift 3
    tabfm_deps="$HOME/wzh/external_research_sources/finance_frontier/budgetverify-tabfm-deps-v1"
    PYTHONPATH="$tabfm_deps:$PYTHONPATH" "$python" -B - "$mode" "$profile" "$identity" "$base" "$metric" \
        "${joint_reference[1]}" "$@" "${selected_gate[@]}" <<'PY_K4_CHECK'
import json
import sys
import live_policy_timing as timing
from benchmark_actions import digest_file

mode, profile, identity, base, metric, reference, *arguments = sys.argv[1:]

def check(args, benchmark, ledger_root):
    if mode == 'single':
        if not args.joint_gate.is_file() or not args.tabfm_checkpoint.exists():
            raise SystemExit('Selected timing requires frozen gate and baseline files.')
        return
    offset = args.offset
    remaining = 64 if mode == 'preflight' else 32
    if (offset is None or offset % 32 or args.cases != 32
            or offset + remaining > timing.OFFICIAL_COUNTS[args.dataset]
            or not args.joint_gate.is_file() or not args.tabfm_checkpoint.exists()):
        raise SystemExit('Two isolated blocks require a complete adjacent 32-question pair and frozen baseline files.')
    root = benchmark / args.namespace
    expected = offset if mode == 'preflight' else offset + 32
    if not root.exists() and expected == 0:
        print(offset)
        return
    plan_path = root / 'joint_plan.json'
    plan = json.loads(plan_path.read_text(encoding='utf-8'))
    plan_hash = digest_file(plan_path)
    if plan['dataset'] != args.dataset or plan['transport_relocation']['live_endpoint'] != base:
        raise SystemExit('Timing namespace belongs to a different workload.')
    rows, attempts = timing.joint_history(root / 'shards', plan, plan_hash)
    progress = json.loads((root / 'progress.json').read_text(encoding='utf-8'))
    if len(rows) != expected or progress['next_offset'] != expected or progress['joint_plan_sha256'] != plan_hash:
        raise SystemExit(f'Expected an accepted and request-reconciled prefix of {expected} questions.')
    if mode == 'complete':
        latest = root / 'shards' / f'{attempts - 1:05d}'
        receipt = json.loads((latest / 'run.json').read_text(encoding='utf-8'))
        if receipt['case_offset'] != offset or receipt['transport_container_id'] != identity:
            raise SystemExit('The accepted block does not belong to this reservation and container.')
    else:
        print(offset)

timing.run = check
sys.argv = [timing.__file__, *arguments, '--stage', 'eval', '--base', base, '--compare-baselines',
            '--compact-container', identity, '--joint-serving-profile', profile, '--metric-dir', metric,
            '--joint-reference-profile', reference]
timing.main()
PY_K4_CHECK
}

if ((two_blocks || ${#selected_inputs[@]})); then
    for arg in "${@:2}"; do
        if [[ $arg == -h || $arg == --help ]]; then
            echo 'Two isolated blocks require complete timing arguments.' >&2
            exit 2
        fi
    done
fi
if ((two_blocks)); then
    first_offset=$(isolated_timing_check preflight "$out/block_01/serving_profile.json" 000000000000 "${@:2}")
    [[ $first_offset =~ ^(0|[1-9][0-9]*)$ ]]
    echo 'Two isolated blocks apply --max-posts and --token-cap per block under the shared project cap.'
elif ((${#selected_inputs[@]})); then
    isolated_timing_check single "$out/serving_profile.json" 000000000000 "${@:2}"
fi

test -s "$panel/public.jsonl"
test -s "$panel/references.jsonl"
test -s "$metric/tatqa_metric.py"
for ((attempt=0; attempt<15; attempt++)); do
    [[ ! -s $study/training/supervisor/exit ]] || break
    sleep 1
done
grep -Fxq 0 "$study/training/supervisor/exit"
grep -Fxq ready "$restore_status"
if ((!${#selected_inputs[@]})) && [[ -z $source_eval_arm ]]; then
adapter=$("$python" -B - "$original_train" "$train" "$model" "$plan_arm" "$preference_arm" <<'PY'
from pathlib import Path
import json
import sys
from benchmark_actions import digest_file
from compact_consensus import OPERAND_PLAN_INSTRUCTION

original, train, model = map(Path, sys.argv[1:4])
plan_arm, preference_arm = sys.argv[4:6]


def adapter_from_receipt(directory, status, examples):
    result = json.loads((directory / 'RESULT.json').read_text())
    matches = [item for item in result['adapters'] if item['examples'] == examples]
    adapter = directory / f'adapter_{examples:04d}'
    if (result['status'] != status or result['examples'] != examples
            or result['plan_sha256'] != digest_file(directory / 'PLAN.json') or len(matches) != 1
            or Path(matches[0]['directory']).resolve() != adapter.resolve()):
        raise ValueError(f'Expected the finalized {examples}-example adapter in {directory}')
    artifacts = matches[0]['artifacts']
    if set(artifacts) != {'adapter_config.json', 'adapter_model.safetensors'} or any(
            digest_file(adapter / name) != checksum for name, checksum in artifacts.items()):
        raise ValueError('Adapter files differ from the training receipt')
    return adapter, artifacts


plan = json.loads((original / 'PLAN.json').read_text())
if Path(plan['model_path']).resolve() != model.resolve():
    raise ValueError('Expected the pinned ODA base for the joint adapter')
adapter, original_artifacts = adapter_from_receipt(original, 'TRAINED_ODA_JOINT_COMPACT', 3000)
if train != original:
    continuation = json.loads((train / 'PLAN.json').read_text())
    if continuation['warm_adapter'] != original_artifacts or continuation['model_files'] != plan['model_files']:
        raise ValueError('Continuation must inherit the exact joint adapter and pinned ODA base')
    if plan_arm:
        planned = plan_arm == 'planned'
        result = json.loads((train / 'RESULT.json').read_text())
        if (continuation['schema'] != 'oda-joint-compact-operand-planning-v1'
                or continuation['arm'] != plan_arm or continuation['planned'] is not planned
                or continuation['plan_prompt_suffix'] != (OPERAND_PLAN_INSTRUCTION if planned else '')
                or result['arm'] != plan_arm or result['planned'] is not planned
                or continuation['examples'] != 384):
            raise ValueError('Planning arm, prompt format or matched row count differs')
        status = 'TRAINED_ODA_JOINT_COMPACT_OPERAND_PLAN'
    elif preference_arm:
        result = json.loads((train / 'RESULT.json').read_text())
        if (continuation['schema'] != 'oda-joint-compact-joint-preference-v1'
                or continuation['examples'] != 256 or continuation['optimizer_updates'] != 64
                or result['optimizer_updates'] != continuation['optimizer_updates']
                or any(receipt['arm'] != preference_arm or receipt['planned'] is not False
                       for receipt in (continuation, result))):
            raise ValueError('Joint preference arm, prompt format or matched training plan differs')
        status = 'TRAINED_ODA_JOINT_COMPACT_JOINT_PREFERENCE'
    else:
        if continuation['schema'] != 'oda-joint-compact-hard-v1':
            raise ValueError('Expected hard-example continuation')
        status = 'TRAINED_ODA_JOINT_COMPACT_HARD'
    adapter, _ = adapter_from_receipt(train, status, continuation['examples'])
print(adapter)
PY
)
fi

lock="$HOME/wzh/.gpu_lock"
guard=$(lslocks -rn -o PID,PATH | awk -v lock="$lock" '$2==lock{print $1}')
[[ $guard =~ ^[1-9][0-9]+$ && $(readlink -f "/proc/$guard/cwd") = "$lease_repo" ]]
mapfile -d '' -t guard_command <"/proc/$guard/cmdline"
[[ ${#guard_command[@]} == 4 && ${guard_command[0]} = "$python" && ${guard_command[1]} = -u && ${guard_command[2]} = -B ]]
restore_script=$(realpath -- "${guard_command[3]}")
[[ $restore_script == "$HOME/wzh/research_evidence/"*/restore_teacher/restore.py && -s $restore_script ]]
teacher=$(docker inspect --format '{{.Id}}' research-qwen27b-current)
metrics=$(curl -fsS --max-time 8 http://127.0.0.1:8006/metrics)
awk '/^vllm:num_requests_(running|waiting)\{/{n++; if ($NF!=0) live++} END {exit (n<2 || live)}' <<<"$metrics"
docker image inspect "$image" >/dev/null
mkdir -p "$study/serving"
mkdir "$out"
mkdir "$out/restore_teacher"
cp -- "$restore_script" "$out/restore_teacher/restore.py"
cmp -s "$restore_script" "$out/restore_teacher/restore.py"
cd "$repo"

cid=
compact_name="finance-compact-joint-$$"
launched=
watcher=
active_out=$out
hold_file=${GB10_THERMAL_HOLD_FILE:-}
start_unconfirmed=0
restore_cooldown=0
source_supervisor=
if [[ -n $source_arm ]]; then
    export GB10_THERMAL_GUARD_SCRIPT="$HOME/wzh/thermal/gb10_thermal_guard.py"
    export GB10_THERMAL_HOLD_FILE="$out/training.hold.json"
    hold_file=$GB10_THERMAL_HOLD_FILE
    "$python" -B "$GB10_THERMAL_GUARD_SCRIPT" cooldown --seconds 300 --stable-seconds 180 \
        --nvidia-smi-telemetry --log "$out/training_preload.jsonl"
fi

no_thermal_hold() {
    if [[ -e $hold_file || -L $hold_file ]]; then
        echo 'Thermal hold prevents another compact start or evaluation.' >&2
        return 75
    fi
}

stop_reserved_compact() {
    local logs_status=0 state
    if [[ -n $watcher ]]; then
        kill "$watcher" 2>/dev/null || true
        wait "$watcher" 2>/dev/null || true
        watcher=
    fi
    if [[ -z $cid ]]; then
        return 0
    fi
    # A timed-out start may still finish in Docker. Remove that exact identity before yielding.
    while true; do
        if ((start_unconfirmed)); then
            timeout 25 docker rm --force "$cid" >/dev/null 2>&1 || true
        else
            timeout 25 docker stop --time 10 "$cid" >/dev/null 2>&1 || true
        fi
        if state=$(timeout 10 docker inspect --type container --format '{{.Id}} {{.State.Running}}' "$cid" 2>&1); then
            if ((!start_unconfirmed)) && [[ $state == "$cid false" ]]; then break; fi
        elif [[ $state == *"No such object: $cid" || $state == *"No such container: $cid" ]]; then
            break
        fi
        printf 'Lease held while verifying compact teardown for %s\n' "$cid" >&2
        sleep 5
    done
    if ((!start_unconfirmed)); then
        timeout 30 docker logs "$cid" >"$active_out/vllm.log" 2>&1 || logs_status=$?
    fi
    printf '%s\n' "$state" >"$active_out/stop.verified" || logs_status=1
    cid=
    start_unconfirmed=0
    return "$logs_status"
}

cleanup() {
    rc=$?
    trap - EXIT INT TERM
    set +e
    if [[ -n $source_supervisor ]]; then
        if [[ -n $watcher ]]; then
            kill "$watcher" 2>/dev/null
            wait "$watcher" 2>/dev/null
            watcher=
        fi
        kill -TERM "$source_supervisor" 2>/dev/null
        wait "$source_supervisor"
        if [[ $? == 75 ]]; then rc=75; fi
    fi
    if [[ -n $source_arm && ( $rc == 130 || $rc == 143 ) ]]; then restore_cooldown=1; fi
    if ((two_blocks)); then
        trap '' INT TERM
        if ((start_unconfirmed || rc == 130 || rc == 143)); then restore_cooldown=1; fi
        stop_reserved_compact || rc=1
    elif [[ -n $watcher ]]; then
        kill "$watcher" 2>/dev/null
        wait "$watcher" 2>/dev/null
    fi
    if ((!two_blocks)) && [[ -n $launched ]]; then
        docker logs "${cid:-$compact_name}" >"$out/vllm.log" 2>&1
        "$python" -B - "${cid:-$compact_name}" "$out/stop.json" <<'PY'
from pathlib import Path
import sys
from scripts.graph.research_gpu_guard import stop_owned
stop_owned(sys.argv[1], {'status': 'STOPPED_COMPACT'}, Path(sys.argv[2]), 5)
PY
    fi
    if [[ -f ${GB10_THERMAL_HOLD_FILE:-} ]] || ((restore_cooldown)); then
        if [[ ! -s ${GB10_THERMAL_GUARD_SCRIPT:-} ]] || ! "$python" -B "$GB10_THERMAL_GUARD_SCRIPT" cooldown \
                --seconds 900 --stable-seconds 180 --nvidia-smi-telemetry --log "$out/thermal_restore.jsonl"; then
            printf 'thermal-hold\n' >"$out/restore.status"
            exit 75
        fi
    fi
    flock -u 9
    exec 9>&-
    if [[ $(docker inspect --format '{{.State.Running}}' research-qwen27b-current 2>/dev/null) != true ]]; then
        if kill -0 "$guard" 2>/dev/null && [[ -r /proc/$guard/cmdline ]] &&
                tr '\0' '\n' <"/proc/$guard/cmdline" | grep -Fxq "$restore_script"; then
            echo 'Original research guard still exists; restoration requires reconciliation.' >&2
            exit 1
        fi
        (
            cd "$lease_repo" || exit 1
            if ((source_experiment)); then exec {source_scheduler}>&-; fi
            export PYTHONPATH="$lease_repo/research/finance_frontier_pilot:$lease_repo:$lease_repo/src"
            nohup setsid "$python" -u -B "$out/restore_teacher/restore.py" \
                </dev/null >"$out/restore.log" 2>&1 &
            printf '%s\n' "$!" >"$out/restore.pid"
        )
    fi
    for ((attempt=0; attempt<120; attempt++)); do
        if ready=$(curl -fsS --max-time 3 http://127.0.0.1:8006/v1/models 2>/dev/null) &&
                [[ $ready == *qwen38-27b-fp8* ]] &&
                lslocks -rn -o PID,PATH | awk -v lock="$lock" '$2==lock{held=1} END{exit !held}'; then
            printf 'ready\n' >"$out/restore.status"
            if [[ -n $source_arm ]]; then
                source_result="$study/training/source_diversity_matched_v1/$source_arm/run"
                if [[ -s $source_result/RESULT.json ]]; then
                    mkdir -p "$source_result/restore_teacher" &&
                        printf 'ready\n' >"$source_result/restore_teacher/status" || exit 1
                fi
            fi
            exit "$rc"
        fi
        sleep 5
    done
    printf 'not-ready\n' >"$out/restore.status"
    exit 1
}
exec 9<>"$lock"
trap cleanup EXIT
trap 'exit 130' INT TERM
if ((two_blocks || ${#selected_inputs[@]})); then no_thermal_hold; fi
if ((source_experiment)); then
    no_thermal_hold
    metrics=$(curl -fsS --max-time 8 http://127.0.0.1:8006/metrics)
    awk '/^vllm:num_requests_(running|waiting)\{/{n++; if ($NF!=0) live++} END {exit (n<2 || live)}' <<<"$metrics"
    [[ $(lslocks -rn -o PID,PATH | awk -v lock="$lock" '$2==lock{print $1}') == "$guard" ]]
    "$python" -B - "$guard" "$teacher" "$restore_script" <<'PY'
import json
import os
from pathlib import Path
import signal
import sys

pid, container, restore = sys.argv[1:]
proc = Path('/proc') / pid
state = json.loads((Path.home() / 'wzh/research_evidence/agent_learning_20261030/research_services/gpu_guard_current.json').read_text())
fd = os.pidfd_open(int(pid))
try:
    if (proc.stat().st_uid != os.getuid() or state['pid'] != int(pid)
            or state['status'] != 'GUARDING' or state['container_id'] != container
            or state['boot_id'] != Path('/proc/sys/kernel/random/boot_id').read_text().strip()
            or str(state['start_ticks']) != (proc / 'stat').read_text().rsplit(')', 1)[1].split()[19]
            or os.fsencode(restore) not in (proc / 'cmdline').read_bytes().split(b'\0')):
        raise SystemExit('Current teacher guard ownership could not be verified')
    signal.pidfd_send_signal(fd, signal.SIGTERM)
finally:
    os.close(fd)
PY
else
    kill -TERM "$guard"
fi
flock -w 100 9
[[ $(docker inspect --format '{{.State.Running}}' "$teacher" 2>/dev/null || true) != true ]]

if [[ -n $source_arm ]]; then
    awk '/^MemAvailable:/{exit ($2<50331648)}' /proc/meminfo
    flock -u 9
    FINANCE_SOURCE_DIVERSITY_COORDINATOR=1 "$python" -B "$GB10_THERMAL_GUARD_SCRIPT" supervise \
        --log "$out/training_supervise.jsonl" --hold-file "$hold_file" --nvidia-smi-telemetry -- \
        "$python" -B -u "$driver/run_source_diversity_train.py" "$study" train "$source_arm" \
        >"$out/train.log" 2>&1 {source_scheduler}>&- 9>&- &
    source_supervisor=$!
    (
        while sleep 5; do
            if ! awk '/^MemAvailable:/{exit ($2<33554432)}' /proc/meminfo; then
                printf '%s\n' 'Source-diversity training stopped below the 32 GiB RAM reserve.' >&2
                kill -TERM "$source_supervisor" 2>/dev/null || true
                break
            fi
        done
    ) {source_scheduler}>&- 9>&- &
    watcher=$!
    status=0
    wait "$source_supervisor" || status=$?
    source_supervisor=
    exit "$status"
fi

start_compact() {
    active_out=$1
    local created
    awk '/^MemAvailable:/{if ($2<50331648) exit 1; print}' /proc/meminfo
    local -a container_args=(--name "$2" --pull never --network host --ipc host \
    --device nvidia.com/gpu=all -v "$model:/models/oda:ro" -v "$adapter:/adapters/joint:ro" \
    -v "$HOME/wzh/vllm_cache:/root/.cache/vllm" -e HF_HUB_OFFLINE=1 -e TRANSFORMERS_OFFLINE=1 \
    "$image" vllm serve /models/oda --host 127.0.0.1 --port "$port" --served-model-name oda-fin-rl-8b \
    --dtype bfloat16 --gpu-memory-utilization 0.23 --kv-cache-memory 5368709120 --max-model-len 16384 \
    --max-num-seqs 12 --max-num-batched-tokens 12288 --enable-prefix-caching --enforce-eager --reasoning-parser qwen3 \
    --enable-lora --max-lora-rank 8 --lora-dtype bfloat16 --max-loras 1 --max-cpu-loras 1 \
    --lora-modules '{"name":"oda-compact-joint","path":"/adapters/joint","base_model_name":"oda-fin-rl-8b"}')
    if ((two_blocks)); then
        mkdir "$active_out"
        no_thermal_hold
        created=$(docker create "${container_args[@]}")
        [[ $created =~ ^[0-9a-f]{64}$ ]]
        cid=$created
        printf '%s\n' "$cid" >"$active_out/container.id"
        start_unconfirmed=1
        (trap '' INT TERM; no_thermal_hold; timeout --foreground --signal=KILL 45 docker start "$cid") \
            >"$active_out/start.log" 2>&1
        start_unconfirmed=0
        no_thermal_hold
    else
        launched=1
        cid=$(docker run -d "${container_args[@]}")
        printf '%s\n' "$cid" >"$active_out/container.id"
    fi
(
    while sleep 5; do
        if ! awk '/^MemAvailable:/{exit ($2<33554432)}' /proc/meminfo; then
            echo 'Compact serving stopped below the 32 GiB RAM reserve.' >&2
            docker stop --time 10 "$cid" >/dev/null
            exit 1
        fi
    done
) &
watcher=$!

"$python" -B - "$cid" "$adapter" "$train" "$active_out" "$base" "$alias" <<'PY'
import json
from pathlib import Path
import subprocess
import sys
from benchmark_actions import digest_file, freeze
from run_pilot import wait_service

container, adapter, train, out, base, alias = sys.argv[1:]
template = '\n'.join('{{json .' + field + '}}' for field in ('Image', 'Config.Cmd', 'Mounts'))
image, argv, mounts = map(json.loads, subprocess.check_output(
    ['docker', 'inspect', '--format', template, container], text=True).splitlines())
freeze(Path(out) / 'serving_profile.json', {
    'model': alias, 'image': image, 'argv': argv,
    'mounts': [{k: entry[k] for k in ('Source', 'Destination', 'RW')}
               for entry in sorted(mounts, key=lambda entry: entry['Destination'])],
    'adapter_files': {name: digest_file(Path(adapter) / name)
                      for name in ('adapter_config.json', 'adapter_model.safetensors')},
    'training_result_sha256': digest_file(Path(train) / 'RESULT.json'),
})
wait_service(base, alias, 360)
PY
}

run_joint_block() {
    local tabfm_deps="$HOME/wzh/external_research_sources/finance_frontier/budgetverify-tabfm-deps-v1"
    local -a serving=(--stage eval --base "$base" --compare-baselines --compact-container "$cid" \
        --joint-serving-profile "$active_out/serving_profile.json" --metric-dir "$metric" \
        "${joint_reference[@]}" "${selected_gate[@]}")
    if ((two_blocks || ${#selected_inputs[@]})); then set -- "$@" "${serving[@]}"; else set -- "${serving[@]}" "$@"; fi
    PYTHONPATH="$tabfm_deps:$PYTHONPATH" "$python" -B -u "$driver/live_policy_timing.py" "$@" >"$active_out/eval.log" 2>&1
}

if ((two_blocks)); then
    start_compact "$out/block_01" "$compact_name-1"
    no_thermal_hold
    run_joint_block "${@:2}"
    isolated_timing_check complete "$active_out/serving_profile.json" "$cid" "${@:2}"
    stop_reserved_compact
    no_thermal_hold
    restore_cooldown=1
    "$python" -B "$GB10_THERMAL_GUARD_SCRIPT" cooldown --seconds 900 --stable-seconds 180 \
        --nvidia-smi-telemetry --log "$out/interblock_cooldown.jsonl"
    restore_cooldown=0
    no_thermal_hold
    start_compact "$out/block_02" "$compact_name-2"
    cmp "$out/block_01/serving_profile.json" "$active_out/serving_profile.json"
    no_thermal_hold
    run_joint_block "${@:2}" --offset "$((first_offset + 32))"
    isolated_timing_check complete "$active_out/serving_profile.json" "$cid" \
        "${@:2}" --offset "$((first_offset + 32))"
    exit 0
fi

if [[ -n $source_eval_arm ]]; then no_thermal_hold; fi
start_compact "$out" "$compact_name"
if [[ -n $source_eval_arm ]]; then
    no_thermal_hold
    "$python" -B - "$cid" <<'PY_SOURCE_EMPTY'
import sys
from live_policy_timing import local_generation_posts

if local_generation_posts(sys.argv[1]):
    raise SystemExit('Source-diversity evaluation requires a fresh local engine.')
PY_SOURCE_EMPTY
    "$python" -B -u "$driver/compact_consensus.py" --panel "$panel" --output "$out/measurements" \
        --base "$base" --model "$alias" --serving-profile "$out/serving_profile.json" \
        --metric-dir "$metric" --measure-exclusive-engine "$@" >"$out/eval.log" 2>&1
    "$python" -B - "$out" "$panel" "$source_eval_arm" "$cid" <<'PY_SOURCE_SCORE'
import json
from pathlib import Path
import sys

from benchmark_actions import freeze, read_panel
from live_policy_timing import local_generation_posts

output, panel = map(Path, sys.argv[1:3])
arm, container = sys.argv[3:]
public, _, identity = read_panel(panel, None)
cases = [json.loads(line) for line in (output / 'measurements/cases.jsonl').read_text().splitlines()]
expected = {(row['dataset'], row['id'], n) for row in public for n in (1, 4)}
keys = {(row['dataset'], row['id'], row['n']) for row in cases}
count = local_generation_posts(container)
if len(public) != 194 or len(cases) != len(keys) or keys != expected or count != len(expected):
    raise SystemExit('Source-diversity native roster or local request count differs.')
freeze(output / 'source_diversity_eval.json', {'arm': arm, 'panel': identity, 'questions': len(public),
       'local_generation_http_200': count, 'samplings': [1, 4]})
PY_SOURCE_SCORE
elif ((joint_batch)); then
    joint_timing_batches run "${@:2}"
elif [[ ${1:-} == --joint-timing ]]; then
    shift
    run_joint_block "$@"
elif [[ ${1:-} == --live-teacher ]]; then
    shift
    profile_digest=$(sha256sum "$out/serving_profile.json" | cut -d ' ' -f 1)
    "$python" -B -u "$driver/live_compact_teacher.py" --live --panel "$panel" --output "$out/live" \
        --base "$base" --serving-profile "$out/serving_profile.json" --serving-profile-sha256 "$profile_digest" \
        --metric-dir "$metric" "$@" >"$out/eval.log" 2>&1
else
    if [[ $plan_arm == planned ]]; then set -- --planned "$@"; fi
    "$python" -B -u "$driver/compact_consensus.py" --panel "$panel" --output "$out/measurements" \
        --base "$base" --model "$alias" --serving-profile "$out/serving_profile.json" \
        --metric-dir "$metric" --measure-exclusive-engine "$@" >"$out/eval.log" 2>&1
fi
