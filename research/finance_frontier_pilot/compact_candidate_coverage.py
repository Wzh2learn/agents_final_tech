"""Gold-assisted diagnostic of archived TRAIN n=4 candidates."""

from collections import Counter

from compact_consensus import grade_choices
from scoring import score, tatqa


def candidate_coverage(row, decision, gold, metric_dir):
    """Compare submitted candidates with an oracle that can only change TAT-QA scale.

    Scale names use the scorer's convention, with an empty string meaning none.
    A miss under every scale applies only to these submissions and their fixed
    table scopes. The diagnostic does not validate formula or operand semantics.
    """
    dataset = row['dataset']
    samples = decision['samples']
    if dataset not in ('finqa', 'tatqa') or [sample['index'] for sample in samples] != list(range(4)):
        raise ValueError('Expected the four ordered native FinQA or TAT-QA candidates')

    statuses = [sample['status'] for sample in samples]
    if any(status not in {'executed', 'unexecutable', 'not_delivered'} for status in statuses):
        raise ValueError('Unexpected native candidate status')
    votes = Counter(tuple(sample['vote_key']) for sample in samples if sample['status'] == 'executed')
    support = max(votes.values(), default=0)
    if (sum(votes.values()) != decision['executed_n'] or support != decision['vote_support']
            or support / 4 != decision['vote_share']):
        raise ValueError('Archived vote summary differs from the native candidate statuses')

    native = grade_choices(row, decision, gold, metric_dir)['correct_by_index']
    strict = [index for index, correct in enumerate(native) if correct]
    passing = None
    if dataset == 'tatqa':
        passing = []
        for sample, correct in zip(samples, native, strict=True):
            submission = sample.get('submission')
            hits = []
            if sample['status'] != 'not_delivered' and submission and submission['program']:
                projected = {**row, 'table': sample['table_projection']} if 'table_projection' in sample else row
                for scale in tatqa.SCALES:
                    graded = score(projected, {**submission, 'scale': scale}, metric_dir=metric_dir, gold=gold)
                    if graded['strict'] and graded['executable']:
                        hits.append(scale)
            if (submission is not None and submission['scale'] in tatqa.SCALES
                    and (submission['scale'] in hits) != correct):
                raise ValueError('Native score differs from rescoring the submitted scale')
            passing.append(hits)

    upper = strict.copy() if passing is None else [index for index, hits in enumerate(passing) if hits]
    return {
        'status_by_index': statuses,
        'strict_correct_indices': strict,
        'passing_scales_by_index': passing,
        'scale_only_recoverable_indices': [index for index in upper if not native[index]],
        'upper_bound_correct_indices': upper,
        'all_agree': support == 4,
        'unanimous_outside_scale_bound': support == 4 and not upper,
    }
