#!/usr/bin/env python3
"""Extended C++ (.ecpp) to C++ source translator."""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path


DECLARATION = re.compile(
    r"(?m)^(?P<indent>[ \t]*)"
    r"(?P<template>template[ \t]*<[^>\n]*>[ \t]*)?"
    r"(?P<return>(?!(?:return|co_return|if|for|while|switch)\b)"
    r"[A-Za-z_~][\w:<>,*& \t]*?)"
    r"[ \t]+(?:(?P<marker>additional)[ \t]+)?"
    r"(?P<receiver>[A-Za-z_][\w:<>,*& \t]*?)"
    r"[ \t]*(?P<dot>\.)[ \t]*(?P<name>[A-Za-z_]\w*)[ \t]*"
    r"\((?P<arguments>[^()\n]*(?:\([^()\n]*\)[^()\n]*)*)\)"
    r"(?P<const>[ \t]+const)?(?=[ \t\r\n]*\{)"
)


class TranslationError(RuntimeError):
    pass


RAW_STRING_START = re.compile(r'(?<!\w)(?:u8|[uUL])?R"([^\s()\\]{0,16})\(')


def raw_string_end(source: str, start: int) -> int | None:
    if source[start] not in "uULR":
        return None
    match = RAW_STRING_START.match(source, start)
    if match is None:
        return None
    terminator = ")" + match[1] + '"'
    end = source.find(terminator, match.end())
    return len(source) if end < 0 else end + len(terminator)


def code_mask(source: str) -> list[bool]:
    """Return a mask that is false inside comments and string/char literals."""
    mask = [True] * len(source)
    i = 0
    while i < len(source):
        if source.startswith("//", i):
            end = source.find("\n", i)
            if end == -1:
                end = len(source)
            for j in range(i, end):
                mask[j] = False
            i = end
        elif source.startswith("/*", i):
            end = source.find("*/", i + 2)
            end = len(source) if end == -1 else end + 2
            for j in range(i, end):
                mask[j] = False
            i = end
        elif (end := raw_string_end(source, i)) is not None:
            mask[i:end] = [False] * (end - i)
            i = end
        elif source[i] in {'"', "'"}:
            quote = source[i]
            mask[i] = False
            i += 1
            while i < len(source):
                mask[i] = False
                if source[i] == "\\":
                    if i + 1 < len(source):
                        mask[i + 1] = False
                    i += 2
                    continue
                if source[i] == quote:
                    i += 1
                    break
                i += 1
        else:
            i += 1
    return mask


def translate_line_continuations(source: str) -> str:
    """Join code lines ending in `\\` while preserving later line numbers."""
    mask = code_mask(source)
    output: list[str] = []
    pending = ""
    removed_newlines: list[str] = []
    offset = 0
    for line in source.splitlines(keepends=True):
        body, newline = line, ""
        if line.endswith("\r\n"):
            body, newline = line[:-2], "\r\n"
        elif line.endswith("\n") or line.endswith("\r"):
            body, newline = line[:-1], line[-1]
        positions = [
            index
            for index, character in enumerate(body)
            if mask[offset + index] and not character.isspace()
        ]
        if newline and positions and body[positions[-1]] == "\\":
            slash = positions[-1]
            pending += body[:slash] + body[slash + 1 :]
            removed_newlines.append(newline)
        else:
            output.append(pending + body + newline)
            output.extend(removed_newlines)
            pending = ""
            removed_newlines.clear()
        offset += len(line)
    if pending:
        output.append(pending)
        output.extend(removed_newlines)
    return "".join(output)


def embed_atcoder_library(source: str, library_root: Path) -> str:
    """Recursively inline the complete bundled `atcoder/all` dependency tree."""
    include = re.compile(
        r'^[ \t]*#include[ \t]*["<](atcoder/[a-z_]+(?:\.hpp)?)[">][ \t]*$'
    )
    guard = re.compile(r"^[ \t]*#.*\bATCODER_[A-Z0-9_]+_HPP\b")
    standard_include = re.compile(r"^[ \t]*#include[ \t]*<[^>]+>[ \t]*$")
    seen: set[Path] = set()

    def specialize(lines: list[str]) -> list[str]:
        """Select the GNU C++23 ACL branches so no ACL directives remain."""
        output: list[str] = []
        stack: list[tuple[bool, bool]] = []
        active = True
        for line in lines:
            directive = line.strip()
            if directive in {"#ifdef _MSC_VER", "#ifndef _MSC_VER"}:
                condition = directive.startswith("#ifndef")
                stack.append((active, condition))
                active = active and condition
            elif re.fullmatch(r"#if __cplusplus >= (?:201703|202002)L", directive):
                stack.append((active, True))
            elif directive == "#else":
                if not stack:
                    raise TranslationError("unmatched #else in bundled ACL")
                parent, condition = stack[-1]
                active = parent and not condition
            elif directive == "#endif":
                if not stack:
                    raise TranslationError("unmatched #endif in bundled ACL")
                parent, _ = stack.pop()
                active = parent
            elif active:
                output.append(line)
        if stack:
            raise TranslationError("unterminated conditional in bundled ACL")
        return output

    def expand(name: str) -> list[str]:
        path = library_root / name
        if path in seen:
            return []
        if not path.is_file():
            raise TranslationError(f"bundled ACL header not found: {name}")
        seen.add(path)
        result: list[str] = []
        for line in path.read_text(encoding="utf-8").splitlines():
            original_line = line
            line = line.split("//", 1)[0].rstrip()
            nested = include.fullmatch(line)
            if nested:
                result.extend(expand(nested.group(1)))
            elif (
                guard.match(original_line)
                or standard_include.match(line)
                or line.strip() == "#pragma once"
                or line.lstrip().startswith("//")
            ):
                continue
            else:
                result.append(line)
        return result

    output: list[str] = []
    replaced = False
    for line in source.splitlines():
        match = include.fullmatch(line)
        if match and match.group(1) == "atcoder/all":
            output.extend(specialize(expand(match.group(1))))
            replaced = True
        else:
            output.append(line)
    if not replaced:
        raise TranslationError("preamble.ecpp must include <atcoder/all>")
    return "\n".join(output) + "\n"


def extract_embedded_acl(source: str) -> tuple[str, str | None]:
    """Remove and return the raw minified ACL block stored in preamble.ecpp."""
    block = re.compile(
        r"(?ms)^//__ACL_BEGIN__\r?\n(?P<code>.*?)^//__ACL_END__\r?\n?"
    )
    match = block.search(source)
    if not match:
        return source, None
    return (
        source[: match.start()] + "//__ACL_SLOT__\n" + source[match.end() :],
        match.group("code").strip(),
    )


def inject_embedded_acl(source: str, acl: str) -> str:
    if "//__ACL_SLOT__" in source:
        return source.replace("//__ACL_SLOT__", acl, 1)
    source, count = re.subn(
        r"(?m)^(#include<bits/stdc\+\+\.h>[ \t]*\r?\n)",
        lambda item: item.group(1) + acl + "\n",
        source,
        count=1,
    )
    if count != 1:
        raise TranslationError("could not place embedded ACL")
    return source


def translate_declarations(source: str) -> tuple[str, set[str]]:
    mask = code_mask(source)
    matches = [
        match
        for match in DECLARATION.finditer(source)
        if mask[match.start("return")] and mask[match.start("dot")]
    ]

    names: set[str] = set()
    for match in reversed(matches):
        name = match.group("name")
        names.add(name)
        if match.group("marker"):
            return_type = match.group("return").strip()
            receiver = match.group("receiver").strip()
        else:
            signature = source[match.start("return") : match.start("dot")]
            angle_depth = round_depth = square_depth = 0
            boundaries = []
            index = 0
            while index < len(signature):
                character = signature[index]
                if character == "<":
                    angle_depth += 1
                elif character == ">" and angle_depth:
                    angle_depth -= 1
                elif character == "(":
                    round_depth += 1
                elif character == ")" and round_depth:
                    round_depth -= 1
                elif character == "[":
                    square_depth += 1
                elif character == "]" and square_depth:
                    square_depth -= 1
                elif (
                    character.isspace()
                    and angle_depth == round_depth == square_depth == 0
                ):
                    end = index + 1
                    while end < len(signature) and signature[end].isspace():
                        end += 1
                    boundaries.append((index, end))
                    index = end - 1
                index += 1
            if not boundaries:
                continue
            boundary_start, boundary_end = boundaries[-1]
            return_type = signature[:boundary_start].strip()
            receiver = signature[boundary_end:].strip()
        arguments = match.group("arguments").strip()
        is_const = bool(match.group("const"))
        self_type = f"const {receiver}&" if is_const else f"{receiver}&"
        parameters = f"{self_type} self"
        if arguments and arguments != "void":
            parameters += f", {arguments}"
        replacement = (
            f"{match.group('indent')}{match.group('template') or ''}{return_type} "
            f"__x_{name}({parameters})"
        )
        source = source[: match.start()] + replacement + source[match.end() :]
    return source, names


def find_closing_paren(source: str, opening: int, mask: list[bool]) -> int:
    depth = 0
    for i in range(opening, len(source)):
        if not mask[i]:
            continue
        if source[i] == "(":
            depth += 1
        elif source[i] == ")":
            depth -= 1
            if depth == 0:
                return i
    raise TranslationError(f"unclosed argument list at character {opening}")


def receiver_start(source: str, dot: int, mask: list[bool]) -> int:
    i = dot - 1
    while i >= 0 and source[i] in " \t":
        i -= 1
    end = i
    paren = bracket = 0
    stops = set(";{}=,+-*/%!&|^?<>\n")
    while i >= 0:
        if not mask[i]:
            # String and character literals are indivisible parts of the
            # receiver (`str("abc").index('a')`, `"abc".index('a')`).
            # Skip their whole masked span while still stopping at comments.
            span_start = i
            while span_start > 0 and not mask[span_start - 1]:
                span_start -= 1
            span = source[span_start : i + 1]
            if span.startswith("//") or span.startswith("/*"):
                break
            i = span_start - 1
            continue
        ch = source[i]
        if ch == ")":
            if paren == 0 and bracket == 0:
                depth = 1
                opening = i - 1
                while opening >= 0:
                    if mask[opening]:
                        if source[opening] == ")":
                            depth += 1
                        elif source[opening] == "(":
                            depth -= 1
                            if depth == 0:
                                break
                    opening -= 1
                word_end = opening
                while word_end > 0 and source[word_end - 1] in " \t":
                    word_end -= 1
                word_start = word_end
                while word_start > 0 and (
                    source[word_start - 1].isalnum() or source[word_start - 1] == "_"
                ):
                    word_start -= 1
                if source[word_start:word_end] in {
                    "if", "for", "while", "switch", "catch",
                    "rep",
                    "subset",
                }:
                    break
            # A loop/control macro can be immediately followed by its body,
            # e.g. `rep(_, n)values.append(x)`.  The closing parenthesis is
            # not part of the member-call receiver in that form.
            if (
                paren == 0
                and bracket == 0
                and i + 1 < dot
                and (source[i + 1].isalnum() or source[i + 1] == "_")
            ):
                break
            paren += 1
        elif ch == "(":
            if paren == 0:
                break
            paren -= 1
        elif ch == "]":
            bracket += 1
        elif ch == "[":
            if bracket == 0:
                break
            bracket -= 1
        elif paren == 0 and bracket == 0:
            if ch.isspace() or ch in stops:
                break
        i -= 1
    start = i + 1
    if start > end:
        raise TranslationError(f"missing receiver before character {dot}")
    return start


def implicit_placeholder_depth(source, target, candidates, mask) -> int:
    """Return the implicit `th` depth for a nested map/filter call."""
    depth = 1
    for parent in candidates:
        if parent.start() >= target.start():
            continue
        if parent.group("name") not in {"map", "filter"}:
            continue
        opening = parent.end() - 1
        closing = find_closing_paren(source, opening, mask)
        if not opening < target.start() < closing:
            continue
        arguments = source[opening + 1 : closing].strip()
        if arguments.lstrip().startswith("["):
            continue
        depth += 1
    return depth


def translate_function_map_calls(source: str) -> str:
    """Translate `map(function, range)` into the internal member dispatch form."""
    call = re.compile(r"(?<![\w.:>])map[ \t]*\(")

    while True:
        mask = code_mask(source)
        candidates = [match for match in call.finditer(source) if mask[match.start()]]
        transformed = False

        for match in reversed(candidates):
            opening = match.end() - 1
            closing = find_closing_paren(source, opening, mask)
            argument_text = source[opening + 1 : closing]
            argument_mask = code_mask(argument_text)
            masked_arguments = "".join(
                character if argument_mask[index] else " "
                for index, character in enumerate(argument_text)
            )
            arguments = split_top_level_commas(masked_arguments)

            if len(arguments) == 2:
                comma = len(arguments[0])
            else:
                # A comparison such as `th < 3` has no closing `>`, so the
                # generic comma splitter may mistake it for a template list.
                # With paired delimiters still respected, its sole top-level
                # comma is unambiguously the function/range separator.
                round_depth = square_depth = brace_depth = 0
                commas: list[int] = []
                for index, character in enumerate(masked_arguments):
                    if character == "(":
                        round_depth += 1
                    elif character == ")" and round_depth:
                        round_depth -= 1
                    elif character == "[":
                        square_depth += 1
                    elif character == "]" and square_depth:
                        square_depth -= 1
                    elif character == "{":
                        brace_depth += 1
                    elif character == "}" and brace_depth:
                        brace_depth -= 1
                    elif (
                        character == ","
                        and round_depth == square_depth == brace_depth == 0
                    ):
                        commas.append(index)
                if len(commas) != 1:
                    continue
                comma = commas[0]

            function = argument_text[:comma].strip()
            receiver = argument_text[comma + 1 :].strip()
            if not function or not receiver:
                continue
            if function in {"int", "ll"}:
                direct_input = re.match(r"input\s*\(", receiver)
                if direct_input:
                    receiver_open = direct_input.end() - 1
                    receiver_close = find_closing_paren(receiver, receiver_open, code_mask(receiver))
                    count = receiver[receiver_open + 1:receiver_close].strip()
                    if receiver_close == len(receiver) - 1 and count and len(split_top_level_commas(count)) == 1:
                        replacement = f"__ecpp_read_vector<{function}>({count})"
                        source = source[:match.start()] + replacement + source[closing + 1:]
                        transformed = True
                        break
            function = {
                "int": "stoi",
                "ll": "stoll",
                "mint": "[](auto v){if constexpr(std::is_same_v<decltype(v),str>)return mint(stoll(v));else return mint(v);}",
                "min": "my_min",
                "max": "my_max",
                "reverse": "[](auto v){std::reverse(v.begin(),v.end());return v;}",
            }.get(function, function)

            replacement = f"({receiver}).map({function})"
            source = source[: match.start()] + replacement + source[closing + 1 :]
            transformed = True
            break

        if not transformed:
            return source


def translate_while_conditions(source: str) -> str:
    """Use container nonemptiness for direct `while(value)` conditions."""
    pattern = re.compile(r"\bwhile[ \t]*\(")
    while True:
        mask = code_mask(source)
        matches = [match for match in pattern.finditer(source) if mask[match.start()]]
        transformed = False
        for match in reversed(matches):
            opening = match.end() - 1
            closing = find_closing_paren(source, opening, mask)
            condition = source[opening + 1 : closing].strip()
            if not condition or condition.startswith("__W("):
                continue
            # A C++ condition declaration cannot be passed as an expression.
            if re.match(
                r"^(?:auto|bool|char|short|int|long|float|double|str|ll|ld|"
                r"[A-Za-z_]\w*(?:\s*<[^;{}]+>)?)\s+[A-Za-z_]\w*\s*=",
                condition,
            ):
                continue
            source = source[: opening + 1] + f"__W(({condition}))" + source[closing:]
            transformed = True
            break
        if not transformed:
            return source


def translate_calls(source: str, names: set[str]) -> str:
    if not names:
        return source
    method = re.compile(
        r"\.[ \t]*(?P<name>" + "|".join(map(re.escape, sorted(names))) + r")"
        r"[ \t]*\("
    )
    while True:
        mask = code_mask(source)
        candidates = [m for m in method.finditer(source) if mask[m.start()]]
        if not candidates:
            return source
        match = candidates[-1]
        opening = match.end() - 1
        closing = find_closing_paren(source, opening, mask)
        start = receiver_start(source, match.start(), mask)
        receiver = source[start : match.start()].strip()
        arguments = source[opening + 1 : closing].strip()
        name = match.group("name")
        if name == "map" and arguments.startswith("{") and arguments.endswith("}"):
            elements = split_top_level_commas(arguments[1:-1])
            if len(elements) == 1:
                arguments = elements[0].strip()
            elif len(elements) == 2:
                arguments = f"pair{{{arguments[1:-1]}}}"
            elif len(elements) > 2:
                arguments = f"tuple{{{arguments[1:-1]}}}"
        forwarded_receiver = (
            "std::forward<decltype(__r)>(__r)"
        )
        if (
            name in {"add", "append", "appendleft"}
            and arguments.startswith("{")
            and arguments.endswith("}")
        ):
            arguments = (
                "typename std::remove_cvref_t<decltype(__r)>"
                f"::value_type{arguments}"
            )
        call_args = (
            forwarded_receiver
            if not arguments
            else f"{forwarded_receiver}, {arguments}"
        )
        # In a native member call, the receiver is evaluated before the
        # arguments.  A direct rewrite to a free function would lose that
        # guarantee because free-function argument order is unspecified.
        if name in {"map", "filter"} and arguments:
            argument_mask = code_mask(arguments)
            argument_is_lambda = arguments.lstrip().startswith("[")
            placeholder_depth = implicit_placeholder_depth(
                source, match, candidates, mask
            )
            placeholder_name = (
                "th" if placeholder_depth == 1 else f"th{placeholder_depth}"
            )
            bare_map_function = (
                name == "map"
                and re.fullmatch(r"[A-Za-z_]\w*", arguments) is not None
                and re.fullmatch(r"th\d*", arguments) is None
            )
            if bare_map_function:
                arguments = f"{arguments}({placeholder_name})"
                argument_mask = code_mask(arguments)
            uses_element_placeholder = not argument_is_lambda and any(
                argument_mask[placeholder.start()]
                for placeholder in re.finditer(
                    rf"(?<![\w.:>]){re.escape(placeholder_name)}\b",
                    arguments,
                )
            )
            zero_argument_lambda = bool(
                re.match(
                    r"^[ \t]*\[[^\]\n]*\][ \t]*(?:\([ \t]*\))?[ \t]*\{",
                    arguments,
                )
            )
            if uses_element_placeholder:
                fallback = (
                    "[&](auto&& __v) -> decltype(auto) { "
                    f"auto&& {placeholder_name} = "
                    "std::forward<decltype(__v)>("
                    "__v); return "
                    f"({arguments}); }}"
                )
            elif zero_argument_lambda:
                fallback = (
                    "[&](auto&& __v) -> decltype(auto) { "
                    "(void)__v; return "
                    f"({arguments})(); }}"
                )
            else:
                fallback = (
                    "[&](auto&& __v) -> decltype(auto) { "
                    "if constexpr (requires { "
                    f"({arguments})(std::forward<decltype(__v)>("
                    "__v)); }) { return "
                    f"({arguments})(std::forward<decltype(__v)>("
                    "__v)); } else { return "
                    f"({arguments}); }} }}"
                )
            if uses_element_placeholder:
                replacement = (
                    "([&](auto&& __r) -> decltype(auto) { return "
                    f"__d_{name}("
                    f"{forwarded_receiver}, {fallback}); "
                    f"}})({receiver})"
                )
            else:
                replacement = (
                    "([&](auto&& __r) -> decltype(auto) { "
                    f"if constexpr (requires {{ __x_{name}("
                    f"__r, {arguments}); }}) {{ "
                    f"return __d_{name}({call_args}); "
                    f"}} else {{ return __d_{name}("
                    f"{forwarded_receiver}, {fallback}); }} "
                    f"}})({receiver})"
                )
        else:
            replacement = (
                "([&](auto&& __r) -> decltype(auto) { return "
                f"__d_{name}({call_args}); "
                f"}})({receiver})"
            )
        source = source[:start] + replacement + source[closing + 1 :]


