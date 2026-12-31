"""Pure-stdlib YAML 1.2 subset parser for consistent behavior across environments."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any


class YamlParseError(ValueError):
    """Raised when YAML input cannot be parsed."""


_INT_RE = re.compile(r"^[+-]?(?:0|[1-9][0-9]*)$")
_FLOAT_RE = re.compile(
    r"^[+-]?(?:(?:[0-9]+\.[0-9]*|\.[0-9]+)(?:[eE][+-]?[0-9]+)?|[0-9]+[eE][+-]?[0-9]+)$"
)
_BLOCK_INDICATOR_RE = re.compile(r"^([|>])([+-]?[1-9]?|[1-9]?[+-]?)$")


def load_yaml_file(path: str | Path) -> Any:
    text = Path(path).read_text(encoding="utf-8")
    return load_yaml(text, source=str(path))


def load_yaml(text: str, source: str = "<string>") -> Any:
    return parse_yaml_lite(text, source=source)


def parse_yaml_lite(text: str, source: str = "<string>") -> Any:
    """Parse a YAML 1.2 subset using only Python standard library features."""
    if text.startswith("\ufeff"):
        text = text[1:]
    raw_lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    tokens: list[tuple[int, int, str, bool]] = []
    for idx, raw in enumerate(raw_lines, start=1):
        leading_ws_len = len(raw) - len(raw.lstrip(" \t"))
        has_tab = "\t" in raw[:leading_ws_len]
        stripped = _strip_comment(raw)
        if not stripped.strip():
            continue
        content = stripped.strip()
        if content in ("---", "..."):
            continue
        indent = len(raw) - len(raw.lstrip(" "))
        tokens.append((idx, indent, stripped.lstrip(" \t"), has_tab))

    if not tokens:
        return None
    parser = _LiteParser(raw_lines, tokens, source)
    value, next_pos = parser.parse_node(0, tokens[0][1])
    if next_pos < len(tokens):
        line_no, _, content, _ = tokens[next_pos]
        raise YamlParseError(f"{source}:{line_no}: unexpected trailing content: {content!r}")
    return value


class _LiteParser:
    def __init__(self, raw_lines: list[str], tokens: list[tuple[int, int, str, bool]], source: str) -> None:
        self.raw_lines = raw_lines
        self.tokens = tokens
        self.source = source

    def _assert_no_leading_tab(self, pos: int) -> None:
        line_no, _, _, has_tab = self.tokens[pos]
        if has_tab:
            raise YamlParseError(f"{self.source}:{line_no}: tabs are not allowed for indentation")

    def _next_raw_line_index(self, token_pos: int) -> int:
        return self.tokens[token_pos][0]

    def _parse_block_scalar(self, start_raw_idx: int, parent_indent: int, indicator: str) -> tuple[str, int]:
        style = indicator[0]
        rest = indicator[1:]
        chomp = ""
        explicit_indent: int | None = None
        for ch in rest:
            if ch in ("-", "+"):
                chomp = ch
            elif ch.isdigit():
                explicit_indent = int(ch)

        content_indent: int | None = (parent_indent + explicit_indent) if explicit_indent else None
        collected: list[str] = []
        raw_idx = start_raw_idx
        while raw_idx < len(self.raw_lines):
            raw = self.raw_lines[raw_idx]
            if not raw.strip():
                collected.append("")
                raw_idx += 1
                continue
            space_indent = len(raw) - len(raw.lstrip(" "))
            starts_with_tab = raw.startswith("\t")
            if content_indent is None:
                if starts_with_tab and parent_indent == 0:
                    content_indent = 0
                elif space_indent <= parent_indent:
                    break
                else:
                    content_indent = space_indent
            elif space_indent < content_indent:
                break
            collected.append(raw[content_indent:])
            raw_idx += 1

        trailing_empties = 0
        while collected and collected[-1] == "":
            collected.pop()
            trailing_empties += 1

        if style == "|":
            body = "\n".join(collected)
        else:
            parts: list[str] = []
            for i, line in enumerate(collected):
                if i == 0:
                    parts.append(line)
                elif line == "":
                    parts.append("\n")
                elif collected[i - 1] == "":
                    parts.append(line)
                else:
                    parts.append(" " + line)
            body = "".join(parts)

        if chomp == "-":
            result = body
        elif chomp == "+":
            result = body + ("\n" * (1 + trailing_empties) if collected else "\n" * trailing_empties)
        else:
            result = (body + "\n") if collected else ""

        return result, raw_idx + 1

    def _skip_tokens_before_line(self, pos: int, resume_line_1based: int) -> int:
        while pos < len(self.tokens) and self.tokens[pos][0] < resume_line_1based:
            pos += 1
        return pos

    def parse_node(self, pos: int, min_indent: int) -> tuple[Any, int]:
        self._assert_no_leading_tab(pos)
        line_no, indent, content, _ = self.tokens[pos]
        if indent < min_indent:
            raise YamlParseError(f"{self.source}:{line_no}: unexpected indentation")
        if _is_sequence_item(content):
            return self.parse_sequence(pos, indent)
        if _split_mapping_entry(content) is not None:
            return self.parse_mapping(pos, indent)
        if content[0] in "[{":
            return _parse_flow_value(content, f"{self.source}:{line_no}"), pos + 1
        return _parse_scalar(content, f"{self.source}:{line_no}"), pos + 1

    def parse_sequence(self, pos: int, seq_indent: int) -> tuple[list[Any], int]:
        items: list[Any] = []
        while pos < len(self.tokens):
            self._assert_no_leading_tab(pos)
            line_no, indent, content, _ = self.tokens[pos]
            if indent < seq_indent:
                break
            if indent > seq_indent:
                raise YamlParseError(f"{self.source}:{line_no}: unexpected sequence indentation")
            if not _is_sequence_item(content):
                break

            after_dash_raw = content[1:]
            ws_len = len(after_dash_raw) - len(after_dash_raw.lstrip(" "))
            after_dash = after_dash_raw.lstrip(" ")

            if not after_dash:
                pos += 1
                if pos < len(self.tokens) and self.tokens[pos][1] > seq_indent:
                    val, pos = self.parse_node(pos, seq_indent + 1)
                    items.append(val)
                else:
                    items.append(None)
                continue

            if _BLOCK_INDICATOR_RE.match(after_dash):
                val, resume_line = self._parse_block_scalar(
                    self._next_raw_line_index(pos), seq_indent, after_dash
                )
                items.append(val)
                pos = self._skip_tokens_before_line(pos + 1, resume_line)
                continue

            kv = _split_mapping_entry(after_dash)
            if kv is not None:
                entry_indent = seq_indent + 1 + ws_len
                val, pos = self._parse_inline_sequence_mapping(pos, seq_indent, entry_indent, kv)
                items.append(val)
                continue

            if after_dash[0] in "[{":
                items.append(_parse_flow_value(after_dash, f"{self.source}:{line_no}"))
                pos += 1
                continue

            items.append(_parse_scalar(after_dash, f"{self.source}:{line_no}"))
            pos += 1
        return items, pos

    def _parse_inline_sequence_mapping(
        self,
        pos: int,
        seq_indent: int,
        entry_indent: int,
        first_kv: tuple[str, str],
    ) -> tuple[dict[str, Any], int]:
        line_no = self.tokens[pos][0]
        mapping: dict[str, Any] = {}
        key = _parse_key(first_kv[0], f"{self.source}:{line_no}")
        raw_val = first_kv[1]
        val, pos = self._parse_mapping_value(pos, entry_indent, raw_val)
        mapping[key] = val

        while pos < len(self.tokens):
            ln, indent, content, has_tab = self.tokens[pos]
            if indent < entry_indent:
                break
            if has_tab:
                raise YamlParseError(f"{self.source}:{ln}: tabs are not allowed for indentation")
            if indent > entry_indent:
                raise YamlParseError(f"{self.source}:{ln}: unexpected indentation in sequence mapping")
            if _is_sequence_item(content):
                break
            kv = _split_mapping_entry(content)
            if kv is None:
                raise YamlParseError(f"{self.source}:{ln}: expected mapping entry, got {content!r}")
            k = _parse_key(kv[0], f"{self.source}:{ln}")
            v, pos = self._parse_mapping_value(pos, entry_indent, kv[1])
            mapping[k] = v
        return mapping, pos

    def parse_mapping(self, pos: int, map_indent: int) -> tuple[dict[str, Any], int]:
        mapping: dict[str, Any] = {}
        while pos < len(self.tokens):
            line_no, indent, content, has_tab = self.tokens[pos]
            if indent < map_indent:
                break
            if has_tab:
                raise YamlParseError(f"{self.source}:{line_no}: tabs are not allowed for indentation")
            if indent > map_indent:
                raise YamlParseError(f"{self.source}:{line_no}: unexpected mapping indentation")
            if _is_sequence_item(content):
                break
            kv = _split_mapping_entry(content)
            if kv is None:
                raise YamlParseError(f"{self.source}:{line_no}: expected mapping entry, got {content!r}")
            key = _parse_key(kv[0], f"{self.source}:{line_no}")
            val, pos = self._parse_mapping_value(pos, map_indent, kv[1])
            mapping[key] = val
        return mapping, pos

    def _parse_mapping_value(self, pos: int, key_indent: int, raw_val: str) -> tuple[Any, int]:
        line_no = self.tokens[pos][0]
        val_str = raw_val.strip()
        if not val_str:
            next_pos = pos + 1
            if next_pos < len(self.tokens):
                _, next_indent, next_content, _ = self.tokens[next_pos]
                if next_indent > key_indent:
                    return self.parse_node(next_pos, next_indent)
                if next_indent == key_indent and _is_sequence_item(next_content):
                    return self.parse_sequence(next_pos, next_indent)
            return None, next_pos

        if _BLOCK_INDICATOR_RE.match(val_str):
            val, resume_line = self._parse_block_scalar(
                self._next_raw_line_index(pos), key_indent, val_str
            )
            return val, self._skip_tokens_before_line(pos + 1, resume_line)

        if val_str[0] in "[{":
            return _parse_flow_value(val_str, f"{self.source}:{line_no}"), pos + 1

        return _parse_scalar(val_str, f"{self.source}:{line_no}"), pos + 1


def _strip_comment(line: str) -> str:
    in_single = False
    in_double = False
    i = 0
    while i < len(line):
        ch = line[i]
        if in_single:
            if ch == "'":
                if i + 1 < len(line) and line[i + 1] == "'":
                    i += 2
                    continue
                in_single = False
        elif in_double:
            if ch == "\\" and i + 1 < len(line):
                i += 2
                continue
            if ch == '"':
                in_double = False
        else:
            if ch == "'":
                in_single = True
            elif ch == '"':
                in_double = True
            elif ch == "#" and (i == 0 or line[i - 1] in (" ", "\t")):
                return line[:i]
        i += 1
    return line


def _is_sequence_item(content: str) -> bool:
    return content == "-" or (len(content) >= 2 and content[0] == "-" and content[1] in (" ", "\t"))


def _split_mapping_entry(content: str) -> tuple[str, str] | None:
    in_single = False
    in_double = False
    depth_sq = 0
    depth_cu = 0
    i = 0
    while i < len(content):
        ch = content[i]
        if in_single:
            if ch == "'":
                if i + 1 < len(content) and content[i + 1] == "'":
                    i += 2
                    continue
                in_single = False
        elif in_double:
            if ch == "\\" and i + 1 < len(content):
                i += 2
                continue
            if ch == '"':
                in_double = False
        else:
            if ch == "'":
                in_single = True
            elif ch == '"':
                in_double = True
            elif ch == "[":
                depth_sq += 1
            elif ch == "]":
                depth_sq = max(0, depth_sq - 1)
            elif ch == "{":
                depth_cu += 1
            elif ch == "}":
                depth_cu = max(0, depth_cu - 1)
            elif ch == ":" and depth_sq == 0 and depth_cu == 0:
                if i + 1 == len(content) or content[i + 1] in (" ", "\t"):
                    key_part = content[:i].strip()
                    val_part = content[i + 1 :].strip()
                    if key_part:
                        return key_part, val_part
        i += 1
    return None


def _parse_key(raw_key: str, loc: str) -> str:
    val = _parse_scalar(raw_key, loc)
    if val is None:
        return "null"
    if isinstance(val, bool):
        return "true" if val else "false"
    return str(val)


def _parse_scalar(token: str, loc: str) -> Any:
    s = token.strip()
    if s == "":
        return None
    if s[0] == '"':
        return _unquote_double(s, loc)
    if s[0] == "'":
        return _unquote_single(s, loc)
    if s in ("null", "Null", "NULL", "~"):
        return None
    if s in ("true", "True", "TRUE"):
        return True
    if s in ("false", "False", "FALSE"):
        return False
    if _INT_RE.match(s):
        return int(s)
    if _FLOAT_RE.match(s):
        return float(s)
    return s


def _unquote_double(s: str, loc: str) -> str:
    out: list[str] = []
    i = 1
    n = len(s)
    escapes = {"\\": "\\", '"': '"', "n": "\n", "r": "\r", "t": "\t", "0": "\0", "/": "/"}
    closed = False
    while i < n:
        ch = s[i]
        if ch == "\\":
            if i + 1 >= n:
                raise YamlParseError(f"{loc}: trailing escape in double-quoted string: {s!r}")
            nxt = s[i + 1]
            if nxt == "u" and i + 5 < n:
                hex_part = s[i + 2 : i + 6]
                try:
                    out.append(chr(int(hex_part, 16)))
                except ValueError as exc:
                    raise YamlParseError(f"{loc}: invalid unicode escape \\u{hex_part}") from exc
                i += 6
                continue
            if nxt in escapes:
                out.append(escapes[nxt])
                i += 2
                continue
            raise YamlParseError(f"{loc}: unsupported escape sequence \\{nxt}")
        if ch == '"':
            closed = True
            i += 1
            break
        out.append(ch)
        i += 1
    if not closed:
        raise YamlParseError(f"{loc}: unclosed double-quoted string: {s!r}")
    if s[i:].strip():
        raise YamlParseError(f"{loc}: unexpected trailing characters after quoted string: {s[i:]!r}")
    return "".join(out)


def _unquote_single(s: str, loc: str) -> str:
    out: list[str] = []
    i = 1
    n = len(s)
    closed = False
    while i < n:
        ch = s[i]
        if ch == "'":
            if i + 1 < n and s[i + 1] == "'":
                out.append("'")
                i += 2
                continue
            closed = True
            i += 1
            break
        out.append(ch)
        i += 1
    if not closed:
        raise YamlParseError(f"{loc}: unclosed single-quoted string: {s!r}")
    if s[i:].strip():
        raise YamlParseError(f"{loc}: unexpected trailing characters after quoted string: {s[i:]!r}")
    return "".join(out)


def _parse_flow_value(s: str, loc: str) -> Any:
    s = s.strip()
    if s.startswith("["):
        if not s.endswith("]"):
            raise YamlParseError(f"{loc}: unclosed flow sequence: {s!r}")
        inner = s[1:-1].strip()
        if not inner:
            return []
        parts = _split_flow_items(inner, loc)
        result: list[Any] = []
        for part in parts:
            p = part.strip()
            if not p:
                continue
            if p[0] in "[{":
                result.append(_parse_flow_value(p, loc))
            else:
                result.append(_parse_scalar(p, loc))
        return result
    if s.startswith("{"):
        if not s.endswith("}"):
            raise YamlParseError(f"{loc}: unclosed flow mapping: {s!r}")
        inner = s[1:-1].strip()
        if not inner:
            return {}
        parts = _split_flow_items(inner, loc)
        mapping: dict[str, Any] = {}
        for part in parts:
            p = part.strip()
            if not p:
                continue
            kv = _split_mapping_entry(p)
            if kv is None:
                raise YamlParseError(f"{loc}: invalid flow mapping entry: {p!r}")
            k = _parse_key(kv[0], loc)
            v_str = kv[1].strip()
            if v_str and v_str[0] in "[{":
                mapping[k] = _parse_flow_value(v_str, loc)
            else:
                mapping[k] = _parse_scalar(v_str, loc)
        return mapping
    raise YamlParseError(f"{loc}: invalid flow value: {s!r}")


def _split_flow_items(inner: str, loc: str) -> list[str]:
    parts: list[str] = []
    start = 0
    in_single = False
    in_double = False
    depth_sq = 0
    depth_cu = 0
    i = 0
    while i < len(inner):
        ch = inner[i]
        if in_single:
            if ch == "'":
                if i + 1 < len(inner) and inner[i + 1] == "'":
                    i += 2
                    continue
                in_single = False
        elif in_double:
            if ch == "\\" and i + 1 < len(inner):
                i += 2
                continue
            if ch == '"':
                in_double = False
        else:
            if ch == "'":
                in_single = True
            elif ch == '"':
                in_double = True
            elif ch == "[":
                depth_sq += 1
            elif ch == "]":
                depth_sq -= 1
                if depth_sq < 0:
                    raise YamlParseError(f"{loc}: unmatched ']'")
            elif ch == "{":
                depth_cu += 1
            elif ch == "}":
                depth_cu -= 1
                if depth_cu < 0:
                    raise YamlParseError(f"{loc}: unmatched '}}'")
            elif ch == "," and depth_sq == 0 and depth_cu == 0:
                parts.append(inner[start:i])
                start = i + 1
        i += 1
    if in_single or in_double or depth_sq != 0 or depth_cu != 0:
        raise YamlParseError(f"{loc}: unclosed quote or bracket in flow collection")
    parts.append(inner[start:])
    return parts
