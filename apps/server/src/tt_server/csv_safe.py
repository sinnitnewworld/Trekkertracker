"""CSV cells that a spreadsheet can't run as formulas (VAPT F11).

Excel, LibreOffice and Google Sheets treat a cell starting with = + - @ (or a tab or carriage return before one) as a
formula. Exported text can come from other people (labels, booking references, notes), so such cells get a leading
apostrophe, which spreadsheets show as plain text. Numbers stay numbers.
"""
_FORMULA_START = ("=", "+", "-", "@", "\t", "\r")


def cell(value):
    if isinstance(value, str) and value.startswith(_FORMULA_START):
        return "'" + value
    return value


def row(values):
    return [cell(v) for v in values]


def record(d: dict) -> dict:
    return {k: cell(v) for k, v in d.items()}