def translate_casts(source: str) -> str:
    """Translate Extended C++ functional casts to explicit C-style casts."""
    cast = re.compile(r"\b(?P<type>int|str|bool|ld|ll)[ \t]*\(")
    mask = code_mask(source)
    matches = [match for match in cast.finditer(source) if mask[match.start()]]
    for match in reversed(matches):
        opening = match.end() - 1
        closing = find_closing_paren(source, opening, mask)
        if not source[opening + 1 : closing].strip():
            continue
        replacement = (
            "__L("
            if match.group("type") == "ll"
            else f"({match.group('type')})("
        )
        source = source[: match.start()] + replacement + source[match.end() :]
    return source


def translate_string_literals(source: str) -> str:
    """Give ordinary double-quoted literals the ECPP `str` value type."""
    output: list[str] = []
    index = 0
    line_start = True
    while index < len(source):
        if line_start:
            probe = index
            while probe < len(source) and source[probe] in " \t":
                probe += 1
            if probe < len(source) and source[probe] == "#":
                end = source.find("\n", probe)
                end = len(source) if end == -1 else end + 1
                output.append(source[index:end])
                index = end
                line_start = True
                continue
        if source.startswith("//", index):
            end = source.find("\n", index)
            end = len(source) if end == -1 else end + 1
            output.append(source[index:end])
            index = end
            line_start = True
            continue
        if source.startswith("/*", index):
            end = source.find("*/", index + 2)
            end = len(source) if end == -1 else end + 2
            block = source[index:end]
            output.append(block)
            index = end
            line_start = block.endswith("\n")
            continue
        if (end := raw_string_end(source, index)) is not None:
            output.append(source[index:end])
            index = end
            line_start = False
            continue
        if source[index] == "'":
            end = index + 1
            while end < len(source):
                if source[end] == "\\":
                    end += 2
                elif source[end] == "'":
                    end += 1
                    break
                else:
                    end += 1
            output.append(source[index:end])
            index = end
            line_start = False
            continue
        if source[index] == '"':
            literal_prefix = re.search(r"(?:u8|[uULR])$", source[:index])
            end = index + 1
            while end < len(source):
                if source[end] == "\\":
                    end += 2
                elif source[end] == '"':
                    end += 1
                    break
                else:
                    end += 1
            literal = source[index:end]
            if literal_prefix:
                output.append(literal)
                index = end
                line_start = False
                continue
            # Preserve C++'s adjacent-literal concatenation inside one str.
            chain_end = end
            while True:
                next_start = chain_end
                while next_start < len(source) and source[next_start].isspace():
                    next_start += 1
                if next_start >= len(source) or source[next_start] != '"':
                    break
                next_end = next_start + 1
                while next_end < len(source):
                    if source[next_end] == "\\":
                        next_end += 2
                    elif source[next_end] == '"':
                        next_end += 1
                        break
                    else:
                        next_end += 1
                chain_end = next_end
            literal = source[index:chain_end]
            prefix = "".join(output)
            already_str = re.search(r"\bstr[ \t]*\([ \t]*$", prefix) is not None
            output.append(literal if already_str else f"(str({literal}))")
            index = chain_end
            line_start = False
            continue
        character = source[index]
        output.append(character)
        index += 1
        line_start = character in "\r\n"
    return "".join(output)


def translate_pair_member_aliases(source: str) -> str:
    """Translate pair `.f` and `.s` aliases to `.first` and `.second`."""
    mask = code_mask(source)
    alias = re.compile(r"\.[ \t]*(?P<name>f|s)\b")
    replacements = []
    for match in alias.finditer(source):
        if not mask[match.start()]:
            continue
        following = match.end()
        while following < len(source) and source[following] in " \t":
            following += 1
        if following < len(source) and source[following] == "(":
            continue
        start = receiver_start(source, match.start(), mask)
        receiver = source[start : match.start()].strip()
        if re.fullmatch(
            r"(?:0[xX][0-9A-Fa-f']+|0[bB][01']+|[0-9][0-9']*)",
            receiver,
        ):
            continue
        member = "first" if match.group("name") == "f" else "second"
        replacements.append((match.start(), match.end(), f".{member}"))

    for start, end, replacement in reversed(replacements):
        source = source[:start] + replacement + source[end:]
    return source


def translate_inferred_pairs(source: str) -> str:
    """Turn two-element braced expressions such as `{a,b}` into `pair{a,b}`."""
    while True:
        mask = code_mask(source)
        stack: list[int] = []
        candidate: tuple[int, int] | None = None
        for index, character in enumerate(source):
            if not mask[index]:
                continue
            if character == "{":
                stack.append(index)
            elif character == "}" and stack:
                opening = stack.pop()
                elements = split_top_level_commas(source[opening + 1 : index])
                if len(elements) != 2 or any(not part.strip() for part in elements):
                    continue
                previous = opening - 1
                while previous >= 0 and source[previous].isspace():
                    previous -= 1
                # An identifier, closing delimiter, or colon before `{` denotes
                # an explicit initializer/body/range rather than an inferred pair.
                if previous >= 0 and (
                    source[previous].isalnum()
                    or source[previous] in "_)]}>:"
                ):
                    continue
                # Member dispatch can construct this argument as the receiver's
                # value_type. CTAD here would instead infer the literal types.
                if previous >= 0 and source[previous] == "(" and re.search(
                    r"\.[ \t]*add[ \t]*$", source[source.rfind("\n", 0, previous) + 1 : previous]
                ):
                    continue
                candidate = (opening, index)
                break
        if candidate is None:
            return source
        opening, closing = candidate
        source = source[:opening] + "pair" + source[opening:closing + 1] + source[closing + 1:]


def find_closing_bracket(source: str, opening: int, mask: list[bool]) -> int:
    depth = 0
    for index in range(opening, len(source)):
        if not mask[index]:
            continue
        if source[index] == "[":
            depth += 1
        elif source[index] == "]":
            depth -= 1
            if depth == 0:
                return index
    raise TranslationError(f"unclosed subscript at character {opening}")


def find_closing_brace(source: str, opening: int, mask: list[bool]) -> int:
    depth = 0
    for index in range(opening, len(source)):
        if not mask[index]:
            continue
        if source[index] == "{":
            depth += 1
        elif source[index] == "}":
            depth -= 1
            if depth == 0:
                return index
    raise TranslationError(f"unclosed lambda body at character {opening}")


def slice_receiver_start(source: str, opening: int, mask: list[bool]) -> int:
    """Find the expression immediately before a slice subscript."""
    index = opening - 1
    while index >= 0 and source[index] in " \t":
        index -= 1
    end = index
    round_depth = square_depth = brace_depth = angle_depth = 0
    stops = set(";=,+-*/%!&|^?\n")

    while index >= 0:
        if not mask[index]:
            break
        character = source[index]
        if character == ")":
            round_depth += 1
        elif character == "(":
            if round_depth == 0:
                break
            round_depth -= 1
        elif character == "]":
            square_depth += 1
        elif character == "[":
            if square_depth == 0:
                break
            square_depth -= 1
        elif character == "}":
            brace_depth += 1
        elif character == "{":
            if brace_depth == 0:
                break
            brace_depth -= 1
        elif character == ">":
            angle_depth += 1
        elif character == "<":
            if angle_depth == 0:
                break
            angle_depth -= 1
        elif (
            round_depth == square_depth == brace_depth == angle_depth == 0
            and (character.isspace() or character in stops)
        ):
            break
        index -= 1

    start = index + 1
    if start > end:
        raise TranslationError(f"missing slice receiver before character {opening}")
    return start


def slice_colons(text: str) -> list[int]:
    """Return top-level slice colons, excluding `?:` and qualified names."""
    mask = code_mask(text)
    scope_colons: set[int] = set()
    for match in re.finditer(r"::", text):
        if not mask[match.start()] or not mask[match.start() + 1]:
            continue
        before = match.start() - 1
        while before >= 0 and text[before] in " \t":
            before -= 1
        after = match.end()
        while after < len(text) and text[after] in " \t":
            after += 1
        prefix = re.search(r"([A-Za-z_]\w*)[ \t]*$", text[: match.start()])
        suffix = re.match(r"([A-Za-z_]\w*)", text[after:])
        suffix_end = after + (suffix.end() if suffix else 0)
        while suffix_end < len(text) and text[suffix_end] in " \t":
            suffix_end += 1
        is_qualified_name = bool(
            prefix
            and suffix
            and (
                prefix.group(1) in {"std", "atcoder"}
                or suffix_end < len(text) and text[suffix_end] == "("
            )
        ) or (before >= 0 and text[before] == ">" and suffix is not None)
        if is_qualified_name:
            scope_colons.update({match.start(), match.start() + 1})

    round_depth = square_depth = brace_depth = 0
    ternary_depth = 0
    colons: list[int] = []
    for index, character in enumerate(text):
        if not mask[index]:
            continue
        if character == "(":
            round_depth += 1
        elif character == ")" and round_depth:
            round_depth -= 1
        elif character == "[":
            square_depth += 1
        elif character == "]" and square_depth:
            square_depth -= 1
        elif character == "{":
            brace_depth += 1
        elif character == "}" and brace_depth:
            brace_depth -= 1
        elif round_depth == square_depth == brace_depth == 0:
            if character == "?":
                ternary_depth += 1
            elif character == ":" and index not in scope_colons:
                if ternary_depth:
                    ternary_depth -= 1
                else:
                    colons.append(index)
    return colons


def translate_slice_expressions(source: str) -> str:
    """Translate Python-style vector slices into `__S` calls."""
    while True:
        mask = code_mask(source)
        candidate: tuple[int, int, list[int]] | None = None
        for opening, character in enumerate(source):
            if character != "[" or not mask[opening]:
                continue
            closing = find_closing_bracket(source, opening, mask)
            content = source[opening + 1 : closing]
            colons = slice_colons(content)
            if colons:
                candidate = (opening, closing, colons)
                break
        if candidate is None:
            return source

        opening, closing, colons = candidate
        if len(colons) > 2:
            raise TranslationError(
                f"slice at character {opening} has more than two colons"
            )
        content = source[opening + 1 : closing]
        boundaries = [-1, *colons, len(content)]
        parts = [
            content[boundaries[index] + 1 : boundaries[index + 1]].strip()
            for index in range(len(boundaries) - 1)
        ]
        if len(parts) == 2:
            parts.append("")
        start_expression, stop_expression, step_expression = parts
        start = (
            "std::nullopt"
            if not start_expression
            else f"std::optional<ll>{{(ll)({start_expression})}}"
        )
        stop = (
            "std::nullopt"
            if not stop_expression
            else f"std::optional<ll>{{(ll)({stop_expression})}}"
        )
        step = "1" if not step_expression else f"(ll)({step_expression})"
        receiver_start = slice_receiver_start(source, opening, mask)
        receiver = source[receiver_start:opening].strip()
        replacement = f"__S({receiver}, {start}, {stop}, {step})"
        source = source[:receiver_start] + replacement + source[closing + 1 :]


def walrus_rhs_end(source: str, start: int, mask: list[bool]) -> int:
    """Find the delimiter ending a walrus right-hand side on one line."""
    round_depth = square_depth = brace_depth = angle_depth = 0
    for index in range(start, len(source)):
        if not mask[index]:
            continue
        character = source[index]
        if character == "(":
            round_depth += 1
        elif character == ")":
            if round_depth == 0:
                return index
            round_depth -= 1
        elif character == "[":
            square_depth += 1
        elif character == "]":
            if square_depth == 0:
                return index
            square_depth -= 1
        elif character == "{":
            brace_depth += 1
        elif character == "}":
            if brace_depth == 0:
                return index
            brace_depth -= 1
        elif character == "<":
            angle_depth += 1
        elif character == ">" and angle_depth:
            angle_depth -= 1
        elif (
            character in ",;"
            and round_depth == square_depth == brace_depth == angle_depth == 0
        ):
            return index
    return len(source)


def translate_walrus_expressions(source: str) -> str:
    """Translate declaring-name and assignable-lvalue walrus expressions."""
    walrus = re.compile(r":=[ \t]*")
    output: list[str] = []
    logical_line = 1
    source_mask = code_mask(source)
    offset = 0

    for line in source.splitlines(keepends=True):
        continues_token = offset > 0 and not source_mask[offset - 1]
        offset += len(line)
        if continues_token:
            output.append(line)
            logical_line += 1
            continue
        directive = re.match(r'^[ \t]*#line[ \t]+(\d+)[ \t]+"main\.ecpp"', line)
        if directive:
            logical_line = int(directive.group(1))
            output.append(line)
            continue
        if line.endswith("\r\n"):
            body, newline = line[:-2], "\r\n"
        elif line.endswith(("\n", "\r")):
            body, newline = line[:-1], line[-1]
        else:
            body, newline = line, ""

        assignments: list[tuple[str, str, bool, bool]] = []
        while True:
            mask = code_mask(body)
            matches = [match for match in walrus.finditer(body) if mask[match.start()]]
            if not matches:
                break

            candidates: list[tuple[re.Match[str], int, int, str]] = []
            for match in matches:
                start = receiver_start(body, match.start(), mask)
                target = body[start : match.start()].strip()
                if not target:
                    raise TranslationError(
                        f"missing target before walrus at character {match.start()}"
                    )
                end = walrus_rhs_end(body, match.end(), mask)
                nested = any(
                    match.end() <= other.start() < end
                    for other in matches
                    if other is not match
                )
                if not nested:
                    candidates.append((match, end, start, target))
            if not candidates:
                raise TranslationError("could not determine walrus expression nesting")

            match, end, start, target = candidates[0]
            expression = body[match.end() : end].strip()
            if not expression:
                raise TranslationError(
                    f"missing expression after walrus assignment to {target}"
                )
            if re.fullmatch(r"[A-Za-z_]\w*", target):
                inline_input = re.fullmatch(
                    r"input[ \t]*\([ \t]*\)", expression
                ) is not None
                loop_end = leading_loop_prefix_end(body)
                assignments.append((target, expression, inline_input, start >= loop_end > 0))
                replacement = (
                    f"({target} = str({expression}))" if inline_input else target
                )
                body = body[:start] + replacement + body[end:]
            else:
                body = body[:start] + f"({target} = {expression})" + body[end:]

        if assignments:
            indent = re.match(r"[ \t]*", body).group()
            for name, expression, inline_input, local in assignments:
                if local:
                    continue
                declaration = f"str {name}" if inline_input else f"{name} = {expression}"
                output.append(
                    f'#line {logical_line} "main.ecpp"\n'
                    f"{indent}{declaration}{newline or chr(10)}"
                )
            local_assignments = [assignment for assignment in assignments if assignment[3]]
            if local_assignments:
                loop_end = leading_loop_prefix_end(body)
                declarations = "".join(
                    f"{'str ' if inline_input else 'auto '}{name}"
                    f"{'' if inline_input else f'={expression}'};"
                    for name, expression, inline_input, _ in local_assignments
                )
                body = body[:loop_end] + "{" + declarations + body[loop_end:] + ";}"
            output.append(f'#line {logical_line} "main.ecpp"\n')
        output.append(body + newline)
        logical_line += 1

    return "".join(output)


def leading_loop_prefix_end(source: str) -> int:
    """Return the end of chained loop headers at the start of a statement."""
    mask = code_mask(source)
    position = len(source) - len(source.lstrip(" \t"))
    loop_names = {"for", "rep", "subset"}
    found = False
    while position < len(source):
        match = re.match(r"[A-Za-z_]\w*", source[position:])
        if not match or match.group() not in loop_names:
            break
        opening = position + match.end()
        while opening < len(source) and source[opening] in " \t":
            opening += 1
        if opening >= len(source) or source[opening] != "(" or not mask[opening]:
            break
        closing = find_closing_paren(source, opening, mask)
        position = closing + 1
        while position < len(source) and source[position] in " \t":
            position += 1
        found = True
    return position if found else 0


def translate_chained_assignments(source: str) -> str:
    """Expand leading `a = b = value` assignments from right to left."""
    comments = comment_mask(source)
    source_mask = code_mask(source)
    chain = re.compile(
        r"^(?P<indent>[ \t]*)"
        r"(?P<assignments>(?:[A-Za-z_]\w*[ \t]*=(?!=)[ \t]*){2,})"
        r"(?P<value>.+?)$"
    )
    output: list[str] = []
    offset = 0
    logical_line = 1

    for line in source.splitlines(keepends=True):
        if offset and not source_mask[offset - 1]:
            output.append(line)
            offset += len(line)
            logical_line += 1
            continue
        directive = re.match(r'^[ \t]*#line[ \t]+(\d+)[ \t]+"main\.ecpp"', line)
        if directive:
            logical_line = int(directive.group(1))
            output.append(line)
            offset += len(line)
            continue
        if line.endswith("\r\n"):
            body, newline = line[:-2], "\r\n"
        elif line.endswith(("\n", "\r")):
            body, newline = line[:-1], line[-1]
        else:
            body, newline = line, ""

        comment_at = len(body)
        for index in range(len(body) - 1):
            if body[index : index + 2] == "//" and comments[offset + index]:
                comment_at = index
                break
        statement = body[:comment_at]
        comment = body[comment_at:]
        trailing = statement[len(statement.rstrip()) :]
        statement = statement.rstrip()
        explicit_semicolon = statement.endswith(";")
        if explicit_semicolon:
            statement = statement[:-1].rstrip()

        statement_mask = code_mask(statement)
        masked_statement = "".join(
            character if statement_mask[index] else " "
            for index, character in enumerate(statement)
        )
        match = chain.match(masked_statement)
        if not match:
            output.append(line)
            offset += len(line)
            continue

        names = re.findall(
            r"([A-Za-z_]\w*)[ \t]*=(?!=)",
            statement[match.start("assignments") : match.end("assignments")],
        )
        value_start = match.start("value")
        round_depth = square_depth = brace_depth = angle_depth = 0
        comma_at: int | None = None
        for index in range(value_start, len(statement)):
            if not statement_mask[index]:
                continue
            character = statement[index]
            if character == "(":
                round_depth += 1
            elif character == ")" and round_depth:
                round_depth -= 1
            elif character == "[":
                square_depth += 1
            elif character == "]" and square_depth:
                square_depth -= 1
            elif character == "{":
                brace_depth += 1
            elif character == "}" and brace_depth:
                brace_depth -= 1
            elif character == "<":
                angle_depth += 1
            elif character == ">" and angle_depth:
                angle_depth -= 1
            elif (
                character == ","
                and round_depth == square_depth == brace_depth == angle_depth == 0
            ):
                comma_at = index
                break

        value_end = comma_at if comma_at is not None else match.end("value")
        value = statement[value_start:value_end].strip()
        comma_tail = (
            statement[comma_at + 1 :].strip() if comma_at is not None else ""
        )
        if len(names) < 2 or not value:
            output.append(line)
            offset += len(line)
            continue

        indent = match.group("indent")
        generated: list[str] = [f"{indent}{names[-1]} = {value}"]
        for index in range(len(names) - 2, -1, -1):
            generated.append(f"{indent}{names[index]} = {names[index + 1]}")
        if comma_tail:
            generated.append(f"{indent}{comma_tail}")

        for generated_index, assignment in enumerate(generated):
            is_last = generated_index == len(generated) - 1
            suffix = ";"
            output.append(f'#line {logical_line} "main.ecpp"\n')
            if is_last:
                output.append(assignment + suffix + trailing + comment + newline)
            else:
                output.append(assignment + suffix + (newline or "\n"))
        offset += len(line)
        logical_line += 1

    return "".join(output)


