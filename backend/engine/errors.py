"""Исключения вычислительного ядра SynVer."""


class ModelError(Exception):
    """Ошибка в тексте модели (лексическая, синтаксическая или семантическая)."""

    def __init__(self, message, line=0, col=0):
        super().__init__(message)
        self.message = message
        self.line = line
        self.col = col

    def to_dict(self):
        return {"line": self.line, "col": self.col, "message": self.message}

    def __str__(self):
        if self.line:
            return f"строка {self.line}, столбец {self.col}: {self.message}"
        return self.message


class ModelRuntimeError(Exception):
    """Ошибка при выполнении модели (значение вне диапазона, деление на ноль)."""


class LimitExceeded(Exception):
    """Превышен лимит числа состояний или времени."""

    def __init__(self, reason):
        super().__init__(reason)
        self.reason = reason  # "states" | "timeout"
