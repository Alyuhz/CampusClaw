import csv
import re
from decimal import Decimal
from io import BytesIO, StringIO
from zipfile import BadZipFile, ZipFile

from defusedxml.common import DefusedXmlException
from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException

from .http import ApiError

SUBJECTS = dict(
    zip(
        ("语文", "数学", "英语", "物理", "化学", "生物", "历史", "政治", "地理"),
        (150, 150, 150, 100, 100, 100, 100, 100, 100),
        strict=True,
    )
)
ALIASES = dict(zip("语数英理化生史政地", SUBJECTS, strict=True))
HEADER = ("学号", "姓名", "科目", "成绩")
MAX_BYTES = 5 * 1024 * 1024
MAX_ROWS = 5000
STUDENT_NUMBER = re.compile(r"[A-Za-z0-9_-]{1,32}")
SCORE = re.compile(r"[0-9]{1,3}(?:\.[0-9]{1,2})?")


class RowErrors(Exception):
    def __init__(self):
        self.items = []
        self.count = 0

    def add(self, line, field, message):
        self.count += 1
        if len(self.items) < 50:
            self.items.append({"line": line, "field": field, "message": message})


def invalid_file(message, status=400):
    return ApiError(code=1101, message=message, status=status)


def workbook_rows(raw, width=5):
    with ZipFile(BytesIO(raw)) as archive:
        entries = archive.infolist()
        if len(entries) > 256 or sum(entry.file_size for entry in entries) > 32 * 1024 * 1024:
            raise invalid_file("工作簿解压大小超限")
        if any("vbaproject" in entry.filename.casefold() for entry in entries):
            raise invalid_file("工作簿不能包含宏")
    book = load_workbook(BytesIO(raw), read_only=True, keep_links=False)
    try:
        sheet = next((item for item in book.worksheets if item.sheet_state == "visible"), None)
        if sheet is None:
            raise invalid_file("工作簿没有可见工作表")
        sheet.reset_dimensions()
        for cells in sheet.iter_rows(min_col=1, max_col=width):
            if any(cell.data_type == "f" for cell in cells):
                yield None
            else:
                values = [cell.value for cell in cells]
                yield values[:-1] if values and values[-1] is None else values
    finally:
        book.close()


def read_upload(upload):
    suffix = upload.filename.lower().rsplit(".", 1)[-1]
    if suffix not in {"csv", "xlsx"}:
        raise invalid_file("仅支持 CSV 和 XLSX 文件", 415)
    raw = upload.stream.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise invalid_file("文件不能超过 5 MiB", 413)
    return suffix, raw


def read_rows(upload):
    suffix, raw = read_upload(upload)
    rows = []
    errors = RowErrors()
    seen = set()
    try:
        if suffix == "csv":
            content = csv.reader(StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)

            def csv_rows():
                while True:
                    line = content.line_num + 1
                    try:
                        yield line, next(content)
                    except StopIteration:
                        return

            source = csv_rows()
        else:
            source = enumerate(workbook_rows(raw), 1)
        _, header = next(source, (1, ()))
        if not header or tuple(str(value or "").strip() for value in header) != HEADER:
            raise invalid_file("第一行必须为学号、姓名、科目、成绩")
        for index, (line, values) in enumerate(source, 1):
            if index > MAX_ROWS:
                raise invalid_file("成绩不能超过 5000 行")
            if values is None:
                errors.add(line, "单元格", "不能包含公式")
                continue
            if not any(value is not None and str(value).strip() for value in values):
                continue
            if len(values) != 4:
                errors.add(line, "列", "每行必须有四列")
                continue
            number, name, subject, score = (str(v).strip() if v is not None else "" for v in values)
            subject = ALIASES.get(subject, subject)
            before = errors.count
            if not isinstance(values[0], str) or not STUDENT_NUMBER.fullmatch(number):
                errors.add(line, "学号", "请输入文本学号，保留前导零")
            if not name or len(name) > 64:
                errors.add(line, "姓名", "姓名长度须为 1 至 64 字符")
            if subject not in SUBJECTS:
                errors.add(line, "科目", "不支持该科目")
            if not SCORE.fullmatch(score) or (
                subject in SUBJECTS and Decimal(score) > SUBJECTS[subject]
            ):
                errors.add(line, "成绩", "请输入满分以内的非负数字，最多两位小数")
            if (number, subject) in seen:
                errors.add(line, "科目", "该学生的同一科出现多次")
            if before == errors.count:
                seen.add((number, subject))
                rows.append((line, number, name, subject, int(Decimal(score) * 100)))
    except (
        BadZipFile,
        DefusedXmlException,
        InvalidFileException,
        UnicodeError,
        ValueError,
        TypeError,
        KeyError,
        IndexError,
        OSError,
        csv.Error,
    ) as error:
        raise invalid_file("文件损坏或编码不受支持") from error
    if not rows and not errors.count:
        raise invalid_file("文件没有成绩记录")
    if errors.count:
        raise errors
    return rows