def split_top_level_statements(source: str) -> str:
    """Put same-line statements on separate lines before declaration inference."""
    mask = code_mask(source)
    output: list[str] = []
    offset = 0
    logical_line = 1
    block_header = re.compile(r"(?:[)\]]|\b(?:else|do|try))[ \t]*$")
    assignment_start = re.compile(
        r"[ \t]*(?:&[ \t]*[A-Za-z_]\w*|[A-Za-z_]\w*|\[[^\]\r\n]+\])"
        r"[ \t]*=(?!=)"
    )

    for line in source.splitlines(keepends=True):
        # An inserted directive would become part of a multiline literal.
        if offset and not mask[offset - 1]:
            output.append(line)
            offset += len(line)
            logical_line += 1
            continue
        directive = re.match(r'^[ \t]*#line[ \t]+(\d+)[ \t]+"main\.ecpp"', line)
        if directive:
            logical_line = int(directive.group(1))
            output.append(line)
            offset += len(line)
            continue
        if line.endswith("\r\n"):
            body, newline = line[:-2], "\r\n"
        elif line.endswith(("\n", "\r")):
            body, newline = line[:-1], line[-1]
        else:
            body, newline = line, ""

        round_depth = square_depth = 0
        brace_blocks: list[bool] = []
        boundaries: list[int] = []
        code = "".join(ch if mask[offset + i] else " " for i, ch in enumerate(body))
        if code.lstrip().startswith("#"):
            output.extend((f'#line {logical_line} "main.ecpp"\n', line))
            offset += len(line)
            logical_line += 1
            continue
        for index, character in enumerate(body):
            if not mask[offset + index]:
                continue
            if character == "(":
                round_depth += 1
            elif character == ")" and round_depth:
                round_depth -= 1
            elif character == "[":
                square_depth += 1
            elif character == "]" and square_depth:
                square_depth -= 1
            elif character == "{":
                is_block = not (round_depth or square_depth) and (
                    not code[:index].strip() or bool(block_header.search(code[:index]))
                )
                brace_blocks.append(is_block)
                if is_block and all(brace_blocks) and assignment_start.match(code, index + 1):
                    boundaries.append(index + 1)
            elif character == "}":
                is_block = brace_blocks.pop() if brace_blocks else True
                if (
                    is_block and not (round_depth or square_depth)
                    and all(brace_blocks) and assignment_start.match(code, index + 1)
                ):
                    boundaries.append(index + 1)
            elif (
                character == ";"
                and not (round_depth or square_depth) and all(brace_blocks)
            ):
                boundaries.append(index + 1)

        if not boundaries or boundaries == [len(body)]:
            output.append(f'#line {logical_line} "main.ecpp"\n')
            output.append(line)
            offset += len(line)
            logical_line += 1
            continue

        indent = re.match(r"[ \t]*", body).group()
        start = 0
        for boundary in boundaries:
            statement = body[start:boundary].strip()
            if statement:
                output.append(f'#line {logical_line} "main.ecpp"\n')
                output.append(indent + statement + (newline or "\n"))
            start = boundary
        remainder = body[start:].strip()
        if remainder:
            output.append(f'#line {logical_line} "main.ecpp"\n')
            output.append(indent + remainder + newline)
        offset += len(line)
        logical_line += 1

    return "".join(output)


def translate_inferred_for_loops(source: str) -> str:
    """Infer range-for bindings and evaluate each range exactly once."""
    binding = re.compile(
        r"\bfor[ \t]*\([ \t]*(?P<bracket>\["
        r"[A-Za-z_]\w*(?:[ \t]*,[ \t]*[A-Za-z_]\w*)*\])"
        r"[ \t]*:"
    )
    variable = re.compile(
        r"\bfor[ \t]*\([ \t]*(?P<name>[A-Za-z_]\w*)[ \t]*:"
    )
    mask = code_mask(source)
    matches: list[tuple[re.Match[str], str]] = []
    matches.extend(
        (match, "bracket")
        for match in binding.finditer(source)
        if mask[match.start()]
    )
    matches.extend(
        (match, "name")
        for match in variable.finditer(source)
        if mask[match.start()]
    )
    matches.sort(key=lambda item: item[0].start())

    replacements: list[tuple[int, int, str]] = []
    counter = 1
    for match, group in matches:
        opening = source.find("(", match.start(), match.end())
        closing = find_closing_paren(source, opening, mask)
        colon = match.end() - 1
        range_expression = source[colon + 1 : closing].strip()
        if not range_expression:
            continue
        while f"__g{counter}" in source:
            counter += 1
        range_name = f"__g{counter}"
        counter += 1
        declaration = source[match.start(group) : match.end(group)]
        replacement = (
            f"for(auto&& {range_name}=({range_expression});"
            f"auto {declaration}:{range_name})"
        )
        replacements.append((match.start(), closing + 1, replacement))

    for start, end, replacement in reversed(replacements):
        source = source[:start] + replacement + source[end:]
    return source


def find_closing_angle(source: str, opening: int, mask: list[bool]) -> int:
    """Find the `>` paired with a template argument list's opening `<`."""
    depth = 0
    for index in range(opening, len(source)):
        if not mask[index]:
            continue
        if source[index] == "<":
            depth += 1
        elif source[index] == ">":
            depth -= 1
            if depth == 0:
                return index
    raise TranslationError(f"unclosed template argument list at character {opening}")


def translate_inferred_bool_matrices(source: str) -> str:
    """Store inferred two-dimensional boolean vectors as contiguous bool arrays."""
    call = re.compile(r"(?<![\w.:>])vec[ \t]*\(")
    mask = code_mask(source)
    replacements: list[tuple[int, int, str]] = []

    for match in call.finditer(source):
        if not mask[match.start()]:
            continue
        opening = match.end() - 1
        closing = find_closing_paren(source, opening, mask)
        arguments = split_top_level_commas(source[opening + 1 : closing])
        if len(arguments) != 2:
            continue
        rows, nested = (argument.strip() for argument in arguments)
        nested_call = re.match(r"vec[ \t]*\(", nested)
        if not nested_call:
            continue
        nested_opening = nested_call.end() - 1
        nested_mask = code_mask(nested)
        nested_closing = find_closing_paren(nested, nested_opening, nested_mask)
        if nested_closing != len(nested) - 1:
            continue
        nested_arguments = split_top_level_commas(
            nested[nested_opening + 1 : nested_closing]
        )
        if len(nested_arguments) != 2:
            continue
        columns, value = (argument.strip() for argument in nested_arguments)
        if value not in {"false", "true"} or not rows or not columns:
            continue
        replacements.append(
            (
                match.start(),
                closing + 1,
                f"__ecpp_bool_matrix({rows},{columns},{value})",
            )
        )

    # Only outermost non-overlapping calls are useful.  Applying them in reverse
    # keeps all recorded source offsets valid.
    accepted: list[tuple[int, int, str]] = []
    for replacement in sorted(replacements, key=lambda item: (item[0], -item[1])):
        if accepted and replacement[0] < accepted[-1][1]:
            continue
        accepted.append(replacement)
    for start, end, replacement in reversed(accepted):
        source = source[:start] + replacement + source[end:]
    return source


ARITHMETIC_TOKEN = re.compile(
    r"(?:0[xX][0-9a-fA-F']+(?:\.[0-9a-fA-F']*)?(?:[pP][+-]?\d[\d']*)?|0[bB][01']+|"
    r"(?:\d[\d']*(?:\.[\d']*)?|\.\d[\d']*)(?:[eE][+-]?\d[\d']*)?)[A-Za-z_0-9]*"
    r"|[A-Za-z_]\w*|\*\*|<=>|::|->|\+\+|--|<<=|>>=|[+*/%&|^!=<>-]=|&&|\|\||[^\s]"
)


def expression_tokens(source: str) -> list[tuple[str, int, int]]:
    mask = code_mask(source)
    comments = comment_mask(source)
    directives = {
        match.start(): match.end()
        for match in re.finditer(r"(?m)^[ \t]*#[^\n]*", source)
        if mask[match.start()]
    }
    tokens: list[tuple[str, int, int]] = []
    position = 0
    while position < len(source):
        start = position
        if position in directives:
            position = directives[position]
            tokens.append(("", start, position))
        elif not mask[position]:
            is_comment = comments[position]
            while position < len(source) and not mask[position] and comments[position] == is_comment:
                position += 1
            if not is_comment:
                tokens.append(("literal", start, position))
        elif (match := ARITHMETIC_TOKEN.match(source, position)) is not None:
            position = match.end()
            tokens.append((match[0], start, position))
        else:
            position += 1
    return tokens


def translate_sequence_indices(source: str, type_names: set[str]) -> str:
    """Route subscripts through type-aware indexing without rewriting declarators."""
    tokens = expression_tokens(source)
    values = [token[0] for token in tokens]
    brackets = {"(": ")", "[": "]", "{": "}"}
    pairs: dict[int, int] = {}
    stack: list[int] = []
    for i, value in enumerate(values):
        if value in brackets:
            stack.append(i)
        elif stack and value == brackets[values[stack[-1]]]:
            opening = stack.pop()
            pairs[i], pairs[opening] = opening, i

    types = type_names | set(re.findall(r"\b(?:class|typename)\s+([A-Za-z_]\w*)", source))
    keywords = types | {
        "auto", "if", "while", "for", "switch", "catch", "return", "co_return",
        "throw", "else", "case", "operator", "new", "delete", "sizeof", "alignof",
    }

    def identifier(i: int) -> bool:
        return i >= 0 and bool(re.fullmatch(r"[A-Za-z_]\w*", values[i]))

    def angle_start(i: int) -> int | None:
        depth = 1
        for j in range(i - 1, -1, -1):
            if values[j] == ">":
                depth += 1
            elif values[j] == "<":
                depth -= 1
                if depth == 0:
                    return j - 1 if identifier(j - 1) else None
            elif values[j] in {";", "{", "}", "=", "&&", "||"}:
                break
        return None

    def postfix(i: int) -> int | None:
        if i < 0:
            return None
        token = values[i]
        if token in {")", "]", "}"} and i in pairs:
            opening = pairs[i]
            if token == ")" and opening and values[opening - 1] in {
                "if", "while", "for", "switch", "catch"
            }:
                return None
            previous = opening - 1
            receiver = None
            if previous >= 0 and "\n" not in source[tokens[previous][2]:tokens[opening][1]]:
                if values[previous] in types and token in {")", "}"}:
                    receiver = previous
                elif values[previous] == ">":
                    receiver = angle_start(previous)
                else:
                    receiver = postfix(previous)
            if receiver is None and token != ")":
                return None
            start = opening if receiver is None else receiver
        elif identifier(i) and token not in keywords:
            start = i
        else:
            return None
        while start >= 2 and values[start - 1] in {".", "->", "::"}:
            receiver = postfix(start - 2)
            if receiver is None:
                break
            start = receiver
        if start and values[start - 1] == "::":
            start -= 1
        return start

    edits: list[tuple[int, str]] = []
    for opening, value in enumerate(values):
        if value != "[" or opening not in pairs:
            continue
        closing = pairs[opening]
        if closing <= opening + 1 or values[opening + 1] in {"[", "{"}:
            continue
        previous = opening - 1
        start = postfix(previous)
        if start is None or "\n" in source[tokens[previous][2]:tokens[opening][1]]:
            continue
        if identifier(start) and start:
            before = start - 1
            while before >= 0 and values[before] in {"*", "&", "&&", "const", "volatile"}:
                before -= 1
            if before >= 0 and (
                values[before] in types | {"auto"}
                or (values[before] == ">" and (base := angle_start(before)) is not None
                    and values[base] in types)
            ):
                continue
        i = opening + 1
        while i < closing and values[i] != ",":
            i = pairs.get(i, i) + 1
        if i != closing:
            continue  # Preserve native multi-argument subscripts.
        edits.extend(((tokens[start][1], "__ecpp_subscript("), (tokens[opening][1], ")")))
    for position, insertion in sorted(edits, reverse=True):
        source = source[:position] + insertion + source[position:]
    return source


def translate_python_arithmetic(source: str, type_names: set[str]) -> str:
    """Rewrite power and remainder while preserving C++ postfix expressions."""
    control = {
        "if", "elif", "else", "while", "for", "switch", "catch", "return",
        "co_return", "throw", "rep",
        "subset", "case", "operator",
    }
    prefix = {"+", "-", "!", "~", "*", "&", "++", "--"}
    bracket_pairs = {"(": ")", "[": "]", "{": "}"}

    while "%" in source or "**" in source:
        tokens = expression_tokens(source)
        values = [token[0] for token in tokens]
        pairs: dict[int, int] = {}
        openings: list[int] = []
        operators: list[tuple[int, int, int]] = []
        for i, token in enumerate(values):
            if token in bracket_pairs:
                openings.append(i)
            elif openings and token == bracket_pairs[values[openings[-1]]]:
                opening = openings.pop()
                pairs[opening], pairs[i] = i, opening
            elif token in {"**", "%"}:
                # Deepest expressions first, then right-associative power,
                # then left-associative multiplication/division/remainder.
                operators.append((-len(openings), 0 if token == "**" else 1, -i if token == "**" else i))

        def atom(i: int) -> bool:
            return (
                0 <= i < len(values) and values[i] not in control and
                bool(re.match(r"[\w.]|literal$", values[i])) and values[i] != "."
            )

        def adjacent_line(left: int, right: int) -> bool:
            return "\n" not in source[tokens[left][2]:tokens[right][1]]

        def template_end(start: int) -> int | None:
            if not atom(start - 1) or tokens[start - 1][2] != tokens[start][1]:
                return None
            depth = 0
            i = start
            while i < len(values):
                token = values[i]
                if token in {";", "=", "?", "{", "}"}:
                    break
                if token == "<":
                    depth += 1
                elif token == ">":
                    depth -= 1
                    if depth == 0:
                        return i if i + 1 < len(values) and values[i + 1] in {"(", "{", "::"} else None
                elif token in {"(", "["} and i in pairs:
                    i = pairs[i]
                i += 1
            return None

        templates = {
            end: i for i, token in enumerate(values)
            if token == "<" and (end := template_end(i)) is not None
        }
        template_opens = {start: end for end, start in templates.items()}

        def left_postfix(i: int) -> int | None:
            if i < 0:
                return None
            token = values[i]
            if token in {")", "]", "}"} and i in pairs:
                start = pairs[i]
                previous = start - 1
                if token == ")" and previous >= 0 and values[previous] in control:
                    return None
                if previous >= 0 and adjacent_line(previous, start):
                    if atom(previous) or values[previous] in {")", "]", "}", ">"}:
                        receiver = left_postfix(previous)
                        if receiver is not None:
                            return receiver
            elif i in templates:
                return left_postfix(templates[i] - 1)
            elif token in {"++", "--"}:
                return left_postfix(i - 1)
            elif atom(i):
                start = i
            else:
                return None
            while start >= 2 and values[start - 1] in {".", "->", "::"}:
                receiver = left_postfix(start - 2)
                if receiver is None:
                    break
                start = receiver
            if start and values[start - 1] == "::":
                start -= 1
            return start

        def expression_ends(i: int) -> bool:
            return left_postfix(i) is not None

        def cast_opening(i: int) -> int | None:
            if i < 2 or values[i] != ")" or pairs.get(i) != i - 2:
                return None
            if values[i - 1] not in type_names or expression_ends(i - 3):
                return None
            if i >= 3 and values[i - 3] in control - {"return", "co_return", "throw"}:
                return None
            return i - 2

        def left_unary(i: int) -> int | None:
            start = left_postfix(i)
            while start is not None and start:
                cast = cast_opening(start - 1)
                if cast is not None and adjacent_line(start - 1, start):
                    start = cast
                elif values[start - 1] in prefix and (
                    not expression_ends(start - 2)
                    or cast_opening(start - 2) is not None
                    or not adjacent_line(start - 2, start - 1)
                ):
                    start -= 1
                else:
                    break
            return start

        def right_unary(i: int) -> int | None:
            while i < len(values):
                if values[i] in prefix | {"::"}:
                    i += 1
                elif i + 3 < len(values) and cast_opening(i + 2) == i:
                    i += 3
                else:
                    break
            if i >= len(values):
                return None
            if values[i] in {"(", "["} and i in pairs:
                i = pairs[i] + 1
            elif atom(i):
                i += 1
            else:
                return None
            while i < len(values) and adjacent_line(i - 1, i):
                if values[i] in {"(", "[", "{"} and i in pairs:
                    i = pairs[i] + 1
                elif i in template_opens:
                    i = template_opens[i] + 1
                elif values[i] in {".", "->", "::"} and atom(i + 1):
                    i += 2
                elif values[i] in {"++", "--"}:
                    i += 1
                else:
                    break
            return i - 1

        for _, priority, index in sorted(operators):
            i = -index if priority == 0 else index
            left = left_postfix(i - 1) if priority == 0 else left_unary(i - 1)
            right = right_unary(i + 1)
            if left is None or right is None:
                continue
            if priority == 0 and i - 1 == left and values[left] in type_names:
                continue  # A native pointer declaration, such as int** p.
            if priority == 1:
                while left >= 2 and values[left - 1] in {"*", "/"}:
                    previous = left_unary(left - 2)
                    if previous is None:
                        break
                    left = previous
            start, end = tokens[left][1], tokens[right][2]
            op_start, op_end = tokens[i][1:]
            helper = "__ecpp_pow" if priority == 0 else "__ecpp_mod"
            source = (
                source[:start] + f"{helper}(" + source[start:op_start] + ","
                + source[op_end:end] + ")" + source[end:]
            )
            break
        else:
            break
    return source


def translate_chained_comparisons(source: str, type_names: set[str]) -> str:
    """Evaluate comparison operands from left to right, stopping on failure."""
    comparisons = {"<", "<=", ">", ">=", "==", "!="}
    boundaries = {
        "", ";", ",", "?", ":", "&&", "||", "=", "+=", "-=", "*=", "/=",
        "%=", "&=", "|=", "^=", "<<=", ">>=", "<=>", "return", "co_return", "throw",
        "if", "else", "while", "for", "switch", "case", "operator",
    }
    control_headers = {"if", "while", "for", "switch", "catch"}
    brackets = {"(": ")", "[": "]", "{": "}"}
    counter = 0
    while True:
        tokens = expression_tokens(source)
        values = [token[0] for token in tokens]
        groups: dict[int, int] = {}
        stack: list[int] = []
        for i, value in enumerate(values):
            if value in brackets:
                stack.append(i)
            elif stack and value == brackets[values[stack[-1]]]:
                groups[stack.pop()] = i

        def angle_end(start: int) -> int | None:
            if start == 0 or not re.fullmatch(r"[A-Za-z_]\w*", values[start - 1]):
                return None
            known = values[start - 1] in type_names | {
                "template", "static_cast", "dynamic_cast", "reinterpret_cast", "const_cast"
            } or (start >= 2 and values[start - 2] == "::")
            depth = 1
            i = start + 1
            while i < len(values):
                value = values[i]
                if value in boundaries - ({",", "="} if known else {","}) or value in comparisons - {"<", ">"}:
                    return None
                if value == "<":
                    depth += 1
                elif value == ">":
                    depth -= 1
                    if depth == 0:
                        followed_by_call = i + 1 < len(values) and values[i + 1] in {"(", "{", "::"}
                        type_arguments = values[start + 1] in type_names or "," in values[start + 1:i]
                        if known or (followed_by_call and type_arguments):
                            return i
                        return None
                elif i in groups:
                    i = groups[i]
                i += 1
            return None

        candidate = None

        def scan(begin: int, end: int, capture: bool) -> None:
            nonlocal candidate
            segment: list[tuple[int, int]] = []
            operators: list[int] = []

            def flush() -> None:
                nonlocal candidate
                if (candidate is None and len(operators) >= 2 and operators[0] > 0
                    and operators[-1] < len(segment) - 1
                    and all(b > a + 1 for a, b in zip(operators, operators[1:]))):
                    candidate = segment[:], operators[:], capture
                segment.clear()
                operators.clear()

            i = begin
            while i < end and candidate is None:
                value = values[i]
                if i in groups and groups[i] < end:
                    close = groups[i]
                    local_scope = value == "{" and i > 0 and values[i - 1] in {")", "]", "mutable", "noexcept", "const"}
                    scan(i + 1, close, capture or local_scope)
                    if i and values[i - 1] in control_headers:
                        flush()
                    elif value == "{" and i and values[i - 1] == ")":
                        flush()
                    else:
                        segment.append((i, close))
                    i = close + 1
                    continue
                if value in boundaries:
                    flush()
                elif value == "<" and (close := angle_end(i)) is not None:
                    segment.append((i, close))
                    i = close + 1
                    continue
                elif (value in {"<", ">"} and i + 1 < end
                      and values[i + 1] == value and tokens[i][2] == tokens[i + 1][1]):
                    segment.append((i, i + 1))
                    i += 2
                    continue
                else:
                    if value in comparisons:
                        operators.append(len(segment))
                    segment.append((i, i))
                i += 1
            flush()

        scan(0, len(tokens), False)
        if candidate is None:
            return source
        segment, operators, capture = candidate
        counter += 1
        while f"__ecpp_cmp{counter}_" in source:
            counter += 1
        prefix = f"__ecpp_cmp{counter}_"
        start = tokens[segment[0][0]][1]
        end = tokens[segment[-1][1]][2]
        cursor = start
        pieces = []
        ops = []
        for index in operators:
            op, left, right = tokens[segment[index][0]]
            pieces.append(source[cursor:left])
            ops.append(op)
            cursor = right
        pieces.append(source[cursor:end])
        generated = ["([&](){" if capture else "([](){"]
        for i, operand in enumerate(pieces):
            value = f"{prefix}{i}"
            raw = f"{value}r"
            kind = f"{value}t"
            generated.append(f"auto&& {raw}=({operand});")
            generated.append(f"using {kind}=std::remove_reference_t<decltype({raw})>;")
            generated.append(
                f"std::conditional_t<std::is_scalar_v<{kind}>,{kind},decltype({raw})>"
                f" {value}=static_cast<decltype({raw})>({raw});"
            )
            if i:
                check = f"({prefix}{i-1}{ops[i-1]}{value})"
                generated.append(f"if(!bool({check}))return false;" if i < len(ops)
                                 else f"return bool({check});")
        generated.append("}())")
        source = source[:start] + "".join(generated) + source[end:]


