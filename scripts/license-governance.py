#!/usr/bin/env python3
"""Advisory SPDX license-expression parser for FSA license governance.

This parser preserves expression semantics; it does not decide legal compatibility.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

TOKEN = re.compile(r"\s*(\(|\)|\bAND\b|\bOR\b|\bWITH\b|[A-Za-z0-9][A-Za-z0-9.+:-]*)", re.I)


class ExpressionError(ValueError):
    pass


def tokenize(expression: str) -> list[str]:
    expression = expression.strip()
    tokens: list[str] = []
    pos = 0
    while pos < len(expression):
        match = TOKEN.match(expression, pos)
        if not match:
            raise ExpressionError(f"unexpected character at offset {pos}")
        tokens.append(match.group(1))
        pos = match.end()
    if not tokens:
        raise ExpressionError("license expression is empty")
    return tokens


class Parser:
    def __init__(self, tokens: list[str]):
        self.tokens = tokens
        self.index = 0

    def peek(self) -> str | None:
        return self.tokens[self.index] if self.index < len(self.tokens) else None

    def take(self) -> str:
        token = self.peek()
        if token is None:
            raise ExpressionError("unexpected end of expression")
        self.index += 1
        return token

    def parse(self):
        node = self.parse_or()
        if self.peek() is not None:
            raise ExpressionError(f"unexpected token: {self.peek()}")
        return node

    def parse_or(self):
        node = self.parse_and()
        while self.peek() and self.peek().upper() == "OR":
            self.take()
            node = {"op": "OR", "left": node, "right": self.parse_and()}
        return node

    def parse_and(self):
        node = self.parse_with()
        while self.peek() and self.peek().upper() == "AND":
            self.take()
            node = {"op": "AND", "left": node, "right": self.parse_with()}
        return node

    def parse_with(self):
        node = self.parse_atom()
        if self.peek() and self.peek().upper() == "WITH":
            self.take()
            exception = self.take()
            if exception.upper() in {"AND", "OR", "WITH"} or exception in {"(", ")"}:
                raise ExpressionError("WITH must be followed by an exception identifier")
            node = {"op": "WITH", "license": node, "exception": exception}
        return node

    def parse_atom(self):
        token = self.take()
        if token == "(":
            node = self.parse_or()
            if self.peek() != ")":
                raise ExpressionError("missing closing parenthesis")
            self.take()
            return node
        if token == ")" or token.upper() in {"AND", "OR", "WITH"}:
            raise ExpressionError(f"expected license identifier, got {token}")
        return {"op": "LICENSE", "id": token}


def parse_expression(expression: str):
    return Parser(tokenize(expression)).parse()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("expression", help="SPDX license expression")
    args = parser.parse_args()
    try:
        result = {"expression": args.expression, "ast": parse_expression(args.expression),
                  "assessment": "syntax_parsed_only",
                  "notice": "Parsing is not license identification, compatibility advice, or legal advice."}
    except ExpressionError as exc:
        print(json.dumps({"expression": args.expression, "error": str(exc)}))
        return 2
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
