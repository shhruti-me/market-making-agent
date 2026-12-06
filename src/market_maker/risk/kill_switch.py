class KillSwitch:
    def __init__(self, enabled: bool = False, reason: str | None = None) -> None:
        self._active = enabled
        self._reason = reason or ("CONFIG_ENABLED" if enabled else None)

    @property
    def is_active(self) -> bool:
        return self._active

    @property
    def reason(self) -> str | None:
        return self._reason

    def trigger(self, reason: str = "MANUAL_TRIGGER") -> None:
        self._active = True
        self._reason = reason

    def reset(self) -> None:
        self._active = False
        self._reason = None
