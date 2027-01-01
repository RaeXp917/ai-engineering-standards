"""Translate Codex hooks into observations without returning approval decisions."""
import watchdog


EVENTS = {
    "SessionStart": "IDLE", "SessionEnd": "CANCELLED", "UserPromptSubmit": "RUNNING",
    "Stop": "COMPLETED", "Interrupt": "CANCELLED", "PreModelRequest": "RUNNING",
    "PreToolUse": "RUNNING", "PostToolUse": "COMPLETED", "PermissionRequest": "WAITING_PERMISSION",
}
MODEL_RESULTS = {"completed": "COMPLETED", "failed": "FAILED", "cancelled": "CANCELLED"}


def observe(data: dict) -> None:
    event = watchdog.string(data, "hook_event_name")
    tool = watchdog.string(data, "tool_name").lower()
    key = operation = None
    state = EVENTS.get(event)
    if event == "PostModelRequest":
        state = MODEL_RESULTS.get(watchdog.string(data, "status"))
        key, operation = "model-request", "model"
    elif event == "PreModelRequest":
        key, operation = "model-request", "model"
    elif event in {"SessionStart", "SessionEnd", "Stop", "Interrupt", "UserPromptSubmit"}:
        key, operation = "turn", "model"
    elif event == "PreToolUse" and tool in watchdog.INPUT_TOOLS:
        state, operation = "WAITING_INPUT", "input"
    elif event == "PostToolUse":
        response = data.get("tool_response")
        if isinstance(response, dict) and (response.get("is_error") is True or
                type(response.get("exit_code")) is int and response["exit_code"] != 0):
            state = "FAILED"
        if tool in watchdog.INPUT_TOOLS:
            operation = "input"
    if state:
        watchdog.observe_hook("codex", data, state, key=key, operation=operation,
                              match_wait=event == "PostToolUse")


if __name__ == "__main__":
    observe(watchdog.read_payload())
