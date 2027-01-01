"""Translate Claude Code hooks into passive execution observations."""
import watchdog


EVENTS = {
    "SessionStart": "IDLE", "SessionEnd": "CANCELLED", "UserPromptSubmit": "RUNNING",
    "Stop": "COMPLETED", "StopFailure": "FAILED", "Interrupt": "CANCELLED", "MessageDisplay": "PROGRESS",
    "PreToolUse": "RUNNING", "PostToolUse": "COMPLETED", "PostToolUseFailure": "FAILED",
    "PermissionRequest": "WAITING_PERMISSION", "PermissionDenied": "CANCELLED",
    "Elicitation": "WAITING_INPUT", "ElicitationResult": "COMPLETED",
}
NOTIFICATIONS = {"permission_prompt": "WAITING_PERMISSION", "elicitation_dialog": "WAITING_INPUT",
                 "elicitation_url_dialog": "WAITING_INPUT", "agent_needs_input": "WAITING_INPUT",
                 "elicitation_complete": "COMPLETED", "elicitation_response": "COMPLETED"}


def observe(data: dict) -> None:
    event = watchdog.string(data, "hook_event_name")
    tool = watchdog.string(data, "tool_name").lower()
    operation = key = None
    match_wait = fallback = False
    if event == "Notification":
        notification = watchdog.string(data, "notification_type")
        state = NOTIFICATIONS.get(notification)
        key = "notification:" + notification
        fallback = state in watchdog.WAITING
        match_wait = state == "COMPLETED"
        if match_wait:
            operation = "input"
    elif event in {"Elicitation", "ElicitationResult"}:
        state = EVENTS[event]
        key = "elicitation:" + (watchdog.string(data, "elicitation_id") or watchdog.string(data, "mcp_server_name"))
        operation = "input"
    elif event in {"PreToolUse", "PermissionRequest"} and tool in watchdog.INPUT_TOOLS:
        state = "WAITING_INPUT"
        operation = "input"
    else:
        state = EVENTS.get(event)
        if event in {"UserPromptSubmit", "Stop", "StopFailure", "SessionStart", "SessionEnd", "Interrupt",
                     "MessageDisplay"}:
            key, operation = "turn", "model"
        if event in {"PostToolUse", "PostToolUseFailure", "PermissionDenied"}:
            if tool in watchdog.INPUT_TOOLS:
                operation = "input"
            match_wait = True
        if event == "PostToolUseFailure" and data.get("is_interrupt") is True:
            state = "CANCELLED"
    if state:
        watchdog.observe_hook("claude-code", data, state, key=key, operation=operation,
                              fallback=fallback, match_wait=match_wait)


if __name__ == "__main__":
    observe(watchdog.read_payload())
