"""Run an allowlisted cloud group while a local group waits for cooling."""

from collections import deque
from subprocess import SubprocessError
from time import monotonic


COOLDOWN_CLOUD_PRIORITY = {'qwen-first': 0, 'ds-first': 1, 'deepseek-direct': 2}


def bounded_interleaved_arms(pool, block, order, measure, workers, campus_lock, thermal_check, group_size,
                             *, steady_arm, cloud_policies):
    """Return timed arm results in frozen policy order, including a failed prefix."""
    if not 1 <= group_size <= workers <= 4 or len(set(order)) != len(order):
        raise ValueError('Expected distinct policies and at most four isolated actor slots')
    cloud_policies = frozenset(cloud_policies)
    starts = range(0, len(block), group_size)
    pending_cloud = deque((policy, start) for policy in order if policy in cloud_policies for start in starts)
    measured = {policy: {} for policy in order}
    groups = {policy: [] for policy in order}
    wall = dict.fromkeys(order, 0.0)
    guard_failures = {}
    failed = False

    def run_group(policy, start, admission):
        nonlocal failed
        group = block[start:start + group_size]
        begin = monotonic()
        results = steady_arm(pool, group, policy, measure, workers, campus_lock)
        end = monotonic()
        for index, item in results.items():
            record = item[0]
            if policy in cloud_policies and record.get('local_call_cost', {}).get('calls') != 0:
                record['status'] = 'incomplete_error'
                record['failure_type'] = 'UnexpectedLocalCallInCloudGroup'
                item = (record, None, None)
            measured[policy][start + index] = item
            if record['status'] != 'complete':
                failed = True
        if len(results) != len(group):
            failed = True
        wall[policy] += end - begin
        groups[policy].append({
            **admission, 'rows': len(group), 'group_offset': start,
            'group_started_monotonic': begin, 'group_finished_monotonic': end,
        })
        return begin, end

    def fill_cloud(admission):
        if failed or not pending_cloud:
            return None
        # Prefer the longer measured cloud routes inside cooling windows.
        _, index = min(
            (COOLDOWN_CLOUD_PRIORITY.get(policy, len(COOLDOWN_CLOUD_PRIORITY)), index)
            for index, (policy, _) in enumerate(pending_cloud)
        )
        policy, start = pending_cloud[index]
        del pending_cloud[index]
        begin, end = run_group(policy, start, admission)
        return {'cloud_policy': policy, 'cloud_group_offset': start,
                'cloud_started_monotonic': begin, 'cloud_finished_monotonic': end}

    def admit_group(policy, start, *, allow_overlap=False):
        nonlocal failed
        check_started = monotonic()
        try:
            if allow_overlap and pending_cloud:
                admission = thermal_check(policy, during_cooldown=fill_cloud)
            else:
                admission = thermal_check(policy)
        except (OSError, RuntimeError, SubprocessError, ValueError, KeyError) as error:
            guard_failures[policy] = (type(error).__name__, monotonic() - check_started)
            failed = True
            return
        if not failed:
            run_group(policy, start, admission)

    local_groups = ((policy, start) for policy in order if policy not in cloud_policies for start in starts)
    for policy, start in local_groups:
        if failed:
            break
        admit_group(policy, start, allow_overlap=True)
    while pending_cloud and not failed:
        admit_group(*pending_cloud.popleft())

    output = {}
    for policy in order:
        receipts = groups[policy]
        if not receipts and policy not in guard_failures:
            continue
        boundary = {
            **({key: receipts[0][key] for key in ('thermal_cooldown_reason', 'thermal_cooldown_seconds',
                                                  'elapsed_cooldown_skipped') if key in receipts[0]}
               if receipts else {}),
            'thermal_wait_seconds': sum(group['thermal_wait_seconds'] for group in receipts),
            'thermal_groups': receipts,
        }
        if policy in guard_failures:
            name, duration = guard_failures[policy]
            boundary['thermal_guard_error'] = name
            boundary['thermal_wait_seconds'] += duration
        output[policy] = measured[policy], wall[policy], boundary
    return output