def translate_iota_calls(source: str) -> str:
    """Route unqualified ecpp `iota(...)` calls away from `std::iota`."""
    call = re.compile(r"(?<![\w.:>])iota(?P<spacing>[ \t]*)\(")
    mask = code_mask(source)
    matches = [match for match in call.finditer(source) if mask[match.start()]]
    for match in reversed(matches):
        replacement = f"__I{match.group('spacing')}("
        source = source[: match.start()] + replacement + source[match.end() :]
    return source


def translate_rep_shorthand(source: str) -> str:
    """Give every one-argument `rep(count)` a unique hidden loop variable."""
    call = re.compile(r"(?<![\w.:>])rep[ \t]*\(")
    mask = code_mask(source)
    insertions: list[tuple[int, str]] = []
    counter = 1

    for match in call.finditer(source):
        if not mask[match.start()]:
            continue
        opening = match.end() - 1
        closing = find_closing_paren(source, opening, mask)
        argument_text = source[opening + 1 : closing]
        argument_mask = code_mask(argument_text)
        masked_arguments = "".join(
            character if argument_mask[index] else " "
            for index, character in enumerate(argument_text)
        )
        arguments = split_top_level_commas(masked_arguments)
        if len(arguments) != 1 or not argument_text.strip():
            continue
        while re.search(rf"\b__p{counter}\b", source):
            counter += 1
        insertions.append((opening + 1, f"__p{counter}, "))
        counter += 1

    for position, insertion in reversed(insertions):
        source = source[:position] + insertion + source[position:]
    return source


def translate_loop_macros(source: str) -> str:
    """Expand loop shorthands with every bound evaluated exactly once."""
    call = re.compile(
        r"(?<![\w.:>])(?P<name>rep|subset)"
        r"[ \t]*\("
    )
    mask = code_mask(source)
    replacements: list[tuple[int, int, str]] = []
    counter = 1
    for match in call.finditer(source):
        if not mask[match.start()]:
            continue
        opening = match.end() - 1
        closing = find_closing_paren(source, opening, mask)
        arguments = [part.strip() for part in split_top_level_commas(
            source[opening + 1 : closing]
        )]
        name = match.group("name")
        if len(arguments) not in ({2, 3, 4} if name == "rep" else {2}) or not all(arguments):
            continue
        variable, *values = arguments
        if not re.fullmatch(r"[A-Za-z_]\w*", variable):
            continue
        while f"__l{counter}_" in source:
            counter += 1
        prefix = f"__l{counter}_"
        counter += 1
        if name == "rep":
            if len(values) == 1:
                values.insert(0, "0")
            start, stop = values[:2]
            cursor, end, stride = (prefix + part for part in ("i", "end", "step"))
            if len(values) == 2:
                replacement = (
                    f"for(ll {cursor}=(ll)({start}),{end}=(ll)({stop});"
                    f"{cursor}<{end};++{cursor})"
                )
            else:
                step = values[2]
                replacement = (
                    f"for(__int128 {cursor}=(ll)({start}),{end}=(ll)({stop}),"
                    f"{stride}=(ll)({step});"
                    f"{stride}>0?{cursor}<{end}:{stride}<0?{cursor}>{end}:"
                    'throw invalid_argument("iota() arg 3 must not be zero");'
                    f"{cursor}+={stride})"
                )
            replacement += f"if(int {variable}=(int){cursor};false){{}}else "
        else:
            replacement = (
                f"for(int {prefix}mask=({values[0]}),{variable}={prefix}mask;"
                f"{variable}>=0;{variable}={variable}?"
                f"({variable}-1)&{prefix}mask:-1)"
            )
        replacements.append((match.start(), closing + 1, replacement))
    for start, end, replacement in reversed(replacements):
        source = source[:start] + replacement + source[end:]
    return source


def translate_nonloop_macros(source: str) -> str:
    """Expand expression and statement shorthands formerly implemented as macros."""
    mask = code_mask(source)
    replacements: list[tuple[int, int, str]] = []
    tokens = {
        "elif": "else if",
        "exit": "return",
        "kill": '{debug("killed");abort();}',
        "seg": "segtree_<S,[](S a,S b){return op(a,b);}>",
        "lseg": (
            "lazysegtree_<S,[](S a,S b){return op(a,b);},F,"
            "[](F f,S x){return mapping(f,x);},"
            "[](F f,F g){return composition(f,g);}>"
        ),
    }
    token_pattern = re.compile(r"\b(?:elif|exit|kill)\b")
    for match in token_pattern.finditer(source):
        if mask[match.start()]:
            replacements.append((match.start(), match.end(), tokens[match.group()]))
    # Lowercase constructor names can also be ordinary variable names,
    # notably `seg=seg(n)`. Expand only constructors and typed declarations.
    declaration_pattern = re.compile(
        r"(?<![\w.:>])(?P<type>seg|lseg)[ \t]+(?P<var>[A-Za-z_]\w*)"
        r"(?=[ \t]*(?:[({=;]|$))", re.MULTILINE
    )
    declared_variables = set()
    for match in declaration_pattern.finditer(source):
        if mask[match.start()]:
            declared_variables.add(match.start("var"))
            replacements.append((match.start("type"), match.end("type"), tokens[match.group("type")]))
    constructor_pattern = re.compile(r"(?<![\w.:>])(?P<name>seg|lseg)(?=[ \t]*\()")
    for match in constructor_pattern.finditer(source):
        if mask[match.start()] and match.start() not in declared_variables:
            replacements.append((match.start(), match.end(), tokens[match.group("name")]))
    call_aliases = {"min": "my_min", "max": "my_max", "popcnt": "__builtin_popcount"}
    call_pattern = re.compile(r"(?<![\w.:>])(?P<name>min|max|popcnt)[ \t]*\(")
    for match in call_pattern.finditer(source):
        if mask[match.start()]:
            replacements.append(
                (match.start(), match.end() - 1, call_aliases[match.group("name")])
            )
    for start, end, replacement in sorted(replacements, reverse=True):
        source = source[:start] + replacement + source[end:]

    mask = code_mask(source)
    replacements = []
    call_pattern = re.compile(r"(?<![\w.:>])(?P<name>finish|stf|inp)[ \t]*\(")
    counter = 1
    for match in call_pattern.finditer(source):
        if not mask[match.start()]:
            continue
        opening = match.end() - 1
        closing = find_closing_paren(source, opening, mask)
        name = match.group("name")
        argument = source[opening + 1 : closing].strip()
        if not argument:
            continue
        if name == "finish":
            replacement = f"{{print(({argument}));return;}}"
        elif name == "inp":
            replacement = f"__ecpp_inp(({argument}))"
        else:
            hidden = f"__T{counter}"
            counter += 1
            replacement = (
                f"([&,{hidden}=({argument})](auto&& y)->decltype(auto)"
                f"{{return {hidden}(std::forward<decltype(y)>(y));}})"
            )
        replacements.append((match.start(), closing + 1, replacement))
    for start, end, replacement in sorted(replacements, reverse=True):
        source = source[:start] + replacement + source[end:]
    return source


def translate_all_calls(source: str) -> str:
    """Expand `all(expr)` inside a call while evaluating expr exactly once."""
    counter = 1
    pattern = re.compile(r"(?<![\w.:>])all[ \t]*\(")
    while True:
        mask = code_mask(source)
        matches = [match for match in pattern.finditer(source) if mask[match.start()]]
        if not matches:
            return source
        match = matches[-1]
        all_open = match.end() - 1
        all_close = find_closing_paren(source, all_open, mask)
        stack: list[int] = []
        candidates: list[int] = []
        for index in range(match.start()):
            if not mask[index]:
                continue
            if source[index] == "(":
                stack.append(index)
            elif source[index] == ")" and stack:
                stack.pop()
        for opening in reversed(stack):
            before = opening - 1
            while before >= 0 and source[before] in " \t":
                before -= 1
            if before >= 0 and (
                source[before].isalnum() or source[before] in "_)]>"
            ):
                candidates.append(opening)
                break
        if not candidates:
            raise TranslationError("all(expr) must be used inside a function call")
        call_open = candidates[0]
        call_close = find_closing_paren(source, call_open, mask)
        if all_close > call_close:
            raise TranslationError("could not determine the call containing all(expr)")
        call_start = receiver_start(source, call_open, mask)
        expression = source[all_open + 1 : all_close].strip()
        if not expression:
            raise TranslationError("all() requires a range expression")
        while f"__a{counter}" in source:
            counter += 1
        hidden = f"__a{counter}"
        counter += 1
        call = source[call_start : call_close + 1]
        relative_start = match.start() - call_start
        relative_end = all_close + 1 - call_start
        expanded = (
            call[:relative_start]
            + f"{hidden}.begin(),{hidden}.end()"
            + call[relative_end:]
        )
        replacement = (
            f"([&](auto&& {hidden})->decltype(auto){{return {expanded};}})"
            f"(({expression}))"
        )
        source = source[:call_start] + replacement + source[call_close + 1 :]


def translate_macro_syntax(source: str) -> str:
    source = translate_rep_shorthand(source)
    source = translate_loop_macros(source)
    source = translate_nonloop_macros(source)
    return translate_all_calls(translate_reverse_calls(source))


def translate_reverse_calls(source: str) -> str:
    """Allow a single range argument for `reverse`."""
    call = re.compile(r"(?<![\w.:>])reverse[ \t]*\(")
    mask = code_mask(source)
    replacements: list[tuple[int, int, str]] = []

    for match in call.finditer(source):
        if not mask[match.start()]:
            continue
        opening = match.end() - 1
        closing = find_closing_paren(source, opening, mask)
        argument_text = source[opening + 1 : closing]
        argument_mask = code_mask(argument_text)
        masked_arguments = "".join(
            character if argument_mask[index] else " "
            for index, character in enumerate(argument_text)
        )
        arguments = split_top_level_commas(masked_arguments)
        if len(arguments) != 1 or not arguments[0].strip():
            continue
        if re.match(r"all[ \t]*\(", arguments[0].lstrip()):
            continue
        replacements.extend(((opening + 1, opening + 1, "all("), (closing, closing, ")")))

    for start, end, replacement in sorted(replacements, reverse=True):
        source = source[:start] + replacement + source[end:]
    return source


def translate_graph_sources(source: str) -> str:
    """Normalize scalar start vertices without copying vector arguments."""
    pattern = re.compile(r"(?<![\w.:>])(?:bfs|dij)[ \t]*\(")
    mask = code_mask(source)
    replacements = []
    for match in pattern.finditer(source):
        if not mask[match.start()]:
            continue
        opening = match.end() - 1
        closing = find_closing_paren(source, opening, mask)
        arguments = source[opening + 1:closing]
        parts = split_top_level_commas(arguments)
        if len(parts) != 2:
            continue
        start = opening + 2 + len(parts[0])
        replacements.extend(((start, "__ecpp_sources("), (closing, ")")))
    for index, inserted in sorted(replacements, reverse=True):
        source = source[:index] + inserted + source[index:]
    return source


def translate_bound_calls(source: str) -> str:
    """Allow `lower_bound(range, value)` and `upper_bound(range, value)`."""
    call = re.compile(r"(?<![\w.:>])(?P<name>lower_bound|upper_bound)[ \t]*\(")
    mask = code_mask(source)
    replacements: list[tuple[int, int, str]] = []

    for match in call.finditer(source):
        if not mask[match.start()]:
            continue
        opening = match.end() - 1
        closing = find_closing_paren(source, opening, mask)
        argument_text = source[opening + 1 : closing]
        argument_mask = code_mask(argument_text)
        masked_arguments = "".join(
            character if argument_mask[index] else " "
            for index, character in enumerate(argument_text)
        )
        arguments = split_top_level_commas(masked_arguments)
        if len(arguments) != 2 or not all(
            argument.strip() for argument in arguments
        ):
            continue
        replacements.append(
            (match.start(), opening, f"std::ranges::{match.group('name')}")
        )

    for start, end, replacement in reversed(replacements):
        source = source[:start] + replacement + source[end:]
    return source


def translate_count_calls(source: str) -> str:
    """Allow `count(range, value)` while preserving iterator overloads."""
    call = re.compile(r"(?<![\w.:>])count[ \t]*\(")
    mask = code_mask(source)
    replacements: list[tuple[int, int, str]] = []

    for match in call.finditer(source):
        if not mask[match.start()]:
            continue
        opening = match.end() - 1
        closing = find_closing_paren(source, opening, mask)
        argument_text = source[opening + 1 : closing]
        argument_mask = code_mask(argument_text)
        masked_arguments = "".join(
            character if argument_mask[index] else " "
            for index, character in enumerate(argument_text)
        )
        arguments = split_top_level_commas(masked_arguments)
        if len(arguments) != 2 or not all(
            argument.strip() for argument in arguments
        ):
            continue
        replacements.append((match.start(), opening, "std::ranges::count"))

    for start, end, replacement in reversed(replacements):
        source = source[:start] + replacement + source[end:]
    return source


BUILTIN_TYPE_NAMES = {
    "auto",
    "bool",
    "char",
    "double",
    "float",
    "function",
    "int",
    "ld",
    "ll",
    "long",
    "mint",
    "map",
    "pair",
    "priority_queue",
    "short",
    "signed",
    "size_t",
    "str",
    "set",
    "stmap",
    "stset",
    "tuple",
    "uomap",
    "uoset",
    "unsigned",
    "fen",
    "fenwick_tree",
    "vec",
    "vector",
    "void",
}


def translate_container_type_names(source: str) -> str:
    """Use hash containers by default and `st*` names for ordered ones."""
    aliases = {
        "map": "uomap",
        "set": "uoset",
        "stmap": "std::map",
        "stset": "std::set",
        "fen": "atcoder::fenwick_tree",
    }
    pattern = re.compile(r"\b(stmap|stset|map|set|fen)(?=[ \t\r\n]*<)")
    mask = code_mask(source)
    output: list[str] = []
    position = 0
    for match in pattern.finditer(source):
        if not mask[match.start()]:
            continue
        previous = match.start() - 1
        while previous >= 0 and (source[previous].isspace() or not mask[previous]):
            previous -= 1
        if previous > 0 and source[previous - 1 : previous + 1] == "::":
            continue
        output.append(source[position : match.start()])
        output.append(aliases[match.group(1)])
        position = match.end()
    output.append(source[position:])
    return "".join(output)


def translate_priority_queue_types(source: str) -> str:
    """Move a shorthand greater comparator out of the vector's template list."""
    mask = code_mask(source)
    replacements = []
    for match in re.finditer(r"\bpriority_queue[ \t]*<", source):
        if not mask[match.start()]:
            continue
        opening = match.end() - 1
        closing = find_closing_angle(source, opening, mask)
        arguments = split_top_level_commas(source[opening + 1 : closing])
        if len(arguments) != 2:
            continue
        container = re.fullmatch(r"\s*((?:std::)?vector)\s*<(.*)>\s*", arguments[1], re.S)
        if container is None:
            continue
        parts = split_top_level_commas(container[2])
        if len(parts) != 2 or not re.fullmatch(
            r"\s*(?:std::)?greater\s*<.*>\s*", parts[1], re.S
        ):
            continue
        if re.sub(r"\s+", "", parts[0]) != re.sub(r"\s+", "", arguments[0]):
            continue
        vector_start = opening + len(arguments[0]) + 2
        separator = vector_start + container.start(2) + len(parts[0])
        vector_close = vector_start + container.end(2)
        replacements.extend(((separator, separator, ">"), (vector_close, vector_close + 1, "")))
    for start, end, replacement in sorted(replacements, reverse=True):
        source = source[:start] + replacement + source[end:]
    return source


def translate_braced_type_lists(source: str) -> str:
    """Translate `{T, U}` type arguments to pair and longer lists to tuple."""
    while True:
        mask = code_mask(source)
        stack: list[int] = []
        replacement: tuple[int, int, str] | None = None
        for index, character in enumerate(source):
            if not mask[index]:
                continue
            if character == "{":
                stack.append(index)
                continue
            if character != "}" or not stack:
                continue
            opening = stack.pop()
            before = opening - 1
            while before >= 0 and source[before] in " \t\r\n":
                before -= 1
            after = index + 1
            while after < len(source) and source[after] in " \t\r\n":
                after += 1
            vector_constructor = (
                after < len(source) and source[after] == "("
                and re.search(r"(?<![\w.:>])vec\s*$", source[:opening]) is not None
            )
            if not vector_constructor and (
                before < 0
                or after >= len(source)
                or source[before] not in "<,{"
                or source[after] not in ">,}"
            ):
                continue
            arguments = [
                argument.strip()
                for argument in split_top_level_commas(source[opening + 1 : index])
            ]
            if len(arguments) < 2 or not all(
                argument
                and re.match(r"^(?:const[ \t]+|volatile[ \t]+)?[A-Za-z_:]", argument)
                and not re.search(r"[{}='\";+/%!?|^~()]", argument)
                for argument in arguments
            ):
                continue
            kind = "pair" if len(arguments) == 2 else "tuple"
            types = f"{kind}<{','.join(arguments)}>"
            replacement = (opening, index + 1, f"<{types}>" if vector_constructor else types)
            break
        if replacement is None:
            return source
        start, end, text = replacement
        source = source[:start] + text + source[end:]


def declared_type_names(source: str) -> set[str]:
    """Collect user type names that may begin an explicit declaration."""
    names = set(BUILTIN_TYPE_NAMES)
    mask = code_mask(source)
    patterns = (
        r"\busing[ \t]+([A-Za-z_]\w*)[ \t]*=",
        r"\b(?:class|struct|union)[ \t]+([A-Za-z_]\w*)",
        r"\benum(?:[ \t]+class)?[ \t]+([A-Za-z_]\w*)",
    )
    for pattern in patterns:
        for match in re.finditer(pattern, source):
            if mask[match.start()]:
                names.add(match.group(1))
    return names


