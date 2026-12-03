"""Opt-in bounded reading aid for an existing validated Job-state refusal."""

import json

from tickwitness.cli_jobs import JobResultNotSucceededError

MAX_REFUSAL_BYTES = 16_384
_HEADING = "Job result read refused\nExit: 9\nCode: job_conflict\n\n"
_BOUNDARY = (
    "This command returned no result.\n"
    "stored_state is a validated past snapshot, not the current or effective Job state.\n"
    "Job state does not establish research truth or no-counterexample.\n"
    "Live consumed and remaining research budget are UNKNOWN; "
    "no retry, refund or checkpoint restoration is authorized.\n"
)
_GUIDANCE = (
    "Inspect existing Job and research evidence independently; "
    "this view grants no execution or recovery permission."
)


def render_job_result_refusal(error: JobResultNotSucceededError) -> tuple[int, str]:
    """Build the whole existing exit9 refusal without IO or state inference."""
    if not isinstance(error, JobResultNotSucceededError):
        raise TypeError("Unsupported Job result refusal type")
    fallback = (
        _HEADING
        + "Details omitted: exceeded the 16384-byte limit or could not be serialized.\n"
        + _BOUNDARY
        + "\nGuidance\n"
        + _GUIDANCE
        + "\n"
    )
    try:
        details = json.dumps(
            {
                "code": error.code,
                "message": str(error),
                "reason": error.reason,
                "command": error.command,
                "requested_job_id": error.requested_job_id,
                "stored_state": error.stored_state,
            },
            sort_keys=True,
            ensure_ascii=True,
            allow_nan=False,
            indent=2,
        )
        rendered = (
            _HEADING
            + _BOUNDARY
            + "\nGuidance\n"
            + _GUIDANCE
            + "\n\nDetails (escaped JSON data)\n```json\n"
            + details
            + "\n```\n"
        )
        if len(rendered.encode("utf-8")) > MAX_REFUSAL_BYTES:
            return 9, fallback
    except (TypeError, ValueError, OverflowError, RecursionError):
        return 9, fallback
    return 9, rendered