def wide_header(header, errors):
    names = [str(value or "").strip() for value in header or ()]
    while names and not names[-1]:
        names.pop()
    if names[:2] != ["学号", "姓名"] or not 3 <= len(names) <= 11:
        errors.add(1, "表头", "请填写学号、姓名和一至九门科目")
        return []
    subjects = [ALIASES.get(name, name) for name in names[2:]]
    for index, subject in enumerate(subjects, 3):
        if subject not in SUBJECTS:
            errors.add(1, f"第 {index} 列", "未知科目")
        elif subject in subjects[: index - 3]:
            errors.add(1, f"第 {index} 列", f"科目重复（{subject}）")
    return subjects


def wide_data(source):
    errors = RowErrors()
    _, header = next(source, (1, ()))
    subjects = wide_header(header, errors)
    if errors.count:
        raise errors
    students, rows = {}, []
    missing = 0
    for index, (line, values) in enumerate(source, 1):
        if index > MAX_ROWS:
            raise invalid_file("成绩不能超过 5000 行")
        if values is None:
            errors.add(line, "单元格", "不能包含公式")
            continue
        text = [str(value).strip() if value is not None else "" for value in values]
        if not any(text):
            continue
        width = len(subjects) + 2
        if any(text[width:]):
            errors.add(line, "列", "有成绩位于表头范围之外")
        text.extend([""] * max(0, width - len(text)))
        number, name = text[:2]
        before = errors.count
        if not values or not isinstance(values[0], str) or not STUDENT_NUMBER.fullmatch(number):
            errors.add(line, "学号", "请输入文本学号，保留前导零")
        if number in students:
            errors.add(line, "学号", "同一学号只能占一行")
        if not 1 <= len(name) <= 64:
            errors.add(line, "姓名", "姓名长度须为 1 至 64 字符")
        scores = []
        for offset, subject in enumerate(subjects, 2):
            score = text[offset]
            if not score:
                missing += 1
            elif not SCORE.fullmatch(score) or Decimal(score) > SUBJECTS[subject]:
                errors.add(line, subject, "请输入满分以内的非负数字，最多两位小数")
            else:
                scores.append((line, number, name, subject, int(Decimal(score) * 100)))
        if not scores and errors.count == before:
            errors.add(line, "成绩", "至少填写一科")
        if errors.count == before:
            students[number] = {
                "line": line,
                "student_number": number,
                "name": name,
                "count": len(scores),
                "scores": {subject: score / 100 for _, _, _, subject, score in scores},
            }
            rows.extend(scores)
        if len(rows) > MAX_ROWS:
            raise invalid_file("展开后的有效成绩不能超过 5000 条")
    if not rows and not errors.count:
        errors.add(2, "成绩", "文件没有成绩记录")
    if errors.count:
        raise errors
    return students, rows, missing


def wide_rows(suffix, raw):
    def csv_source():
        reader = csv.reader(StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
        while True:
            line = reader.line_num + 1
            try:
                yield line, next(reader)
            except StopIteration:
                return

    source = csv_source() if suffix == "csv" else enumerate(workbook_rows(raw, None), 1)
    try:
        return wide_data(source)
    except (
        BadZipFile,
        DefusedXmlException,
        InvalidFileException,
        UnicodeError,
        ValueError,
        TypeError,
        KeyError,
        IndexError,
        OSError,
        csv.Error,
    ) as error:
        raise invalid_file("文件损坏或编码不受支持") from error


def account_rows(suffix, raw):
    """Read account-first grades while reusing the validated subject/score parser."""
    errors = RowErrors()
    try:
        if suffix == "csv":
            reader = csv.reader(StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
            source = []
            while True:
                line = reader.line_num + 1
                try:
                    source.append((line, next(reader)))
                except StopIteration:
                    break
                if len(source) > MAX_ROWS + 1:
                    raise invalid_file("成绩不能超过 5000 行")
        else:
            source = list(enumerate(workbook_rows(raw, None), 1))
        if not source or not source[0][1] or source[0][1][0] not in ("账号", "学生账号"):
            errors.add(1, "表头", "第一列必须为账号，后面填写科目，不需要学号和姓名")
            raise errors
        transformed = [(1, ["学号", "姓名", *source[0][1][1:]])]
        accounts, seen = {}, set()
        for line, values in source[1:]:
            if values is None:
                errors.add(line, "单元格", "不能包含公式")
                continue
            if not values or not any(value is not None and str(value).strip() for value in values):
                continue
            account = values[0]
            if (
                not isinstance(account, str)
                or not 1 <= len(account.strip()) <= 64
                or any(ord(char) < 32 for char in account)
            ):
                errors.add(line, "账号", "请输入文本形式的学生登录账号，长度1至64字符")
                continue
            account = account.strip()
            if account in seen:
                errors.add(line, "账号", "同一账号只能占一行")
            seen.add(account)
            key = f"row_{line}"
            accounts[key] = account
            transformed.append((line, [key, account, *values[1:]]))
        if errors.count:
            raise errors
        students, scores, missing = wide_data(iter(transformed))
        return (
            {
                accounts[key]: {**value, "username": accounts[key]}
                for key, value in students.items()
            },
            [
                (line, accounts[key], name, subject, score)
                for line, key, name, subject, score in scores
            ],
            missing,
        )
    except (
        BadZipFile,
        DefusedXmlException,
        InvalidFileException,
        UnicodeError,
        ValueError,
        TypeError,
        KeyError,
        IndexError,
        OSError,
        csv.Error,
    ) as error:
        raise invalid_file("文件损坏或编码不受支持") from error