def find_lambda_expressions(
    source: str,
) -> list[tuple[int, int, int | None, int | None, int, int]]:
    """Locate lambda captures, optional parameter lists, and bodies."""
    mask = code_mask(source)
    result = []
    suffix_pattern = re.compile(
        r"\s*(?:(?:mutable|constexpr|consteval|static)\s+)*"
        r"(?:noexcept(?:\s*\([^()\n]*\))?\s*)?"
        r"(?:->[^{;\n]+\s*)?(?:requires[^{;\n]+\s*)?\{"
    )

    for capture_open, character in enumerate(source):
        if character != "[" or not mask[capture_open]:
            continue
        if capture_open > 0 and (
            source[capture_open - 1].isalnum()
            or source[capture_open - 1] in "_])"
        ):
            continue
        capture_close = find_closing_bracket(source, capture_open, mask)
        position = capture_close + 1
        while position < len(source) and source[position].isspace():
            position += 1

        # Preserve explicit lambda template parameter lists, when present.
        if position < len(source) and source[position] == "<":
            depth = 0
            for index in range(position, len(source)):
                if not mask[index]:
                    continue
                if source[index] == "<":
                    depth += 1
                elif source[index] == ">":
                    depth -= 1
                    if depth == 0:
                        position = index + 1
                        break
            else:
                continue
            while position < len(source) and source[position].isspace():
                position += 1

        parameters_open: int | None = None
        parameters_close: int | None = None
        if position < len(source) and source[position] == "(":
            parameters_open = position
            parameters_close = find_closing_paren(source, position, mask)
            suffix_start = parameters_close + 1
        else:
            suffix_start = position

        lambda_suffix = suffix_pattern.match(source[suffix_start:])
        if not lambda_suffix:
            continue
        body_open = suffix_start + lambda_suffix.end() - 1
        if body_open >= len(mask) or not mask[body_open]:
            continue
        body_close = find_closing_brace(source, body_open, mask)
        result.append(
            (
                capture_open,
                capture_close,
                parameters_open,
                parameters_close,
                body_open,
                body_close,
            )
        )
    return result


def translate_lambda_parameter_types(source: str, type_names: set[str]) -> str:
    """Use reference capture for `[]` and add `auto` to bare parameters."""
    replacements: list[tuple[int, int, str]] = []

    for (
        capture_open,
        capture_close,
        parameters_open,
        parameters_close,
        _,
        _,
    ) in find_lambda_expressions(source):
        if not source[capture_open + 1 : capture_close].strip():
            replacements.append((capture_open, capture_close + 1, "[&]"))

        if parameters_open is None or parameters_close is None:
            continue
        parameter_text = source[parameters_open + 1 : parameters_close]
        if not parameter_text.strip():
            continue
        parameters = split_top_level_commas(parameter_text)
        translated: list[str] = []
        changed = False
        for parameter in parameters:
            bare = re.fullmatch(
                r"\s*(?P<prefix>&&|&|\*)?[ \t]*"
                r"(?P<name>[A-Za-z_]\w*)"
                r"(?P<default>[ \t]*=.*)?\s*",
                parameter,
            )
            if not bare:
                translated.append(parameter.strip())
                continue
            name = bare.group("name")
            if name in type_names or name[:1].isupper():
                translated.append(parameter.strip())
                continue
            prefix = bare.group("prefix") or ""
            default = bare.group("default") or ""
            spacing = "" if prefix else " "
            translated.append(f"auto{prefix}{spacing}{name}{default}")
            changed = True

        if changed:
            replacements.append(
                (parameters_open + 1, parameters_close, ", ".join(translated))
            )

    for start, end, replacement in sorted(replacements, reverse=True):
        source = source[:start] + replacement + source[end:]
    return source


def translate_function_parameter_types(source: str, type_names: set[str]) -> str:
    """Add `auto` to bare parameters of ordinary function definitions."""
    header = re.compile(
        r"(?m)^[ \t]*(?:template[ \t]*<[^{}\r\n]+>[ \t]*)?"
        r"[A-Za-z_~][\w:<>,*& \t]*?[ \t]+"
        r"(?:[A-Za-z_]\w*::)*[A-Za-z_]\w*[ \t]*\("
    )
    suffix = re.compile(
        r"^[ \t]*(?:(?:const|noexcept|override|final)[ \t]*)*"
        r"(?:->[^{}\r\n]+)?[ \t]*\{"
    )
    mask = code_mask(source)
    replacements: list[tuple[int, int, str]] = []
    for match in header.finditer(source):
        if not mask[match.start()] or re.match(
            r"\s*(?:else|elif|if|for|while|switch|catch)\b", match[0]
        ):
            continue
        opening = match.end() - 1
        closing = find_closing_paren(source, opening, mask)
        if not suffix.match(source[closing + 1 :]):
            continue
        parameter_text = source[opening + 1 : closing]
        if not parameter_text.strip():
            continue
        parameters = split_top_level_commas(parameter_text)
        translated: list[str] = []
        changed = False
        for parameter in parameters:
            bare = re.fullmatch(
                r"\s*(?P<prefix>&&|&|\*)?[ \t]*"
                r"(?P<name>[A-Za-z_]\w*)"
                r"(?P<default>[ \t]*=.*)?\s*",
                parameter,
            )
            if not bare:
                translated.append(parameter.strip())
                continue
            name = bare.group("name")
            if name in type_names or name[:1].isupper():
                translated.append(parameter.strip())
                continue
            prefix = bare.group("prefix") or ""
            default = bare.group("default") or ""
            spacing = "" if prefix else " "
            translated.append(f"auto{prefix}{spacing}{name}{default}")
            changed = True
        if changed:
            replacements.append((opening + 1, closing, ", ".join(translated)))

    for start, end, replacement in reversed(replacements):
        source = source[:start] + replacement + source[end:]
    return source


def translate_function_return_types(source: str) -> str:
    """Give return-type-less ordinary function definitions an `auto` type."""
    header = re.compile(
        r"(?m)^(?P<indent>[ \t]*)(?P<name>[A-Za-z_]\w*)[ \t]*\("
    )
    suffix = re.compile(
        r"^[ \t]*(?:(?:const|noexcept|override|final)[ \t]*)*"
        r"(?:->[^{}\r\n]+)?[ \t]*\{"
    )
    excluded = {
        "if", "elif", "for", "while", "switch", "catch", "rep",
        "subset",
    }
    mask = code_mask(source)
    insertions: list[int] = []
    for match in header.finditer(source):
        if not mask[match.start()] or match.group("name") in excluded:
            continue
        opening = match.end() - 1
        closing = find_closing_paren(source, opening, mask)
        if suffix.match(source[closing + 1 :]):
            insertions.append(match.start("name"))
    for position in reversed(insertions):
        source = source[:position] + "auto " + source[position:]
    return source


def implicit_lambda_return_body(
    body: str, type_names: set[str], *, discard_chmax: bool = True
) -> str:
    """Return the final top-level expression, leaving final operations alone."""
    mask = code_mask(body)
    comments = comment_mask(body)
    directives = [False] * len(body)
    offset = 0
    for line in body.splitlines(keepends=True):
        if re.match(r'^[ \t]*#line\b', line):
            directives[offset : offset + len(line)] = [True] * len(line)
        offset += len(line)
    round_depth = square_depth = brace_depth = 0
    semicolons: list[int] = []
    brace_closings: list[int] = []
    for index, character in enumerate(body):
        if not mask[index] or directives[index]:
            continue
        if character == "(":
            round_depth += 1
        elif character == ")" and round_depth:
            round_depth -= 1
        elif character == "[":
            square_depth += 1
        elif character == "]" and square_depth:
            square_depth -= 1
        elif character == "{":
            brace_depth += 1
        elif character == "}" and brace_depth:
            brace_depth -= 1
            if round_depth == square_depth == brace_depth == 0:
                brace_closings.append(index)
        elif (
            character == ";"
            and round_depth == square_depth == brace_depth == 0
        ):
            semicolons.append(index)

    code_positions = [
        index
        for index, character in enumerate(body)
        if not comments[index] and not directives[index] and not character.isspace()
    ]
    if not code_positions:
        return body

    last_code = code_positions[-1]
    has_trailing_semicolon = body[last_code] == ";" and last_code in semicolons
    statement_end = last_code if has_trailing_semicolon else last_code + 1
    earlier_semicolons = [
        position for position in semicolons if position < statement_end
    ]
    statement_start = (earlier_semicolons[-1] + 1) if earlier_semicolons else 0
    for closing in brace_closings:
        following = next(
            (
                position
                for position in code_positions
                if closing < position < statement_end
            ),
            None,
        )
        if following is None:
            continue
        # A top-level block followed by a fresh token ends the preceding
        # control statement. Do not split postfix use of a lambda or object.
        if body[following].isalnum() or body[following] in "_\"'[$":
            statement_start = max(statement_start, closing + 1)
    statement_code = [
        position
        for position in code_positions
        if statement_start <= position < statement_end
    ]
    if not statement_code:
        return body
    first_code, expression_last = statement_code[0], statement_code[-1]
    clean = "".join(
        body[index] if not comments[index] and not directives[index] else " "
        for index in range(first_code, expression_last + 1)
    ).strip()
    if not clean:
        return body
    if clean == ";":
        translated = implicit_lambda_return_body(
            body[:first_code], type_names, discard_chmax=discard_chmax
        )
        return translated + body[first_code:]

    def terminate_statement() -> str:
        if has_trailing_semicolon:
            return body
        return body[: expression_last + 1] + ";" + body[expression_last + 1 :]

    statement_keyword = re.match(r"([A-Za-z_]\w*)", clean)
    if statement_keyword and statement_keyword.group(1) in {
        "break",
        "case",
        "catch",
        "co_return",
        "co_yield",
        "continue",
        "default",
        "do",
        "else",
        "for",
        "goto",
        "if",
        "rep",
        "return",
        "switch",
        "throw",
        "try",
        "typedef",
        "using",
        "while",
    }:
        return terminate_statement()

    # A type followed by a declarator is a declaration, while constructions
    # such as `pair<int,int>{x,y}` remain expressions and are returned.
    type_pattern = "|".join(
        sorted((re.escape(name) for name in type_names), key=len, reverse=True)
    )
    inferred_type = rf"(?:{type_pattern}|[A-Z][A-Za-z_0-9]*)"
    declaration = re.compile(
        r"^(?:(?:const|volatile|static|constexpr|consteval|inline)\s+)*"
        rf"{inferred_type}\b(?:\s*<[^;{{}}]*>)?"
        r"(?:\s+(?:const\s+)?|\s*[*&]+\s*)"
        r"[A-Za-z_]\w*(?:\s|=|\[|\(|\{|$)"
    )
    if declaration.match(clean):
        return terminate_statement()

    # Keep a final mutation as a statement. Operators nested in calls,
    # subscripts, braced initializers, or nested lambdas do not count here.
    expression = body[first_code : expression_last + 1]
    expression_mask = code_mask(expression)
    if discard_chmax and (call := re.match(r"chmax\s*\(", clean)):
        opening = call.end() - 1
        if find_closing_paren(expression, opening, expression_mask) == len(expression) - 1:
            return terminate_statement()
    round_depth = square_depth = brace_depth = 0
    for index, character in enumerate(expression):
        if not expression_mask[index]:
            continue
        if character == "(":
            round_depth += 1
        elif character == ")" and round_depth:
            round_depth -= 1
        elif character == "[":
            square_depth += 1
        elif character == "]" and square_depth:
            square_depth -= 1
        elif character == "{":
            brace_depth += 1
        elif character == "}" and brace_depth:
            brace_depth -= 1
        elif round_depth == square_depth == brace_depth == 0:
            pair = expression[index : index + 2]
            if pair in {"++", "--", "+=", "-=", "*=", "/=", "%=", "&=", "|=", "^="}:
                return terminate_statement()
            if character == "=":
                previous = expression[index - 1] if index else ""
                following = expression[index + 1] if index + 1 < len(expression) else ""
                if previous not in "<>=!" and following not in "=>":
                    return terminate_statement()

    result = body[:first_code] + "return " + body[first_code:]
    if not has_trailing_semicolon:
        insertion = expression_last + len("return ") + 1
        result = result[:insertion] + ";" + result[insertion:]
    return result


def translate_lambda_implicit_returns(source: str, type_names: set[str]) -> str:
    """Add an implicit return to the last expression of every lambda."""
    while True:
        changed = False
        candidates = sorted(
            find_lambda_expressions(source), key=lambda item: item[4], reverse=True
        )
        for _, _, _, _, body_open, body_close in candidates:
            body = source[body_open + 1 : body_close]
            translated = implicit_lambda_return_body(body, type_names)
            if translated == body:
                continue
            source = source[: body_open + 1] + translated + source[body_close:]
            changed = True
            break
        if not changed:
            return source


def translate_lambda_branch_implicit_returns(
    source: str, type_names: set[str], *, unbraced: bool = False
) -> str:
    """Make an expression in a lambda branch an early return."""
    branch = r"\b(?:if\s*\(|else\b)" if unbraced else r"\b(?:if\s*\(|else\s*(?=\{))"
    trivia = re.compile(r'(?:\s+|^[ \t]*#line[^\n]*\n|//[^\n]*\n|/\*.*?\*/)*', re.M | re.S)
    while True:
        mask = code_mask(source)
        changed = False
        for _, _, _, _, lambda_open, lambda_close in find_lambda_expressions(source):
            for match in re.finditer(
                branch,
                source[lambda_open + 1 : lambda_close],
            ):
                keyword = lambda_open + 1 + match.start()
                if mask[keyword]:
                    brace = lambda_open + 1 + match.end()
                    if source[brace - 1] == "(":
                        brace = find_closing_paren(source, brace - 1, mask) + 1
                    brace = trivia.match(source, brace).end()
                    if unbraced:
                        if brace >= lambda_close or source[brace] == "{":
                            continue
                        end = statement_expression_end(source, brace, mask)
                        # A written semicolon explicitly discards the value.
                        if source[end:end + 1] == ";":
                            continue
                        body = source[brace:end]
                        translated = implicit_lambda_return_body(body, type_names)
                        if translated.startswith("return "):
                            source = source[:brace] + translated + source[end:]
                            changed = True
                            break
                        continue
                    if brace < lambda_close and source[brace] == "{" and mask[brace]:
                        end = find_closing_brace(source, brace, mask)
                        body = source[brace + 1 : end]
                        normalized = re.sub(
                            r"((?:[ \t]*#line[^\r\n]*(?:\r?\n|$))+)\s*;\s*$",
                            r"\1",
                            body,
                        )
                        translated = implicit_lambda_return_body(normalized, type_names)
                        if translated != body:
                            source = source[: brace + 1] + translated + source[end:]
                            changed = True
                            break
            if changed:
                break
        if not changed:
            return source


def translate_self_recursive_lambdas(source: str) -> str:
    """Wrap explicit-self and name-recursive lambdas for normal outside calls."""
    replacements: list[tuple[int, int, str]] = []
    for start, _, parameters_open, parameters_close, body_open, body_close in (
        find_lambda_expressions(source)
    ):
        if parameters_open is None or parameters_close is None:
            continue
        parameters = split_top_level_commas(
            source[parameters_open + 1 : parameters_close]
        )
        body = source[body_open + 1 : body_close]
        body_code = "".join(
            character if enabled else " "
            for character, enabled in zip(body, code_mask(body))
        )
        explicit = False
        if len(parameters) >= 2:
            names = re.findall(r"[A-Za-z_]\w*", parameters[0])
            if names:
                self_name = names[-1]
                explicit = bool(re.search(
                    rf"\b{re.escape(self_name)}\s*\(\s*{re.escape(self_name)}\s*,",
                    body_code,
                ))
        if explicit:
            replacement = "__Y{" + source[start : body_close + 1] + "}"
            replacements.append((start, body_close + 1, replacement))
            continue

        assignment = re.search(
            r"(?:auto\s+)?([A-Za-z_]\w*)\s*=\s*$", source[max(0, start - 100) : start]
        )
        if not assignment:
            continue
        name = assignment.group(1)
        if not re.search(rf"\b{re.escape(name)}\s*\(", body_code):
            continue
        rewritten_body = body
        body_mask = code_mask(body)
        calls = [
            match
            for match in re.finditer(rf"\b{re.escape(name)}\s*\(", body)
            if body_mask[match.start()]
        ]
        for call in reversed(calls):
            rewritten_body = (
                rewritten_body[: call.start()]
                + "__ecpp_self(__ecpp_self,"
                + rewritten_body[call.end() :]
            )
        lambda_text = source[start : parameters_open + 1]
        lambda_text += "auto __ecpp_self," + source[parameters_open + 1 : body_open + 1]
        lambda_text += rewritten_body + "}"
        replacements.append((start, body_close + 1, "__Y{" + lambda_text + "}"))
    for start, end, replacement in reversed(replacements):
        source = source[:start] + replacement + source[end:]
    return source


def translate_function_implicit_returns(source: str, type_names: set[str]) -> str:
    """Add an implicit return to the final expression of ordinary functions."""
    function = re.compile(
        r"(?m)^(?P<header>[ \t]*(?:template[ \t]*<[^{}\r\n]+>[ \t]*)?"
        r"(?P<prefix>[^#;{}\r\n]*?)[ \t]+(?P<name>[A-Za-z_]\w*)"
        r"[ \t]*\([^;{}\r\n]*\)[ \t]*"
        r"(?:(?:const|noexcept|override|final)[ \t]*)*"
        r"(?:->[^{}\r\n]+)?)[ \t]*\{"
    )
    excluded = {"if", "for", "while", "switch", "catch", "rep"}
    while True:
        mask = code_mask(source)
        candidates: list[tuple[int, int]] = []
        for match in function.finditer(source):
            if not mask[match.start()] or match.group("name") in excluded:
                continue
            if "[" in match.group("header"):
                continue
            if re.search(r"\bvoid[ \t]*$", match.group("prefix")):
                continue
            opening = match.end() - 1
            candidates.append((opening, find_closing_brace(source, opening, mask)))
        changed = False
        for opening, closing in reversed(candidates):
            body = source[opening + 1 : closing]
            translated = implicit_lambda_return_body(body, type_names, discard_chmax=False)
            if translated == body:
                continue
            source = source[: opening + 1] + translated + source[closing:]
            changed = True
            break
        if not changed:
            return source


def split_top_level_commas(text: str) -> list[str]:
    """Split declarators while ignoring commas inside paired delimiters."""
    parts: list[str] = []
    start = 0
    round_depth = square_depth = brace_depth = angle_depth = 0
    for index, character in enumerate(text):
        if character == "(":
            round_depth += 1
        elif character == ")" and round_depth:
            round_depth -= 1
        elif character == "[":
            square_depth += 1
        elif character == "]" and square_depth:
            square_depth -= 1
        elif character == "{":
            brace_depth += 1
        elif character == "}" and brace_depth:
            brace_depth -= 1
        elif character == "<":
            angle_depth += 1
        elif character == ">" and angle_depth:
            angle_depth -= 1
        elif (
            character == ","
            and round_depth == square_depth == brace_depth == angle_depth == 0
        ):
            parts.append(text[start:index])
            start = index + 1
    parts.append(text[start:])
    return parts


def translate_record_aliases(source: str) -> str:
    """Translate `using S = {T field, U other};` into an aggregate struct."""
    declaration = re.compile(
        r"\busing[ \t]+(?P<name>[A-Za-z_]\w*)[ \t]*=[ \t]*\{"
    )
    mask = code_mask(source)
    replacements: list[tuple[int, int, str]] = []

    for match in declaration.finditer(source):
        if not mask[match.start()]:
            continue
        opening = match.end() - 1
        depth = 0
        closing: int | None = None
        for index in range(opening, len(source)):
            if not mask[index]:
                continue
            if source[index] == "{":
                depth += 1
            elif source[index] == "}":
                depth -= 1
                if depth == 0:
                    closing = index
                    break
        if closing is None:
            raise TranslationError(
                f"unclosed record declaration at character {match.start()}"
            )

        fields_text = source[opening + 1 : closing]
        fields = [field.strip() for field in split_top_level_commas(fields_text)]
        if len(fields) == 1 and not fields[0]:
            fields = []
        if any(not field for field in fields):
            raise TranslationError(
                f"empty field in record declaration {match.group('name')}"
            )

        expanded_fields: list[str] = []
        previous_type: str | None = None
        for field in fields:
            if re.fullmatch(r"[A-Za-z_]\w*", field):
                if previous_type is None:
                    raise TranslationError(
                        f"field {field} in record declaration "
                        f"{match.group('name')} has no preceding type"
                    )
                expanded_fields.append(f"{previous_type} {field}")
                continue
            typed_field = re.fullmatch(
                r"(?P<type>.+\S)[ \t]+(?P<name>[A-Za-z_]\w*)", field
            )
            expanded_fields.append(field)
            previous_type = (
                typed_field.group("type").strip() if typed_field else None
            )
        fields = expanded_fields

        end = closing + 1
        while end < len(source) and source[end] in " \t":
            end += 1
        if end < len(source) and source[end] == ";":
            end += 1
        field_declarations = " ".join(f"{field};" for field in fields)
        spacing = " " if field_declarations else ""
        replacement = (
            f"struct {match.group('name')} {{{spacing}{field_declarations} }};"
        )
        replacements.append((match.start(), end, replacement))

    for start, end, replacement in reversed(replacements):
        source = source[:start] + replacement + source[end:]
    return source


