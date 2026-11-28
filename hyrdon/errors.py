"""Ошибки языка Hyrdon."""


class HyrdonError(Exception):
    """Базовая ошибка Hyrdon."""

    def __init__(self, message, line=None):
        super().__init__(message)
        self.message = message
        self.line = line
        self.frames = []

    def __str__(self):
        return self.message


class HyrdonSyntaxError(HyrdonError):
    """Синтаксическая ошибка."""

    def __init__(self, message, line=None, col=None):
        super().__init__(message, line)
        self.col = col


class HyrdonRuntimeError(HyrdonError):
    """Ошибка выполнения."""

    pass


class ReturnSignal(Exception):
    def __init__(self, value):
        self.value = value


class BreakSignal(Exception):
    pass


class ContinueSignal(Exception):
    pass
