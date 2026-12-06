#!/usr/bin/env bash
# Run the frozen four-slot official comparison after its real thermal pilot.
set -euo pipefail
umask 077

if [[ $# -lt 5 || $# -gt 6 || ( $1 != --check && $1 != --run ) ]]; then
    echo 'Usage: run_official_k4_gb10.sh --check|--run STUDY LABEL FINQA_NAMESPACE TATQA_NAMESPACE [CALIBRATION_HANDOFF]' >&2
    exit 2
fi
mode=$1
study=$(cd "$2" && pwd -P)
label=$3
finqa=$4
tatqa=$5
handoff=${6:-}
[[ $study == "$HOME/wzh/research_evidence/"* && $label =~ ^[a-z][a-z0-9_]+$ ]]

if [[ $mode == --run && ( -e "$study/serving/official_timing_queue_retired.json" ||
        -L "$study/serving/official_timing_queue_retired.json" ) ]]; then
    echo 'The full eight-arm official timing queue is retired. Its accepted shards remain available for replay.' >&2
    exit 2
fi

driver=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)
repo=$(cd "$driver/../.." && pwd -P)
main="$HOME/wzh/projects/agents_final_tech"
python="$main/venv/bin/python"
plot_python=${FINANCE_PLOT_PYTHON:-$HOME/miniconda3/envs/nlp/bin/python}
private="$HOME/wzh/research_evidence"
benchmark="$private/finance_frontier_benchmark_20261120_v2"
metric="$private/agent_learning_20261030/tools/tatqa/870accc41953dcde885aabeb963d94aabdc0fbc3"
extensions="$HOME/wzh/external_research_sources/finance_frontier"
queue="$study/serving/queued_joint_timing_uniform_thermal_v4_k4_isolated_control"
selection="$study/training/scale_4000_v1/fixed_update_extension_v1/ADAPTER_SELECTION_RESULT.json"
budget="$private/.finance_frontier_campus_budget"
pilot=joint_full_timing_tatqa_uniform_steady_k4_control_thermal_pilot300_v1
pilot_label=joint_timing_tatqa_k4_control_cool300_pilot_v1
thermal_args=()
port=34641
if [[ ${FINANCE_K4_BOUNDED_ADMISSION:-0} == 1 ]]; then
    version=2
    thermal_args=(--thermal-bounded-admission)
    if [[ ${FINANCE_K4_CLOUD_AWARE_ADMISSION:-0} == 1 ]]; then
        version=3
        thermal_args+=(--thermal-cloud-aware-admission)
    fi
    pilot="joint_full_timing_tatqa_k4_bounded_thermal_v$version"
    pilot_label="joint_timing_tatqa_k4_bounded_thermal_v$version"
    read -r port <"$queue/$pilot_label/loopback_port"
    [[ $port =~ ^[1-9][0-9]{3,4}$ ]]
    ((port >= 1024 && port <= 65535))
fi
if [[ ${FINANCE_K4_CLOUD_AWARE_ADMISSION:-0} == 1 ]]; then
    [[ ${FINANCE_K4_BOUNDED_ADMISSION:-0} == 1 ]]
fi
pilot_receipt="$study/serving/$pilot_label"
guard="$HOME/wzh/thermal/gb10_thermal_guard.py"
export GB10_THERMAL_GUARD_SCRIPT="$guard" FINANCE_TIMING_LOOPBACK_PORT="$port"
export PYTHONPATH="$extensions/budgetverify-tabfm-deps-v1:$driver:$repo:$repo/src"

[[ $(cat "$queue/$pilot_label/exit.status") == 0 && -s $selection ]]
choices=$("$python" -B - "$selection" "$handoff" <<'PY'
import json
from pathlib import Path
import sys
from benchmark_actions import digest_file

report = Path(sys.argv[1]).resolve(strict=True)
selection = json.loads(report.read_text(encoding='utf-8'))['adapter_selection']
arm = selection['selected_arm']
if arm == 'control' and not sys.argv[2]:
    print(arm)
elif arm in ('new', 'replay') and sys.argv[2]:
    handoff = json.loads(Path(sys.argv[2]).read_text(encoding='utf-8'))
    if (handoff['selected_arm'], handoff['selection'], handoff['selection_sha256']) != (arm, str(report), digest_file(report)):
        raise SystemExit('Calibration handoff differs from the completed TRAIN194 selection')
    calibration = Path(handoff['calibration_run']).resolve(strict=True)
    gate = calibration / 'train_gate.json'
    if gate != Path(handoff['gate']) or digest_file(gate) != handoff['gate_sha256']:
        raise SystemExit('The frozen calibration gate differs from its handoff')
    print(arm, report, handoff['selection_sha256'], calibration, gate, handoff['gate_sha256'], sep='\n')
else:
    raise SystemExit('The selected adapter requires its matching calibration handoff')
PY
)
mapfile -t chosen <<<"$choices"
if [[ ${chosen[0]} == control ]]; then
    adapter=(--joint-preference-adapter control)
    calibration="$study/serving/joint_preference_control_calibration_v1"
    gate="$calibration/train_gate.json"
    contract=(--joint-gate "$gate")
else
    [[ ${#chosen[@]} == 6 && $tatqa != "$pilot" ]]
    adapter=(--selected-fixed-update "${chosen[@]:1}")
    calibration=${chosen[3]}
    gate=${chosen[4]}
    contract=()
fi

resume=("$plot_python" -B "$driver/resume_k4_official.py" --benchmark "$benchmark" --finqa "$finqa" --tatqa "$tatqa"
        --pilot-namespace "$pilot" --pilot-receipt "$pilot_receipt" --port "$port" --thermal-guard "$guard"
        --reference-profile "$calibration/serving_profile.json" --gate "$gate" "${thermal_args[@]}")
if [[ $mode == --check ]]; then
    "${resume[@]}" next
    exit
fi

request="$queue/source_operator_before_official_v3.request"
source_window=0
exec 8<>"$queue/supervisor.lock"
if [[ $label == official_k4_bounded_thermal_v3 && -f $request ]]; then
    source_window=1
else
    flock -n 8
fi
systemctl --user is-active --quiet gb10-thermal-monitor.service
operation="$study/serving/$label"
mkdir -- "$operation"
trap 'rc=$?; printf "%s\n" "$rc" >"$operation/exit.status"' EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
printf '%s\n' "$$" >"$operation/pid"

if [[ $label == official_k4_bounded_thermal_v3 ]]; then
    "${resume[@]}" next >"$operation/verified_after_pilot.txt"
    export_rc=0
    env CUDA_VISIBLE_DEVICES='' OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MPLBACKEND=Agg \
        timeout 90s "$plot_python" -B "$driver/plot_frontiers.py" \
        --joint-pareto "$benchmark/$pilot" --allow-partial --output "$operation/pilot_live" \
        >"$operation/pilot_export.log" 2>&1 8>&- || export_rc=$?
    printf '%s\n' "$export_rc" >"$operation/pilot_export.exit.status"
fi

# The accepted pilot has released its lease. Each source arm takes the same
# lease itself, so give the requested pair its window before taking it below.
if ((source_window)); then
    worker="$HOME/wzh/projects/agents_final_tech_source_diversity_v1"
    expected_worker=679dbdd49255c2069609a38c2accc85a18457a83
    [[ $(<"$request") == "$expected_worker" &&
        $(git -C "$worker" rev-parse HEAD) == "$expected_worker" &&
        -z $(git -C "$worker" status --porcelain --untracked-files=no) ]]
    next=$(<"$operation/verified_after_pilot.txt")
    [[ $next != complete && ! -e $budget/gateway_owner.lock ]]
    mv -T -- "$request" "$operation/source_window.request"
    panel="$study/analysis/semantic_pair_extension_v1/panel"
    source_driver="$worker/research/finance_frontier_pilot/run_joint_compact_gb10.sh"
    rc=0
    for arm in new_source seen_source; do
        for phase in train eval; do
            source_label="source_operator_${arm}_${phase}_v1"
            source_run="$study/serving/$source_label"
            hold="$operation/$source_label.hold.json"
            printf '%s %s\n' "$(date -Iseconds)" "$source_label" >"$operation/status"
            if [[ $phase == train ]]; then
                env -u FINANCE_TIMING_LOOPBACK_PORT bash "$source_driver" "$study" "$panel" "$source_label" \
                    --source-diversity-train "$arm" 8>&- || rc=$?
            else
                "$python" -B "$guard" cooldown --seconds 300 --stable-seconds 180 --nvidia-smi-telemetry \
                    --log "$operation/$source_label.cooldown.jsonl" 8>&-
                env -u FINANCE_TIMING_LOOPBACK_PORT "$python" -B "$guard" supervise --nvidia-smi-telemetry \
                    --log "$operation/$source_label.supervise.jsonl" --hold-file "$hold" -- \
                    bash "$source_driver" "$study" "$panel" "$source_label" --source-diversity-adapter "$arm" 8>&- || rc=$?
            fi
            printf '%s\n' "$rc" >"$operation/$source_label.exit.status"
            if [[ -e $hold || -e $source_run/training.hold.json ]]; then
                exit 75
            fi
            [[ $(cat "$source_run/restore.status") == ready && ! -e $budget/gateway_owner.lock ]]
            ((rc == 0)) || break 2
        done
    done
    printf '%s\n' "$rc" >"$operation/source_window.exit.status"
    if ((rc == 0)); then
        score_rc=0
        env CUDA_VISIBLE_DEVICES='' OMP_NUM_THREADS=1 "$python" -B "$driver/compare_operator_sources.py" "$study" \
            >"$operation/source_comparison.json.part" 2>"$operation/source_comparison.log" 8>&- || score_rc=$?
        if ((score_rc == 0)); then
            mv -T -- "$operation/source_comparison.json.part" "$operation/source_comparison.json"
        fi
        printf '%s\n' "$score_rc" >"$operation/source_comparison.exit.status"
    fi
    "${resume[@]}" next >"$operation/verified_after_source_window.txt"
    flock -n 8
fi

greedy_request="$queue/greedy_gate_train240_v1.request"
if [[ $label == official_k4_bounded_thermal_v3 && ${chosen[0]} == control && -f $greedy_request ]]; then
    greedy_panel="$study/data/greedy_gate_train240_v1"
    greedy_label=control_greedy_train240_v1
    greedy_run="$study/serving/$greedy_label"
    if [[ -s $greedy_panel/source_binding.json && ! -e $greedy_run && ! -e $budget/gateway_owner.lock ]]; then
        mv -T -- "$greedy_request" "$operation/greedy_gate.request"
        printf '%s %s\n' "$(date -Iseconds)" "$greedy_label" >"$operation/status"
        "$python" -B "$guard" cooldown --seconds 300 --stable-seconds 180 --nvidia-smi-telemetry \
            --log "$operation/$greedy_label.cooldown.jsonl" 8>&-
        rc=0
        env -u FINANCE_TIMING_LOOPBACK_PORT -u BUPT_API_KEY "$python" -B "$guard" supervise --nvidia-smi-telemetry \
            --log "$operation/$greedy_label.supervise.jsonl" --hold-file "$operation/$greedy_label.hold.json" -- \
            bash "$driver/run_joint_compact_gb10.sh" "$study" "$greedy_panel" "$greedy_label" \
            --joint-preference-adapter control --n 1 --max-tokens 80 --single-temperature 0 \
            --seed 20261127 --workers 1 8>&- || rc=$?
        printf '%s\n' "$rc" >"$operation/$greedy_label.exit.status"
        [[ ! -e $operation/$greedy_label.hold.json ]] || exit 75
        restore_state=$(cat "$greedy_run/restore.status" 2>/dev/null || true)
        [[ $restore_state != thermal-hold ]] || exit 75
        if [[ $restore_state != ready ]]; then
            # A preflight can fail before taking the model down. Continue only if it is actually serving.
            [[ $rc != 0 ]]
            restored=$(curl -fsS --max-time 3 http://127.0.0.1:8006/v1/models)
            [[ $restored == *qwen38-27b-fp8* ]]
        fi
        [[ ! -e $budget/gateway_owner.lock ]]
        if ((rc == 0)); then
            env CUDA_VISIBLE_DEVICES='' OMP_NUM_THREADS=1 "$python" -B "$driver/compare_greedy_gate_train.py" \
                "$study" "$greedy_run" >"$operation/greedy_gate_comparison.json.part" \
                2>"$operation/greedy_gate_comparison.log" 8>&- || rc=$?
            if ((rc == 0)); then
                mv -T -- "$operation/greedy_gate_comparison.json.part" "$operation/greedy_gate_comparison.json"
            fi
        fi
        printf '%s\n' "$rc" >"$operation/greedy_gate_comparison.exit.status"
    fi
fi

common=(--thermal-guard-script "$guard" --thermal-cooldown-seconds 300 --joint-isolated-actor-slots
        "${thermal_args[@]}"
        --benchmark "$benchmark" --joint-workers 4 --joint-steady-block 32 --retry-bun-startup
        --upstream "$extensions/cascade-routing" --author-deps "$extensions/cascade-router-deps"
        --tabfm-checkpoint "$HOME/wzh/models/hf/tabfm-1.0.0-pytorch" --token-cap 12000000 --prior-charged-tokens 60404610)

load_bupt_gateway_key() {
    if [[ -z ${BUPT_API_KEY:-} ]]; then
        set +x
        set -a
        . "$HOME/.config/jinrong/bupt-api.env" >/dev/null 2>&1
        set +a
    fi
}

overlap_request="$queue/cloud_overlap_trial.request"
if [[ $label == official_k4_bounded_thermal_v3 && ${chosen[0]} == control && -f $overlap_request ]]; then
    trial_repo="$HOME/wzh/projects/agents_final_tech_k4_cloud_overlap_trial_v1"
    trial_namespace=joint_full_timing_tatqa_k4_cloud_overlap_trial_v1
    trial_label=joint_timing_tatqa_k4_cloud_overlap_trial_v1
    trial_receipt="$study/serving/$trial_label"
    trial_driver="$trial_repo/research/finance_frontier_pilot"
    if [[ $(git -C "$trial_repo" rev-parse HEAD) == "$(<"$overlap_request")"
            && -z $(git -C "$trial_repo" status --porcelain)
            && ! -e $benchmark/$trial_namespace && ! -e $trial_receipt && ! -e $budget/gateway_owner.lock ]]; then
        mv -T -- "$overlap_request" "$operation/cloud_overlap_trial.request"
        printf '%s %s\n' "$(date -Iseconds)" "$trial_label" >"$operation/status"
        "$python" -B "$guard" cooldown --seconds 900 --stable-seconds 180 --nvidia-smi-telemetry \
            --log "$operation/$trial_label.pre_setup.jsonl" 8>&-
        load_bupt_gateway_key
        rc=0
        "$python" -B "$guard" supervise --nvidia-smi-telemetry --log "$operation/$trial_label.supervise.jsonl" \
            --hold-file "$operation/$trial_label.hold.json" -- \
            bash "$trial_driver/run_joint_compact_gb10.sh" "$study" "$study/data/official" "$trial_label" \
            --joint-preference-adapter control --joint-timing --joint-gate "$gate" "${common[@]}" \
            --thermal-cloud-overlap --dataset tatqa --namespace "$trial_namespace" --offset 0 --cases 32 \
            --max-posts 256 8>&- || rc=$?
        printf '%s\n' "$rc" >"$operation/$trial_label.exit.status"
        [[ ! -e $operation/$trial_label.hold.json ]] || exit 75
        state=$(cat "$trial_receipt/restore.status" 2>/dev/null || true)
        [[ $state != thermal-hold ]] || exit 75
        if [[ $state != ready ]]; then
            [[ $rc != 0 ]]
            restored=$(curl -fsS --max-time 3 http://127.0.0.1:8006/v1/models)
            [[ $restored == *qwen38-27b-fp8* ]]
        fi
        [[ ! -e $budget/gateway_owner.lock ]]
        if ((rc == 0)); then
            env CUDA_VISIBLE_DEVICES='' OMP_NUM_THREADS=1 PYTHONPATH="$trial_driver:$trial_repo:$trial_repo/src" \
                "$plot_python" -B - "$study" "$benchmark" "$trial_namespace" "$trial_receipt" "$pilot" "$port" "$guard" \
                >"$operation/cloud_overlap_trial.json.part" 2>"$operation/cloud_overlap_trial.log" 8>&- <<'PY' || rc=$?
import json
from pathlib import Path
import sys
from benchmark_actions import digest_file, read_panel
from live_policy_timing import THERMAL_CLOUD_OVERLAP_DUTY
from resume_k4_official import accepted_prefix, read, verify_advance

study, benchmark, namespace, receipt, pilot, port, guard = sys.argv[1:]
study, benchmark, receipt, guard = map(Path, (study, benchmark, receipt, guard))
thermal = {**THERMAL_CLOUD_OVERLAP_DUTY, 'script_sha256': digest_file(guard)}
prefix = accepted_prefix(benchmark, namespace, 'tatqa', read_panel(study / 'data/official', None),
                         f'http://127.0.0.1:{port}/v1', thermal)
verify_advance(prefix, 32, receipt)
trial = read(prefix.root / 'shards' / '00000' / 'collection.json')
prior_shard = benchmark / pilot / 'shards' / '00000'
prior_rows = [json.loads(line) for line in (prior_shard / 'outcomes.jsonl').open()]
if [row['id'] for row in prior_rows] != [row['id'] for row in prefix.rows]:
    raise ValueError('The overlap trial must run the exact pilot questions and order')
print(json.dumps({'scope': 'separate paired-question runs, not a pooled latency estimate',
                  'cases': len(prefix.rows), 'overlap_seconds': trial['cloud_overlap_seconds'],
                  'trial_collection_seconds': trial['collection_wall_seconds'],
                  'v3_collection_seconds': read(prior_shard / 'collection.json')['collection_wall_seconds'],
                  'campus_posts': trial['campus_posts'],
                  'campus_debit_including_unknown': trial['campus_debit_including_unknown']}, indent=2))
PY
            if ((rc == 0)); then
                mv -T -- "$operation/cloud_overlap_trial.json.part" "$operation/cloud_overlap_trial.json"
            fi
        fi
        printf '%s\n' "$rc" >"$operation/cloud_overlap_trial.exit.status"
    fi
fi

while true; do
    next=$("${resume[@]}" next)
    [[ $next != complete ]] || break
    read -r dataset offset count <<<"$next"
    namespace=$finqa
    [[ $dataset != tatqa ]] || namespace=$tatqa
    paired=()
    [[ $count != 64 ]] || paired=(--two-isolated-blocks)
    run_label="${label}_${dataset}_${offset}"
    receipt="$study/serving/$run_label"
    [[ ! -e $budget/gateway_owner.lock && ! -e $receipt ]]
    printf '%s %s %s+%s\n' "$(date -Iseconds)" "$dataset" "$offset" "$count" >"$operation/status"
    "$python" -B "$guard" cooldown --seconds 900 --stable-seconds 180 --nvidia-smi-telemetry \
        --log "$operation/$run_label.pre_setup.jsonl" 8>&-
    [[ ! -e $budget/gateway_owner.lock ]]
    load_bupt_gateway_key
    "$python" -B "$guard" supervise --nvidia-smi-telemetry --log "$operation/$run_label.supervise.jsonl" \
        --hold-file "$operation/$run_label.hold.json" -- \
        bash "$driver/run_joint_compact_gb10.sh" "$study" "$study/data/official" "$run_label" \
        "${adapter[@]}" --joint-timing "${paired[@]}" "${contract[@]}" "${common[@]}" \
        --dataset "$dataset" --namespace "$namespace" --offset "$offset" --cases 32 --max-posts 256 8>&-
    "${resume[@]}" check --dataset "$dataset" --expected-offset "$((offset + count))" --receipt "$receipt"
    timeout 120s nice -n 19 ionice -c 3 "$python" -B "$main/research/finance_frontier_pilot/compact_timing_caches.py" \
        --namespace "$benchmark/$namespace" --from-offset "$offset" --apply 8>&-
done

"$plot_python" -B "$driver/plot_frontiers.py" --joint-pareto "$benchmark/$finqa" "$benchmark/$tatqa" \
    --output "$operation/official_live"
for suffix in _pareto.tsv _pareto_paired.tsv _pareto.pdf _pareto.png; do
    test -s "$operation/official_live$suffix"
done
"$python" -B "$driver/joint_risk_replay.py" --benchmark "$benchmark" --finqa "$benchmark/$finqa" \
    --tatqa "$benchmark/$tatqa" --gate "$gate" --serving-profile "$calibration/serving_profile.json" \
    --metric-dir "$metric" --output "$operation/official_live_risk.json"
printf '%s complete\n' "$(date -Iseconds)" >"$operation/status"