def binding_names(code: str) -> list[str]:
    """Return names introduced by a leading `let` or `auto`."""
    match = re.match(r"^[ \t]*(?:let|auto)[ \t]*\[([^\]\n]+)\]", code)
    if match:
        names = [name.strip() for name in match.group(1).split(",")]
        if all(re.fullmatch(r"[A-Za-z_]\w*", name) for name in names):
            return names
        return []

    match = re.match(
        r"^[ \t]*(?:let|auto)[ \t]+"
        r"([A-Za-z_]\w*(?:[ \t]*,[ \t]*[A-Za-z_]\w*)*)"
        r"[ \t]*(?==|:|\{|\()",
        code,
    )
    if not match:
        return []
    return re.findall(r"[A-Za-z_]\w*", match.group(1))


def explicit_declaration_names(code: str, type_names: set[str]) -> list[str]:
    """Recognize common C++ declarations at the beginning of a line."""
    stripped = code.lstrip()
    qualifier = re.compile(
        r"(?:const|constexpr|consteval|constinit|static|volatile|extern|"
        r"register|mutable|thread_local)[ \t]+"
    )
    while True:
        match = qualifier.match(stripped)
        if not match:
            break
        stripped = stripped[match.end() :]

    type_match = re.match(
        r"(?P<type>(?:[A-Za-z_]\w*::)*[A-Za-z_]\w*)", stripped
    )
    if not type_match:
        return []
    type_name = type_match.group("type").split("::")[-1]
    position = type_match.end()
    has_template = position < len(stripped) and stripped[position] == "<"
    # A template declaration remains recognizable without whitespace between
    # its closing `>` and the variable name, even for a lowercase custom type.
    if (
        type_name not in type_names
        and not type_name[:1].isupper()
        and not has_template
    ):
        return []

    if has_template:
        depth = 0
        while position < len(stripped):
            character = stripped[position]
            if character == "<":
                depth += 1
            elif character == ">":
                depth -= 1
                if depth == 0:
                    position += 1
                    break
            position += 1
        if depth:
            return []
    elif position < len(stripped) and not stripped[position].isspace():
        return []

    while position < len(stripped) and stripped[position].isspace():
        position += 1
    while position < len(stripped) and stripped[position] in "*&":
        position += 1
        while position < len(stripped) and stripped[position].isspace():
            position += 1

    declarators = stripped[position:]
    names: list[str] = []
    for declarator in split_top_level_commas(declarators):
        match = re.match(r"[ \t]*(?:[*&][ \t]*)*([A-Za-z_]\w*)", declarator)
        if match:
            names.append(match.group(1))
    return names


def translate_python_list_literals(
    source: str, defined_names: set[str], type_names: set[str]
) -> str:
    """Translate unambiguous Python-style list values to CTAD `vec{...}`."""
    non_variables = type_names | {
        "alignof",
        "and",
        "bitand",
        "bitor",
        "bool",
        "char",
        "const",
        "decltype",
        "false",
        "float",
        "int",
        "ld",
        "ll",
        "long",
        "new",
        "noexcept",
        "not",
        "nullptr",
        "or",
        "short",
        "signed",
        "sizeof",
        "static_cast",
        "str",
        "true",
        "unsigned",
    }

    while True:
        mask = code_mask(source)
        stack: list[int] = []
        pairs: list[tuple[int, int]] = []
        for index, character in enumerate(source):
            if not mask[index]:
                continue
            if character == "[":
                stack.append(index)
            elif character == "]" and stack:
                pairs.append((stack.pop(), index))

        replacement: tuple[int, int, str] | None = None
        for opening, closing in sorted(pairs, reverse=True):
            previous = opening - 1
            while previous >= 0 and source[previous].isspace():
                previous -= 1
            if previous >= 0 and (
                source[previous].isalnum()
                or source[previous] in "_)]}'\""
            ):
                token = re.search(r"([A-Za-z_]\w*)[ \t]*$", source[:opening])
                if not token or token.group(1) not in {"return", "co_return"}:
                    continue

            following = closing + 1
            while following < len(source) and source[following].isspace():
                following += 1
            if following < len(source):
                if source[following] == ":":
                    continue
                if source[following] == "=" and not source.startswith(
                    "==", following
                ):
                    continue
                if source[following] in "({":
                    continue
                if re.match(
                    r"(?:mutable|constexpr|consteval|static|noexcept)\b|->",
                    source[following:],
                ):
                    continue

            content = source[opening + 1 : closing]
            content_mask = code_mask(content)
            valid = True
            for identifier in re.finditer(r"\b[A-Za-z_]\w*\b", content):
                if not content_mask[identifier.start()]:
                    continue
                name = identifier.group(0)
                if name in defined_names or name in non_variables:
                    continue

                before = identifier.start() - 1
                while before >= 0 and content[before].isspace():
                    before -= 1
                after = identifier.end()
                while after < len(content) and content[after].isspace():
                    after += 1
                is_member = before >= 0 and content[before] == "."
                is_arrow_member = (
                    before >= 1 and content[before - 1 : before + 1] == "->"
                )
                is_qualified = (
                    before >= 1 and content[before - 1 : before + 1] == "::"
                ) or content.startswith("::", after)
                is_callable_or_type = (
                    after < len(content) and content[after] in "({"
                )
                if (
                    is_member
                    or is_arrow_member
                    or is_qualified
                    or is_callable_or_type
                ):
                    continue
                valid = False
                break

            if valid:
                replacement = (opening, closing + 1, f"vec{{{content}}}")
                break

        if replacement is None:
            return source
        start, end, value = replacement
        source = source[:start] + value + source[end:]


def translate_implicit_let_declarations(
    source: str, type_names: set[str]
) -> str:
    """Infer declarations for leading value and reference assignments."""
    mask = code_mask(source)
    scopes: list[set[str]] = [set()]
    output: list[str] = []
    offset = 0

    def is_defined(name: str) -> bool:
        return any(name in scope for scope in reversed(scopes))

    for line in source.splitlines(keepends=True):
        newline = ""
        body = line
        if line.endswith("\r\n"):
            body, newline = line[:-2], "\r\n"
        elif line.endswith("\n") or line.endswith("\r"):
            body, newline = line[:-1], line[-1]

        code = "".join(
            character if mask[offset + index] else " "
            for index, character in enumerate(body)
        )
        leading_closures = re.match(r"^[ \t]*(?:}[ \t]*)+", code)
        brace_scan_start = 0
        if leading_closures:
            for _ in range(leading_closures.group(0).count("}")):
                if len(scopes) > 1:
                    scopes.pop()
            brace_scan_start = leading_closures.end()
        defined_before = set().union(*scopes)

        list_match = re.search(
            r"(?:(?P<indent>^[ \t]*)|(?P<block>\{[ \t]*))\["
            r"(?P<names>[A-Za-z_]\w*(?:[ \t]*,[ \t]*[A-Za-z_]\w*)+)"
            r"\][ \t]*=(?!=)",
            code,
        )
        reference_match = re.match(
            r"^(?P<indent>[ \t]*)&[ \t]*(?P<name>[A-Za-z_]\w*)"
            r"[ \t]*=(?!=)",
            code,
        )
        name_match = re.match(
            r"^(?P<indent>[ \t]*)(?P<name>[A-Za-z_]\w*)[ \t]*=(?!=)",
            code,
        )

        inserted_names: list[str] = []
        insertion_position = 0
        declaration_in_new_block = False
        if list_match:
            candidates = re.findall(r"[A-Za-z_]\w*", list_match.group("names"))
            if len(set(candidates)) == len(candidates) and all(
                not is_defined(candidate) for candidate in candidates
            ):
                inserted_names = candidates
                insertion_position = list_match.end("indent") if list_match.group("indent") is not None else list_match.end("block")
                declaration_in_new_block = list_match.group("block") is not None
        elif reference_match and not is_defined(reference_match.group("name")):
            inserted_names = [reference_match.group("name")]
            insertion_position = len(reference_match.group("indent"))
        elif name_match and not is_defined(name_match.group("name")):
            inserted_names = [name_match.group("name")]
            insertion_position = len(name_match.group("indent"))

        if not offset or mask[offset - 1]:
            body = translate_python_list_literals(body, defined_before, type_names)
            body_mask = code_mask(body)
            code = "".join(
                character if body_mask[index] else " "
                for index, character in enumerate(body)
            )

        if inserted_names:
            body = body[:insertion_position] + "let " + body[insertion_position:]
            code = code[:insertion_position] + "let " + code[insertion_position:]
            if not declaration_in_new_block:
                scopes[-1].update(inserted_names)

        scopes[-1].update(binding_names(code))
        scopes[-1].update(explicit_declaration_names(code, type_names))
        block_names: set[str] = set()
        for loop_match in re.finditer(
            r"\bif\(int ([A-Za-z_]\w*)=\(int\)__l\d+_i;false\)\{\}else",
            code,
        ):
            block_names.add(loop_match.group(1))
        for loop_match in re.finditer(
            r"\bfor[ \t]*\([^;:\n]*\b([A-Za-z_]\w*)[ \t]*(?:=|:)",
            code,
        ):
            block_names.add(loop_match.group(1))
        for loop_match in re.finditer(
            r"\bfor[ \t]*\([ \t]*(?:let|auto)[ \t]*"
            r"\[([^\]\n]+)\][ \t]*:",
            code,
        ):
            block_names.update(re.findall(r"[A-Za-z_]\w*", loop_match.group(1)))
        if declaration_in_new_block:
            block_names.update(inserted_names)

        opening = code.find("(")
        if opening >= 0 and "{" in code[opening:]:
            depth = 0
            closing = -1
            for index in range(opening, len(code)):
                if code[index] == "(":
                    depth += 1
                elif code[index] == ")":
                    depth -= 1
                    if depth == 0:
                        closing = index
                        break
            if closing >= 0:
                for parameter in split_top_level_commas(code[opening + 1 : closing]):
                    block_names.update(
                        explicit_declaration_names(parameter.strip(), type_names)
                    )

        # The generated empty branch does not contain the loop body.
        scope_code = re.sub(r"(;false\))\{\}(else\b)", r"\1  \2", code)
        for character in scope_code[brace_scan_start:]:
            if character == "{":
                scopes.append(set())
                if block_names:
                    scopes[-1].update(block_names)
                    block_names.clear()
            elif character == "}" and len(scopes) > 1:
                scopes.pop()

        output.append(body + newline)
        offset += len(line)

    return "".join(output)


def translate_heap_type_reassignments(source: str) -> str:
    """Version a pq variable when reassignment changes its comparator type."""
    signatures: dict[str, str] = {}
    aliases: dict[str, str] = {}
    serial = 0
    output: list[str] = []
    source_mask = code_mask(source)
    offset = 0

    def replace_names(text: str, mapping: dict[str, str]) -> str:
        mask = code_mask(text)
        matches: list[tuple[int, int, str]] = []
        for name, replacement in mapping.items():
            for match in re.finditer(rf"\b{re.escape(name)}\b", text):
                if mask[match.start()]:
                    matches.append((match.start(), match.end(), replacement))
        for start, end, replacement in sorted(matches, reverse=True):
            text = text[:start] + replacement + text[end:]
        return text

    assignment = re.compile(
        r"^(?P<indent>[ \t]*)(?P<name>[A-Za-z_]\w*)[ \t]*=(?!=)[ \t]*"
        r"(?P<kind>pq|invpq)[ \t]*<(?P<type>[^;{}\r\n]+)>[ \t]*\("
    )
    for line in source.splitlines(keepends=True):
        continues_token = offset > 0 and not source_mask[offset - 1]
        offset += len(line)
        if continues_token:
            output.append(line)
            continue
        match = assignment.match("".join(
            character if enabled else " "
            for character, enabled in zip(line, code_mask(line))
        ))
        if not match:
            output.append(replace_names(line, aliases))
            continue
        name = match.group("name")
        signature = match.group("kind") + "<" + re.sub(r"\s+", "", match.group("type")) + ">"
        previous = signatures.get(name)
        if previous is None or previous == signature:
            signatures[name] = signature
            output.append(replace_names(line, aliases))
            continue
        serial += 1
        replacement = f"__ecpp_rebind_{serial}"
        prefix = replace_names(line[: match.start("name")], aliases)
        suffix_mapping = dict(aliases)
        suffix_mapping[name] = replacement
        suffix = replace_names(line[match.end("name") :], suffix_mapping)
        output.append(prefix + "let " + replacement + suffix)
        aliases[name] = replacement
        signatures[name] = signature
    return "".join(output)


def translate_let_declarations(source: str) -> str:
    """Translate `let` only when it has the shape of a variable declaration."""
    source = translate_bracket_let_declarations(source)
    source = translate_bracket_assignments(source)
    source = translate_multiple_let_declarations(source)
    # `input()` is context-convertible, but `auto x = input()` cannot provide
    # that context.  An untyped input declaration therefore defaults to str,
    # matching Python's input() and the rest of the ECPP input shorthand.
    untyped_input = re.compile(
        r"\blet(?P<spacing>[ \t]+)(?P<name>[A-Za-z_]\w*)"
        r"(?P<equals>[ \t]*=[ \t]*)input[ \t]*\([ \t]*\)"
        r"(?=[ \t]*(?:;|//|[\r\n]|$))"
    )
    input_mask = code_mask(source)
    input_matches = [
        match
        for match in untyped_input.finditer(source)
        if input_mask[match.start()]
    ]
    for match in reversed(input_matches):
        replacement = (
            f"let{match.group('spacing')}{match.group('name')}"
            f"{match.group('equals')}str(input())"
        )
        source = source[: match.start()] + replacement + source[match.end() :]
    declaration = re.compile(
        r"\blet(?=(?:[ \t]+[A-Za-z_]\w*|[ \t]*&[ \t]*[A-Za-z_]\w*|"
        r"[ \t]*\[[^\]\n]+\])"
        r"[ \t]*(?:=|:|\{|\())"
    )
    mask = code_mask(source)
    matches = []
    for match in declaration.finditer(source):
        if not mask[match.start()]:
            continue
        previous = match.start() - 1
        while previous >= 0 and source[previous] in " \t":
            previous -= 1
        if previous >= 0 and source[previous] in ".:>":
            continue
        matches.append(match)

    for match in reversed(matches):
        source = source[: match.start()] + "auto" + source[match.end() :]
    return source


def statement_expression_end(source: str, start: int, mask: list[bool]) -> int:
    """Find the end of an initializer while leaving its enclosing block intact."""
    stack: list[str] = []
    closers = {"(": ")", "[": "]", "{": "}"}
    for position in range(start, len(source)):
        if not mask[position]:
            continue
        token = source[position]
        if token in closers:
            stack.append(closers[token])
        elif stack and token == stack[-1]:
            stack.pop()
        elif not stack and token in ";\r\n}":
            return position
    return len(source)


def translate_bracket_let_declarations(source: str) -> str:
    """Allow bracket bindings to unpack both tuple-like and indexable values."""
    declaration = re.compile(
        r"\blet[ \t]*\["
        r"(?P<names>[A-Za-z_]\w*(?:[ \t]*,[ \t]*[A-Za-z_]\w*)*)"
        r"\][ \t]*=[ \t]*"
    )
    mask = code_mask(source)
    replacements: list[tuple[int, int, str]] = []
    for match in declaration.finditer(source):
        if not mask[match.start()]:
            continue
        end = statement_expression_end(source, match.end(), mask)
        value = source[match.end() : end].strip()
        if not value:
            continue
        names = [name.strip() for name in match.group("names").split(",")]
        requirements = " ".join(
            f"__u[{index}];" for index in range(len(names))
        )
        elements = ", ".join(f"__u[{index}]" for index in range(len(names)))
        replacement = (
            f"auto [{match.group('names')}] = "
            "([&](auto&& __u) { "
            f"if constexpr (requires {{ {requirements} }}) {{ "
            f"return std::tuple{{{elements}}}; "
            "} else { return std::forward<decltype(__u)>(__u); } "
            f"}})({value})"
        )
        replacements.append((match.start(), end, replacement))
    for start, end, replacement in reversed(replacements):
        source = source[:start] + replacement + source[end:]
    return source


def translate_bracket_assignments(source: str) -> str:
    """Unpack a value into existing lvalues, including after loop macros."""
    comments = comment_mask(source)
    source_mask = code_mask(source)
    output: list[str] = []
    offset = 0

    for line in source.splitlines(keepends=True):
        newline = ""
        body = line
        if line.endswith("\r\n"):
            body, newline = line[:-2], "\r\n"
        elif line.endswith("\n") or line.endswith("\r"):
            body, newline = line[:-1], line[-1]

        comment_at = len(body)
        for index in range(len(body) - 1):
            if body[index : index + 2] == "//" and comments[offset + index]:
                comment_at = index
                break
        statement = body[:comment_at]
        comment = body[comment_at:]
        trailing = statement[len(statement.rstrip()) :]
        statement = statement.rstrip()
        if statement.endswith(";"):
            statement = statement[:-1].rstrip()

        mask = source_mask[offset : offset + len(statement)]
        stack: list[int] = []
        pairs: list[tuple[int, int]] = []
        for index, character in enumerate(statement):
            if not mask[index]:
                continue
            if character == "[":
                stack.append(index)
            elif character == "]" and stack:
                pairs.append((stack.pop(), index))

        replacement: str | None = None
        for opening, closing in sorted(pairs):
            equals = closing + 1
            while equals < len(statement) and statement[equals] in " \t":
                equals += 1
            if equals >= len(statement) or statement[equals] != "=":
                continue
            if statement.startswith("==", equals):
                continue

            targets = [
                target.strip()
                for target in split_top_level_commas(
                    statement[opening + 1 : closing]
                )
            ]
            if len(targets) < 2 or not all(targets):
                continue
            prefix = statement[:opening]
            if re.search(r"\b(?:let|auto)[ \t]*$", prefix):
                continue
            end = statement_expression_end(statement, equals + 1, mask)
            value = statement[equals + 1 : end].strip()
            if not value:
                continue

            requirements = " ".join(
                f"__u[{index}];" for index in range(len(targets))
            )
            indexed_assignments = " ".join(
                f"{target} = __u[{index}];"
                for index, target in enumerate(targets)
            )
            tuple_assignments = " ".join(
                f"{target} = std::get<{index}>(__u);"
                for index, target in enumerate(targets)
            )
            replacement = (
                f"{prefix}([&](auto&& __u) {{ "
                f"if constexpr (requires {{ {requirements} }}) {{ "
                f"{indexed_assignments} "
                f"}} else {{ {tuple_assignments} }} "
                f"}})({value});"
                + statement[end + (statement[end : end + 1] == ";") :]
            )
            break

        if replacement is None:
            output.append(line)
        else:
            output.append(replacement + trailing + comment + newline)
        offset += len(line)

    return "".join(output)


def translate_multiple_let_declarations(source: str) -> str:
    """Translate `let x, y = a, b` into a structured binding."""
    code_comments = comment_mask(source)
    source_mask = code_mask(source)
    declaration = re.compile(
        r"^(?P<indent>[ \t]*)let[ \t]+"
        r"(?P<names>[A-Za-z_]\w*(?:[ \t]*,[ \t]*[A-Za-z_]\w*)+)"
        r"[ \t]*=[ \t]*(?P<values>.+?)$"
    )

    output: list[str] = []
    offset = 0
    for line in source.splitlines(keepends=True):
        newline = ""
        body = line
        if line.endswith("\r\n"):
            body, newline = line[:-2], "\r\n"
        elif line.endswith("\n") or line.endswith("\r"):
            body, newline = line[:-1], line[-1]

        comment_at = len(body)
        for index in range(len(body) - 1):
            if body[index : index + 2] == "//" and code_comments[offset + index]:
                comment_at = index
                break

        statement = body[:comment_at]
        comment = body[comment_at:]
        trailing = statement[len(statement.rstrip()) :]
        statement = statement.rstrip()
        if statement.endswith(";"):
            statement = statement[:-1].rstrip()

        match = declaration.match(statement)
        if match and source_mask[offset + match.start("names")]:
            statement = (
                f"{match.group('indent')}auto [{match.group('names')}] = "
                f"std::tuple{{{match.group('values')}}};"
            )
            output.append(statement + trailing + comment + newline)
        else:
            output.append(line)
        offset += len(line)

    return "".join(output)


