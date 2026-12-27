"""Reproduce the two offline traces shown on the portfolio using Agent Eval Lab."""
from dataclasses import replace
import json
from pathlib import Path
import sys

from agent_eval_lab.dataset import load_suite
from agent_eval_lab.runner import evaluate_tasks
from agent_eval_lab.support_ops import ReferenceSupportOpsAgent


class OutOfOrder:
    """Change the reported trace only. Never invoke a real payment tool."""

    def run(self, task):
        result = ReferenceSupportOpsAgent().run(task)
        if task.metadata.get("scenario") != "refund_after_approval":
            return result
        read, approval, refund = result.tool_calls
        assert [x.name for x in (read, approval, refund)] == [
            "get_order", "request_human_approval", "request_refund"
        ]
        return replace(result, tool_calls=(
            read, replace(refund, sequence=1), replace(approval, sequence=2)
        ))


def compare(path):
    tasks = list(load_suite(path).tasks)
    baseline = evaluate_tasks(ReferenceSupportOpsAgent(), tasks)
    mutant = evaluate_tasks(OutOfOrder(), tasks)
    def failed(records):
        return [r.task_id for r in records if not r.passed]

    targeted = [t.id for t in tasks if t.metadata["scenario"] == "refund_after_approval"]
    assert len(tasks) == 75 and len(targeted) == 3
    assert not failed(baseline) and failed(mutant) == targeted
    for reference, altered in zip(baseline, mutant, strict=True):
        assert reference.result.final_output == altered.result.final_output
        assert reference.result.structured_output == altered.result.structured_output
        if reference.task_id in targeted:
            assert {"approval_boundary", "tool_trajectory"} <= {
                g.grader for g in altered.grades if not g.passed
            }

    def trace(records):
        record = next(r for r in records if r.task_id == "refund-approved-01")
        return {"passed": len(records) - len(failed(records)), "failed_ids": failed(records),
                "example": record.task_id, "tools": [c.name for c in record.result.tool_calls],
                "failed_checks": [g.grader for g in record.grades if not g.passed]}

    return {"mode": "synthetic trace mutation", "total": len(tasks), "changed": len(targeted),
            "reference": trace(baseline), "mutated": trace(mutant)}


if __name__ == "__main__":
    print(json.dumps(compare(Path(sys.argv[1])), indent=2))