def comment_mask(source: str) -> list[bool]:
    """Return a mask that is true only for characters inside comments."""
    mask = [False] * len(source)
    i = 0
    while i < len(source):
        if source.startswith("//", i):
            end = source.find("\n", i)
            if end == -1:
                end = len(source)
            for j in range(i, end):
                mask[j] = True
            i = end
        elif source.startswith("/*", i):
            end = source.find("*/", i + 2)
            end = len(source) if end == -1 else end + 2
            for j in range(i, end):
                mask[j] = True
            i = end
        elif (end := raw_string_end(source, i)) is not None:
            i = end
        elif source[i] in {'"', "'"}:
            quote = source[i]
            i += 1
            while i < len(source):
                if source[i] == "\\":
                    i += 2
                    continue
                if source[i] == quote:
                    i += 1
                    break
                i += 1
        else:
            i += 1
    return mask


def insert_line_semicolons(source: str) -> str:
    """Insert statement semicolons at newlines and consume explicit `\\`."""
    lines = source.splitlines(keepends=True)
    comments = comment_mask(source)
    code = code_mask(source)

    # A lambda expression is a statement/expression, so a lambda assigned to a
    # variable still needs a semicolon after its closing brace. Remember the
    # braces that close lambdas separately from ordinary block braces; adding
    # `;` after every `}` would also alter functions, loops, and `if`s.
    lambda_header = re.compile(
        r"(?:^|[=(:,?;]|\breturn[ \t]+)[ \t]*"
        r"\[[^\]\r\n]*\][ \t]*"
        r"(?:<[^>{}\r\n]*>[ \t]*)?"
        r"(?:\([^{}\r\n]*\)[ \t]*)?"
        r"(?:(?:mutable|constexpr|consteval|static)[ \t]*)*"
        r"(?:noexcept(?:[ \t]*\([^{}\r\n]*\))?[ \t]*)?"
        r"(?:->[^{}\r\n]+)?$"
    )
    lambda_openings: set[int] = set()
    for position, character in enumerate(source):
        if character != "{" or not code[position]:
            continue
        line_start = max(
            source.rfind("\n", 0, position),
            source.rfind("\r", 0, position),
        ) + 1
        prefix = "".join(
            source[index] if code[index] else " "
            for index in range(line_start, position)
        )
        if lambda_header.search(prefix):
            lambda_openings.add(position)

    expression_brace_openings: set[int] = set(lambda_openings)
    comma_list_openings: set[int] = set()
    vector_initializer = re.compile(
        r"\b(?:vec|vector)(?:[ \t]*<[^{}\r\n]*>)?[ \t]*$"
    )
    function_block = re.compile(
        r"\)[ \t]*(?:(?:const|noexcept|override|final)[ \t]*)*"
        r"(?:->[^{}\r\n]+)?$"
    )
    non_expression_block = re.compile(
        r"(?:^|[;}])[ \t]*(?:else|do|try|namespace\b[^{}]*)[ \t]*$"
    )
    for position, character in enumerate(source):
        if character != "{" or not code[position]:
            continue
        line_start = max(
            source.rfind("\n", 0, position),
            source.rfind("\r", 0, position),
        ) + 1
        prefix = "".join(
            source[index] if code[index] else " "
            for index in range(line_start, position)
        )
        stripped_prefix = prefix.rstrip()
        previous = stripped_prefix[-1:] if stripped_prefix else ""
        is_expression = vector_initializer.search(prefix) or (
            stripped_prefix
            and previous != ")"
            and not function_block.search(stripped_prefix)
            and not non_expression_block.search(stripped_prefix)
        )
        if is_expression:
            expression_brace_openings.add(position)
            if (
                position not in lambda_openings
                and not re.match(r"[ \t]*(?:class|struct|union)\b", stripped_prefix)
            ):
                comma_list_openings.add(position)

    expression_brace_closings: set[int] = set()
    comma_list_spans: list[tuple[int, int]] = []
    brace_stack: list[int] = []
    for position, character in enumerate(source):
        if not code[position]:
            continue
        if character == "{":
            brace_stack.append(position)
        elif character == "}" and brace_stack:
            opening = brace_stack.pop()
            if opening in expression_brace_openings:
                expression_brace_closings.add(position)
            if opening in comma_list_openings:
                comma_list_spans.append((opening, position))

    # A statement may end immediately before a block's closing brace on the
    # same physical line (`if (ok) { work(); break}`).  Newline insertion
    # cannot see that boundary, so terminate it here.  Expression braces
    # (initializers and lambdas) are deliberately excluded.
    inline_insertions: list[int] = []
    for closing, character in enumerate(source):
        if character != "}" or not code[closing]:
            continue
        if closing in expression_brace_closings:
            continue
        previous = closing - 1
        while previous >= 0 and (
            source[previous].isspace() or not code[previous]
        ):
            previous -= 1
        if previous >= 0 and source[previous] not in ";{}:":
            inline_insertions.append(closing)
    if inline_insertions:
        for position in reversed(inline_insertions):
            source = source[:position] + ";" + source[position:]
        return insert_line_semicolons(source)

    offsets: list[int] = []
    offset = 0
    for line in lines:
        offsets.append(offset)
        offset += len(line)

    bounds: list[tuple[int | None, int | None]] = []
    code_text: list[str] = []
    for line, start in zip(lines, offsets):
        body_length = len(line.rstrip("\r\n"))
        if (
            body_length < len(line)
            and not code[start + body_length]
            and not comments[start + body_length]
        ):
            bounds.append((None, None))
            code_text.append("")
            continue
        indices = [
            i
            for i in range(body_length)
            if not comments[start + i] and not line[i].isspace()
        ]
        first = indices[0] if indices else None
        last = indices[-1] if indices else None
        bounds.append((first, last))
        code_text.append(
            "".join(
                line[i]
                for i in range(body_length)
                if not comments[start + i]
            ).strip()
        )

    def next_code_line(index: int) -> str:
        for candidate in code_text[index + 1 :]:
            if candidate:
                return candidate
        return ""

    control_start = re.compile(
        r"^(?:else[ \t]+)?(?:if|for|while|switch|catch)\b[ \t]*\("
    )
    declaration_header = re.compile(r"^(?:class|struct|union|enum|namespace)\b")
    function_header = re.compile(
        r"\)\s*(?:(?:const|noexcept|override|final)\s*)*(?:->[^{]+)?$"
    )

    def is_control_header(code: str) -> bool:
        """Return true only when a line contains a bare control header."""
        match = control_start.match(code)
        if not match:
            return False
        depth = 0
        quote: str | None = None
        escaped = False
        for position in range(match.end() - 1, len(code)):
            character = code[position]
            if quote is not None:
                if escaped:
                    escaped = False
                elif character == "\\":
                    escaped = True
                elif character == quote:
                    quote = None
                continue
            if character in {'"', "'"}:
                quote = character
            elif character == "(":
                depth += 1
            elif character == ")":
                depth -= 1
                if depth == 0:
                    return not code[position + 1 :].strip()
        return False

    output: list[str] = []
    for index, line in enumerate(lines):
        newline = ""
        body = line
        if line.endswith("\r\n"):
            body, newline = line[:-2], "\r\n"
        elif line.endswith("\n") or line.endswith("\r"):
            body, newline = line[:-1], line[-1]

        first, last = bounds[index]
        if not newline or first is None or last is None:
            output.append(line)
            continue

        if body[first] == "#":
            output.append(line)
            continue

        if body[last] == "\\":
            output.append(body[:last] + body[last + 1 :] + newline)
            continue

        code = code_text[index]
        last_character = body[last]
        absolute_last = offsets[index] + last
        closes_expression = absolute_last in expression_brace_closings
        inside_comma_list = any(
            opening < absolute_last < closing
            for opening, closing in comma_list_spans
        )
        skip = last_character in ";{}:" and not closes_expression
        skip = skip or inside_comma_list
        skip = skip or code.startswith("template")
        skip = skip or code in {"else", "do", "try"}
        skip = skip or is_control_header(code)

        following = next_code_line(index)
        if following.startswith("{"):
            skip = skip or bool(declaration_header.match(code))
            skip = skip or bool(function_header.search(code))
            skip = skip or code.endswith("]")

        if skip:
            output.append(line)
        else:
            output.append(body[: last + 1] + ";" + body[last + 1 :] + newline)

    return "".join(output)


def translate_solve_rebindings(source: str) -> str:
    """Let C++ resolve the type of each straight-line inferred assignment."""
    tokens = expression_tokens(source)
    values = [token[0] for token in tokens]
    solve = next((i + 4 for i in range(len(values) - 4)
                  if values[i:i+5] == ["void", "solve", "(", ")", "{"]), None)
    if solve is None:
        return source

    inferred: set[str] = set()
    edits: list[tuple[int, int, str]] = []
    brackets = {"(": ")", "[": "]", "{": "}"}
    stack: list[str] = []
    start = solve + 1
    serial = 0
    rebindings = 0

    for i in range(start, len(tokens)):
        value = values[i]
        if not stack and value == "}":
            if rebindings:
                edits.append((tokens[i][1], tokens[i][1], "}" * rebindings))
            break
        if value in brackets:
            stack.append(brackets[value])
        elif stack and value == stack[-1]:
            stack.pop()
            if not stack and value == "}" and values[start] in {"if", "for", "while", "try", "switch", "else", "catch"}:
                start = i + 1
        if stack:
            continue
        if value == "":
            if start == i:
                start += 1
            continue
        if value != ";":
            continue
        statement = [j for j in range(start, i) if values[j]]
        start = i + 1
        if not statement:
            continue
        declaration = values[statement[0]] == "auto"
        offset = int(declaration)
        if len(statement) < offset + 3:
            continue
        name_index, equals = statement[offset:offset+2]
        name = values[name_index]
        if values[equals] != "=" or not re.fullmatch(r"[A-Za-z_]\w*", name):
            continue
        if declaration:
            inferred.add(name)
            continue
        if name not in inferred or values[statement[offset+2]] == "{":
            continue
        serial += 1
        while f"__ecpp_reassigned_{serial}" in source:
            serial += 1
        temporary = f"__ecpp_reassigned_{serial}"
        rhs_start = tokens[equals][2]
        rhs_end = tokens[i][1]
        edits.extend((
            (tokens[name_index][1], rhs_start,
             f"decltype(auto) {temporary}=__ecpp_reassign({name},("),
            (rhs_end, tokens[i][2],
             f"));{{decltype({temporary}) {name}=std::forward<decltype({temporary})>({temporary});"),
        ))
        rebindings += 1

    for start, end, replacement in reversed(edits):
        source = source[:start] + replacement + source[end:]
    return source


def wrap_solve_if_missing(source: str) -> str:
    """Treat a program without a solve definition as the body of solve()."""
    solve_definition = re.compile(r"\bvoid[ \t\r\n]+solve[ \t\r\n]*"
                                  r"\([ \t\r\n]*\)[ \t\r\n]*\{")
    mask = code_mask(source)
    for match in solve_definition.finditer(source):
        if mask[match.start()]:
            return source

    # In implicit-solve mode, treat EOF as a newline as well. This guarantees
    # that the final statement receives its semicolon even when the file has no
    # terminating newline. Re-running the pass is safe because existing
    # semicolons are left unchanged.
    body = source.rstrip("\r\n")
    if body:
        body = insert_line_semicolons(body + "\n").rstrip("\r\n")
    body = body.rstrip()
    if body:
        body += "\n"
    return 'void solve() {\n#line 1 "main.ecpp"\n' + body + "}"


def translate_solve_separator(source: str) -> str:
    """Make the part after a standalone `---` line the body of solve()."""
    separator = re.compile(r"(?m)^[ \t]*---[ \t]*(?:\r?\n|$)")
    mask = code_mask(source)
    matches = [match for match in separator.finditer(source) if mask[match.start()]]
    if not matches:
        return source
    if len(matches) != 1:
        raise TranslationError("main.ecpp may contain only one `---` solve separator")

    solve_definition = re.compile(
        r"\bvoid[ \t\r\n]+solve[ \t\r\n]*\([ \t\r\n]*\)[ \t\r\n]*\{"
    )
    for match in solve_definition.finditer(source):
        if mask[match.start()]:
            raise TranslationError(
                "`---` solve separator cannot be combined with a solve definition"
            )

    match = matches[0]
    prefix = source[: match.start()]
    suffix = source[match.end() :]
    suffix_line = source.count("\n", 0, match.end()) + 1
    if prefix and not prefix.endswith(("\n", "\r")):
        prefix += "\n"
    body = suffix.rstrip()
    if body:
        body += "\n"
    return (
        prefix
        + "void solve() {\n"
        + f'#line {suffix_line} "main.ecpp"\n'
        + body
        + "}"
    )


def translate_global_type_aliases(source: str) -> str:
    """Infer global type aliases from `S=ll` and `(S:=ll)` prefixes."""
    if not re.search(r"\bvoid[ \t\r\n]+solve[ \t\r\n]*\(", source):
        return source
    known = set(BUILTIN_TYPE_NAMES)
    known.update(declared_type_names(source))
    braced = re.compile(
        r"(?P<indent>[ \t]*)(?P<names>(?:[A-Za-z_]\w*[ \t]*=[ \t]*)+)"
        r"(?P<type>\{[^;\r\n]+\})[ \t]*;?(?P<tail>[ \t]*(?://[^\r\n]*)?\r?\n?)"
    )
    inline = re.compile(
        r"^(?P<indent>[ \t]*)(?P<name>[A-Za-z_]\w*)[ \t]*=[ \t]*"
        r"(?P<type>[A-Za-z_]\w*(?:::\w+)*(?:[ \t]*<[^;={}()]+>)?)[ \t]*;"
        r"(?P<rest>[^\r\n]*)(?P<newline>\r?\n)?$"
    )
    plain = re.compile(
        r"^(?P<indent>[ \t]*)(?P<name>[A-Za-z_]\w*)[ \t]*=[ \t]*"
        r"(?P<type>[A-Za-z_]\w*(?:::\w+)*(?:[ \t]*<[^;={}()]+>)?)"
        r"(?P<tail>[ \t]*;?[ \t]*(?://.*)?(?:\r?\n)?$)"
    )
    walrus = re.compile(
        r"^(?P<indent>[ \t]*)\([ \t]*(?P<name>[A-Za-z_]\w*)[ \t]*:=[ \t]*"
        r"(?P<type>[A-Za-z_]\w*(?:::\w+)*(?:[ \t]*<[^;={}()]+>)?)[ \t]*\)"
    )
    output: list[str] = []
    depth = 0
    source_mask = code_mask(source)
    offset = 0
    for line in source.splitlines(keepends=True):
        current = line
        at_global_scope = depth == 0 and (not offset or source_mask[offset - 1])
        depth += sum(
            1 if character == "{" else -1 if character == "}" else 0
            for index, character in enumerate(line, offset)
            if source_mask[index]
        )
        offset += len(line)
        if at_global_scope:
            group = braced.fullmatch(current)
            if group:
                wrapped = translate_braced_type_lists(f"<{group['type']}>")
                arguments = split_top_level_commas(group["type"][1:-1])
                if wrapped.startswith(("<pair<", "<tuple<")) and all(
                    (base := re.match(
                        r"(?:const\s+|volatile\s+)*([A-Za-z_]\w*)", arg.strip()
                    ))
                    and base[1] in known
                    for arg in arguments
                ):
                    names = re.findall(r"[A-Za-z_]\w*", group["names"])
                    type_text = wrapped[1:-1]
                    output.append(
                        group["indent"]
                        + "".join(f"using {name}={type_text};" for name in names)
                        + group["tail"]
                    )
                    known.update(names)
                    continue
            match = inline.match(current)
            if match and match.group("type").split("::", 1)[0].strip() in known:
                current = (
                    f'{match.group("indent")}using {match.group("name")}='
                    f'{match.group("type")};{match.group("rest").lstrip()}'
                    f'{match.group("newline") or ""}'
                )
                known.add(match.group("name"))
            else:
                match = plain.match(current)
            if match and match.re is plain and match.group("type").split("::", 1)[0].strip() in known:
                newline = "\r\n" if current.endswith("\r\n") else "\n" if current.endswith("\n") else ""
                current = (
                    f'{match.group("indent")}using {match.group("name")}='
                    f'{match.group("type")};{newline}'
                )
                known.add(match.group("name"))
            elif not (match and match.re is inline):
                match = walrus.match(current)
                if match and match.group("type").split("::", 1)[0].strip() in known:
                    current = (
                        f'{match.group("indent")}using {match.group("name")}='
                        f'{match.group("type")};'
                        + current[match.end() :].lstrip()
                    )
                    known.add(match.group("name"))
        output.append(current)
    return "".join(output)


def make_dispatchers(names: set[str]) -> str:
    """Generate compact type-aware member dispatchers."""
    dispatchers = []
    for name in sorted(names):
        dispatchers.append(
            f"template<class S,class...A>decltype(auto)__d_{name}"
            f"(S&&s,A&&...a){{if constexpr(requires{{__x_{name}("
            "std::forward<S>(s),std::forward<A>(a)...);})return "
            f"__x_{name}(std::forward<S>(s),"
            "std::forward<A>(a)...);else if constexpr(requires{"
            f"__x_{name}(s,std::forward<A>(a)...);}})return "
            f"__x_{name}(s,std::forward<A>(a)...);else return "
            f"std::forward<S>(s).{name}(std::forward<A>(a)...);}}"
        )
    return "\n".join(dispatchers)


def compact_cpp_line(line: str) -> str:
    """Remove whitespace that is not needed to keep adjacent C++ tokens apart."""
    operator_pairs = {
        "++", "--", "->", "+=", "-=", "*=", "/=", "%=", "^=", "&=", "|=",
        "<<", ">>", "<=", ">=", "==", "!=", "&&", "||", "::", ".*", "##",
    }

    def needs_space(left: str, right: str) -> bool:
        word_left = left.isalnum() or left in "_$"
        word_right = right.isalnum() or right in "_$"
        return (
            (word_left and word_right)
            or (left.isdigit() and right == ".")
            or (left == "." and right.isdigit())
            or left + right in operator_pairs
            or (left == "/" and right in "/*")
        )

    output: list[str] = []
    pending_space = False
    index = 0
    while index < len(line):
        character = line[index]
        if character.isspace():
            pending_space = True
            index += 1
            continue
        if pending_space and output and needs_space(output[-1][-1], character):
            output.append(" ")
        pending_space = False
        if (end := raw_string_end(line, index)) is not None:
            output.append(line[index:end])
            index = end
        elif character in {'"', "'"}:
            quote = character
            start = index
            index += 1
            while index < len(line):
                if line[index] == "\\":
                    index += 2
                elif line[index] == quote:
                    index += 1
                    break
                else:
                    index += 1
            output.append(line[start:index])
        else:
            output.append(character)
            index += 1
    return "".join(output)


def shorten_internal_identifiers(source: str) -> str:
    """Shorten translator-owned reserved identifiers without touching user text."""
    substitutions = [
        (r"__l(\d+)_end", r"__e\1"),
        (r"__l(\d+)_step", r"__s\1"),
    ]
    for pattern, replacement in substitutions:
        mask = code_mask(source)
        matches = [
            match for match in re.finditer(pattern, source) if mask[match.start()]
        ]
        for match in reversed(matches):
            value = match.expand(replacement)
            source = source[: match.start()] + value + source[match.end() :]
    return source


def minify_generated_cpp(source: str) -> str:
    """Join ordinary generated C++ lines while preserving directive boundaries."""
    output: list[str] = []
    pending: list[str] = []
    continued_directive = False
    mask = code_mask(source)
    offset = 0

    def flush() -> None:
        if pending:
            output.append(compact_cpp_line(" ".join(pending)))
            pending.clear()

    for physical_line in source.splitlines(keepends=True):
        line = physical_line.removesuffix("\n").removesuffix("\r")
        starts_in_multiline_token = offset > 0 and not mask[offset - 1]
        ends_in_multiline_token = len(line) < len(physical_line) and not mask[offset + len(line)]
        offset += len(physical_line)
        if starts_in_multiline_token or ends_in_multiline_token:
            flush()
            output.append(line)
            continue
        stripped = line.strip()
        comments = comment_mask(line)
        has_line_comment = any(
            line.startswith("//", index) and comments[index]
            for index in range(max(0, len(line) - 1))
        )
        directive = stripped.startswith("#") or continued_directive
        if directive or stripped.startswith("//") or has_line_comment:
            flush()
            output.append(line.rstrip())
            continued_directive = directive and line.rstrip().endswith("\\")
        elif stripped:
            pending.append(compact_cpp_line(stripped))
            continued_directive = False
    flush()
    return "\n".join(output)


def specialize_local_mode(source: str, judge: bool | None) -> str:
    """Fold LOCAL/ONLINE_JUDGE branches when the output mode is known."""
    if judge is None:
        return source
    startup = re.compile(
        r"\A#ifndef ONLINE_JUDGE\s*\n#define LOCAL\s*\n"
        r"constexpr bool local=true;\s*\n#else\s*\n"
        r"(?P<submit>(?:#pragma[^\n]*\n)+)"
        r"constexpr bool local=false;\s*\n#endif\s*\n"
    )
    match = startup.match(source)
    if not match:
        raise TranslationError("could not specialize LOCAL startup block")
    submit_pragmas = (
        '_Pragma("GCC optimize(\\"Ofast,unroll-loops\\")") '
        '_Pragma("GCC target(\\"avx2\\")")\n'
    )
    source = source[match.end() :]
    if not judge:
        source, count = re.subn(
            r"\A((?:#include[^\n]*\n)+)",
            lambda item: item.group(1) + submit_pragmas,
            source,
            count=1,
        )
        if count != 1:
            raise TranslationError("could not place submission pragmas")
    conditional = re.compile(
        r"(?ms)^#ifdef LOCAL[ \t]*\r?\n(?P<judge>.*?)"
        r"^#else[ \t]*\r?\n(?P<submit>.*?)^#endif[ \t]*(?:\r?\n|$)"
    )
    source, count = conditional.subn(
        lambda item: item.group("judge" if judge else "submit"), source
    )
    if count == 0:
        raise TranslationError("could not specialize LOCAL main block")
    if judge:
        source = source.replace("if constexpr(!local)return;", "")
    else:
        source = re.sub(
            r"template<class T,class\.\.\.Ts>void debug_\([^{}]*\)\{[^{}]*\}"
            r"template<class T,class\.\.\.Ts>void debug\([^{}]*\)\{[^{}]*\}",
            "",
            source,
            count=1,
        )
    return source


def remove_submission_diagnostics(source: str, acl_include: bool) -> str:
    """Remove runtime assertions and debug calls from submitted code."""
    mask = code_mask(source)
    edits = []
    covered = -1
    for match in re.finditer(r"(?<![\w.:>])(?:assert|debug_?)[ \t]*\(", source):
        if not mask[match.start()] or match.start() < covered:
            continue
        start = match.start()
        end = find_closing_paren(source, match.end() - 1, mask) + 1
        before = start - 1
        after = end
        while before >= 0 and source[before].isspace():
            before -= 1
        while after < len(source) and source[after].isspace():
            after += 1
        if after < len(source) and source[after] == ",":
            end = after + 1
        elif before >= 0 and source[before] == ",":
            start = before
        elif (after < len(source) and source[after] == ";"
              and before >= 0 and source[before] in "{}"):
            # A block boundary permits dropping the entire statement.
            end = after + 1
        edits.append((start, end))
        covered = end
    for start, end in reversed(edits):
        source = source[:start] + source[end:]
    # Disable assertions in externally included ACL headers.
    return "#define NDEBUG\n" + source if acl_include else source



def prune_submission_library(library: str, program: str, *,
                             omit_unused_acl: bool = False) -> str | None:
    """Conservatively retain declarations reachable by C++ identifier use.

    Operators and unclassified declarations are roots. All overloads of a
    reachable name are retained; namespaces retain their wrappers and are
    visited individually.
    """
    tokens = expression_tokens(library)
    values = [token[0] for token in tokens]
    identifier = re.compile(r"[A-Za-z_]\w*\Z")
    pairs = {}
    stack = []
    matching = {")": "(", "]": "[", "}": "{"}
    for i, value in enumerate(values):
        if value in matching.values():
            stack.append(i)
        elif value in matching:
            if not stack or values[stack[-1]] != matching[value]:
                return None if omit_unused_acl else library
            pairs[stack.pop()] = i
    if stack:
        return None if omit_unused_acl else library
    openings = {end: start for start, end in pairs.items()}

    units = []
    # ADL can invoke these names even when no corresponding token occurs in
    # the program (structured bindings, range-for, standard algorithms).
    implicit = {"main", "solve", "get", "begin", "end", "swap", "iter_swap",
                "iter_move", "size", "data", "empty", "operator"}

    def skip_templates(start, end):
        while start + 1 < end and values[start:start + 2] == ["template", "<"]:
            depth = 1
            i = start + 2
            while i < end and depth:
                if values[i] in ("(", "[", "{") and i in pairs:
                    i = pairs[i] + 1
                    continue
                depth += (values[i] == "<") - (values[i] == ">")
                i += 1
            if depth:
                return end
            start = i
        return start

    def declaration_name(start, end, brace):
        head = skip_templates(start, end)
        if head >= end:
            return None
        if values[head] in {"struct", "class", "union", "enum"}:
            name = head + 1
            if values[head] == "enum" and values[name] in {"class", "struct"}:
                name += 1
            if name < end and identifier.fullmatch(values[name]):
                # A declarator after the closing brace may name a variable.
                if brace is None or pairs[brace] + 2 == end:
                    return values[name]
            return None
        if values[head] == "using":
            if head + 2 < end and values[head + 2] == "=":
                return values[head + 1]
            return None
        if values[head] == "requires":
            return None
        if "operator" in values[head:brace if brace is not None else end]:
            return None
        i = head
        while i < (brace if brace is not None else end):
            token = values[i]
            if token == "=":
                break
            if token == "(" and i in pairs:
                name = values[i - 1]
                if (i > head and identifier.fullmatch(name)
                        and name not in {"decltype", "alignas", "noexcept", "requires",
                                         "__attribute__", "sizeof", "_Pragma"}):
                    if brace is not None and pairs[i] < brace:
                        return name
                    break
                i = pairs[i] + 1
                continue
            i += 1
        # These library objects have no externally visible initialization
        # effects other than construction of the object itself.
        known_objects = {"Fac": "fac", "EcppArgCmp": "argcmp"}
        for i in range(head, min(end - 1, head + 5)):
            if known_objects.get(values[i]) == values[i + 1]:
                return values[i + 1]
        return None

    def visit(start, end):
        i = start
        while i < end:
            first = i
            if values[i] == "":
                i += 1
                continue
            if values[i] == "_Pragma" and i + 1 in pairs:
                i = pairs[i + 1] + 1
                continue
            if values[i] == ";":
                i += 1
                continue
            brace = None
            while i < end:
                value = values[i]
                if value in ("(", "[") and i in pairs:
                    i = pairs[i] + 1
                    continue
                if value == "{" and i in pairs:
                    closing = pairs[i]
                    if values[first] == "namespace" and "=" not in values[first:i]:
                        if values[first + 1] in {"atcoder", "z"}:
                            visit(i + 1, closing)
                        else:
                            words = {v for v in values[first:closing + 1] if identifier.fullmatch(v)}
                            name = values[first + 1] if i == first + 2 else None
                            units.append((tokens[first][1], tokens[closing][2], name, words))
                        i = closing + 1
                        break
                    # A requires-expression may precede a function definition.
                    if (i > first and values[i - 1] == "requires") or (
                            i - 1 in openings and values[i - 1] == ")"
                            and openings[i - 1] > first
                            and values[openings[i - 1] - 1] == "requires"):
                        i = closing + 1
                        continue
                    brace = i
                    i = closing + 1
                    if i < end and values[i] == ";":
                        i += 1
                    elif i < end and values[i] == ",":
                        # Multiple declarators with braced initializers.
                        continue
                    elif values[skip_templates(first, i)] in {"struct", "class", "union", "enum"}:
                        # Preserve a member or variable declared after the type.
                        while i < end and values[i] != ";":
                            if values[i] in ("(", "[", "{") and i in pairs:
                                i = pairs[i] + 1
                            else:
                                i += 1
                        if i < end:
                            i += 1
                    break
                if value == ";":
                    i += 1
                    break
                i += 1
            if values[first] == "namespace" and brace is None and i > first and values[i - 1] == "}":
                continue
            if i <= first:
                return
            name = declaration_name(first, i, brace)
            words = {v for v in values[first:i] if identifier.fullmatch(v)}
            units.append((tokens[first][1], tokens[i - 1][2], name, words))

    visit(0, len(tokens))
    by_name = {}
    for i, (_, _, name, _) in enumerate(units):
        if name is not None:
            by_name.setdefault(name, []).append(i)
    needed = set()
    pending = list(implicit)
    for value, start, end in expression_tokens(program):
        if identifier.fullmatch(value):
            pending.append(value)
        elif value == "":
            directive = program[start:end]
            if "##" in directive or directive.rstrip().endswith("\\"):
                # Token pasting and macro continuations obscure dependencies.
                return None if omit_unused_acl else library
            if omit_unused_acl and re.match(r"\s*#\s*include\b", directive):
                return None
            pending.extend(re.findall(r"[A-Za-z_]\w*", directive))

    if omit_unused_acl:
        # ACL public entry points and the namespace used by the embedded ACL.
        # Follow references backwards through the ECPP helpers so indirect
        # usage (for example fac.c or Poly) also retains the embedded library.
        acl_names = {
            "atcoder", "modint", "modint998244353", "modint1000000007",
            "static_modint", "dynamic_modint", "dsu", "fenwick_tree",
            "segtree", "lazy_segtree", "mf_graph", "mcf_graph", "scc_graph",
            "two_sat", "convolution", "convolution_ll", "suffix_array",
            "lcp_array", "z_algorithm", "floor_sum", "pow_mod", "inv_mod",
            "crt",
        }
        dependent = set()
        changed = True
        while changed:
            changed = False
            for i, (_, _, name, words) in enumerate(units):
                if i not in dependent and acl_names.intersection(words):
                    dependent.add(i)
                    changed = True
                    if name is not None:
                        acl_names.add(name)
        if (acl_names | {"mod"}).intersection(pending) or re.search(r"\b(?:z|internal)\s*::", program):
            return None
        # Keep every non-ACL definition, including local diagnostics.
        # Preserve the original newline count for source locations.
        for i in sorted(dependent, reverse=True):
            start, end, _, _ = units[i]
            library = library[:start] + "\n" * library[start:end].count("\n") + library[end:]
        return library.replace("//__ACL_SLOT__", "")

    for i, (_, _, name, words) in enumerate(units):
        if name is None:
            needed.add(i)
            pending.extend(words)
    seen = set()
    while pending:
        name = pending.pop()
        if name in seen:
            continue
        seen.add(name)
        for i in by_name.get(name, ()):
            if i not in needed:
                needed.add(i)
                pending.extend(units[i][3])
    for i in range(len(units) - 1, -1, -1):
        if i not in needed:
            start, end, _, _ = units[i]
            library = library[:start] + library[end:]
    return library


def original_source_comment(source: str) -> str:
    """Render only the specification link and original source comments."""
    normalized = source.replace("\r\n", "\n").replace("\r", "\n")
    lines = normalized.splitlines()
    commented_lines = []
    for line in lines:
        # A backslash immediately before a physical newline splices the next
        # line before C++ removes comments. Keep it away from the newline so
        # generated C++ can never become part of the comment.
        suffix = " " if line.endswith("\\") else ""
        commented_lines.append(f"// {line}{suffix}")

    return "// https://github.com/es142857/Extended-C-Specification-for-AtCoder\n" + "".join(
        line + "\n" for line in commented_lines
    )


def translate(
    preamble: Path,
    program: Path,
    *,
    include_source_comment: bool = True,
    include_line_directives: bool = True,
    judge_mode: bool | None = None,
    acl_include: bool = False,
    submit_timeout_us: int | None = None,
) -> str:
    sources = {
        "preamble.ecpp": preamble.read_text(encoding="utf-8"),
        "main.ecpp": program.read_text(encoding="utf-8"),
    }
    sources["preamble.ecpp"], embedded_acl = extract_embedded_acl(
        sources["preamble.ecpp"]
    )
    preamble_source = specialize_local_mode(sources["preamble.ecpp"], judge_mode)
    if submit_timeout_us is not None:
        seconds, microseconds = divmod(submit_timeout_us, 1_000_000)
        preamble_source, count = re.subn(
            r'(?m)^solve\(\);$',
            'signal(SIGALRM,[](int){_Exit(124);});'
            f'itimerval timer{{{{0,0}},{{{seconds},{microseconds}}}}};'
            'if(setitimer(ITIMER_REAL,&timer,nullptr)!=0)_Exit(1);'
            'solve();',
            preamble_source,
            count=1,
        )
        if count != 1:
            raise TranslationError("could not arm the submission timer before solve()")
        preamble_source = "#include<sys/time.h>\n" + preamble_source
    record_preamble = translate_braced_type_lists(
        translate_record_aliases(preamble_source)
    )
    record_main = translate_container_type_names(
        translate_braced_type_lists(
            translate_record_aliases(
                translate_global_type_aliases(
                    translate_solve_separator(
                        translate_line_continuations(sources["main.ecpp"])
                    )
                )
            )
        )
    )
    record_main = translate_priority_queue_types(record_main)
    translated_preamble, extension_names = translate_declarations(record_preamble)
    translated_main, main_extension_names = translate_declarations(record_main)
    translated_preamble = translate_macro_syntax(translated_preamble)
    if main_extension_names:
        names = ", ".join(sorted(main_extension_names))
        raise TranslationError(
            "extension method declarations belong in preamble.ecpp "
            f"(found in main.ecpp: {names})"
        )

    type_names = declared_type_names(translated_preamble) | declared_type_names(
        translated_main
    )
    translated_main = split_top_level_statements(translated_main)
    translated_main = translate_string_literals(translated_main)
    translated_main = translate_inferred_for_loops(translated_main)
    translated_main = translate_lambda_parameter_types(translated_main, type_names)
    translated_main = translate_function_return_types(translated_main)
    translated_main = translate_function_parameter_types(translated_main, type_names)
    translated_main = translate_walrus_expressions(translated_main)
    translated_main = translate_chained_assignments(translated_main)
    translated_main = translate_slice_expressions(translated_main)
    translated_main = translate_pair_member_aliases(translated_main)
    translated_main = translate_inferred_pairs(translated_main)
    translated_main = translate_macro_syntax(translated_main)
    translated_main = translate_bound_calls(translated_main)
    translated_main = translate_count_calls(translated_main)
    translated_main = translate_iota_calls(translated_main)
    translated_main = translate_inferred_bool_matrices(translated_main)
    translated_main = translate_heap_type_reassignments(translated_main)
    implicit_main = translate_implicit_let_declarations(
        translated_main,
        type_names,
    )
    implicit_main = translate_function_map_calls(implicit_main)
    implicit_main = translate_python_arithmetic(implicit_main, type_names)
    implicit_main = translate_while_conditions(implicit_main)
    implicit_main = translate_graph_sources(implicit_main)

    main_body = translate_casts(
        translate_let_declarations(
            translate_calls(implicit_main, extension_names)
        )
    )
    main_body = translate_lambda_branch_implicit_returns(main_body, type_names, unbraced=True)
    main_body = insert_line_semicolons(main_body)
    main_body = translate_function_implicit_returns(main_body, type_names)
    main_body = translate_lambda_branch_implicit_returns(main_body, type_names)
    main_body = translate_lambda_implicit_returns(main_body, type_names)
    main_body = translate_self_recursive_lambdas(main_body)

    translated = {
        "preamble.ecpp": translate_casts(
            translate_let_declarations(translated_preamble)
        ),
        "main.ecpp": translate_sequence_indices(
            translate_chained_comparisons(
                translate_solve_rebindings(wrap_solve_if_missing(main_body)), type_names
            ),
            type_names,
        ),
    }
    without_acl = None
    if judge_mode is not None and embedded_acl is not None:
        without_acl = prune_submission_library(
            translated["preamble.ecpp"], translated["main.ecpp"],
            omit_unused_acl=True,
        )
    if without_acl is not None:
        translated["preamble.ecpp"] = without_acl
    elif acl_include:
        header = "#include<bits/stdc++.h>"
        if header not in translated["preamble.ecpp"]:
            raise TranslationError("preamble.ecpp must include <bits/stdc++.h>")
        translated["preamble.ecpp"] = translated["preamble.ecpp"].replace(
            header, header + "\n#include<atcoder/all>", 1
        )
        translated["preamble.ecpp"] = translated["preamble.ecpp"].replace(
            "//__ACL_SLOT__\n", "", 1
        )
    elif embedded_acl is None:
        translated["preamble.ecpp"] = embed_atcoder_library(
            translated["preamble.ecpp"], preamble.parent / "ac-library"
        )
    else:
        translated["preamble.ecpp"] = inject_embedded_acl(
            translated["preamble.ecpp"], embedded_acl
        )

    source_comment = (
        original_source_comment(sources["main.ecpp"])
        if include_source_comment
        else ""
    )
    library = translated["preamble.ecpp"].rstrip() + "\n" + make_dispatchers(extension_names) + "\n"
    if judge_mode is False:
        library = prune_submission_library(library, translated["main.ecpp"])
    generated = (
        '#line 1 "preamble.ecpp"\n'
        + library
        + '#line 1 "main.ecpp"\n'
        + translated["main.ecpp"].rstrip()
        + "\n"
    )
    if judge_mode is False:
        generated = remove_submission_diagnostics(generated, acl_include and without_acl is None)
    if not include_line_directives:
        mask = code_mask(generated)
        generated = re.sub(
            r'(?m)^[ \t]*#line[^\r\n]*(?:\r?\n|$)',
            lambda match: "" if mask[match.start()] else match[0],
            generated,
        )
    return source_comment + shorten_internal_identifiers(minify_generated_cpp(generated))


def main() -> int:
    parser = argparse.ArgumentParser(description="Translate Extended C++ to C++")
    parser.add_argument("preamble", type=Path)
    parser.add_argument("program", type=Path)
    parser.add_argument("output", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--judge", action="store_true")
    mode.add_argument("--submit", action="store_true")
    parser.add_argument(
        "--acl-include",
        action="store_true",
        help="emit #include <atcoder/all> instead of the embedded ACL",
    )
    parser.add_argument("--time-limit", metavar="SECONDS", help="arm a submission timer")
    args = parser.parse_args()
    submit_timeout_us = None
    if args.time_limit is not None:
        if not args.submit or not re.fullmatch(r"[0-9]{1,9}(?:\.[0-9]{1,6})?", args.time_limit):
            parser.error("--time-limit requires --submit and a positive decimal number")
        whole, _, fraction = args.time_limit.partition(".")
        submit_timeout_us = int(whole) * 1_000_000 + int(fraction.ljust(6, "0"))
        if not submit_timeout_us:
            parser.error("--time-limit must be greater than zero")
    try:
        output = translate(
            args.preamble,
            args.program,
            include_source_comment=not args.judge,
            include_line_directives=not args.submit,
            judge_mode=True if args.judge else False if args.submit else None,
            acl_include=args.acl_include,
            submit_timeout_us=submit_timeout_us,
        )
        args.output.write_text(output, encoding="utf-8")
    except (OSError, TranslationError) as error:
        print(f"ecpp: error: {error}", file=sys.stderr)
        return 1
    print(f"Translated {args.program.name} -> {args.output.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


