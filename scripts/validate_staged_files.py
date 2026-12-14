"""Read-only validation of already-staged CloudOpt source files.

Only the Git index and allowlisted staged source blobs are read. This tool
never stages, commits, pushes, initializes Git, or opens runtime/evidence files.
"""

from __future__ import annotations

import ast
import os
import re
import subprocess
import sys
from pathlib import Path

ALLOWLIST = "SOURCE_STAGING_ALLOWLIST.txt"
GITIGNORE = ".gitignore"

EXPECTED_PREFIXES = {
    "backend/app/": frozenset({".py"}),
    "backend/tests/": frozenset({".py"}),
    "frontend/src/": frozenset({".ts", ".tsx", ".js", ".jsx", ".css"}),
    "scripts/": frozenset({".py", ".ps1"}),
    "docs/": frozenset({".md"}),
}
EXPECTED_FILES = frozenset(
    {
        ".gitignore",
        ".github/copilot-instructions.md",
        ALLOWLIST,
        "scripts/validate_staged_files.py",
        "frontend/index.html",
        "frontend/vite.config.ts",
        "README.md",
        "EXPERIENCE_ACCEPTANCE.md",
        "NEXT_PROVIDER_PHASE.md",
        "PROJECT_STATE.md",
        "UPGRADE.md",
        "VALIDATION_GATE.md",
        "backend/requirements.txt",
        "frontend/package.json",
        "frontend/package-lock.json",
    }
)
REQUIRED_IGNORE_RULES = frozenset(
    {
        "/backend/data/",
        "/data/",
        "/runtime/",
        "**/data/",
        "**/runtime/",
        "**/.env",
        "**/.env.*",
        "**/.env-*",
        "**/*.env",
        "**/*.env.*",
        "**/*.env-*",
        "*.pem",
        "*.key",
        "*.pfx",
        "*.p12",
        "*.p8",
        "*.der",
        "*.crt",
        "**/backups/",
        "**/backup-*/",
        "*.log",
        "**/__pycache__/",
        "**/.cache/",
        "**/generated-reports/",
        "**/generated_reports/",
    }
)

PROHIBITED_PATH_PARTS = frozenset(
    {
        ".venv",
        "venv",
        "node_modules",
        "backups",
        "backup",
        "runtime",
        "data",
        "secrets",
        "credentials",
        "customer",
        "customers",
        "customer-manifests",
        "customer_manifests",
        "customer-evidence",
        "customer_evidence",
        "runtime-evidence",
        "runtime_evidence",
        "evidence",
        "evidences",
        "evidence-data",
        "evidence_data",
        "evidence-exports",
        "evidence_exports",
        "grants",
        "manifests",
        "reports",
        "exports",
        "artifacts",
        "__pycache__",
        ".pytest_cache",
        ".mypy_cache",
        ".ruff_cache",
        ".cache",
        ".vite",
        ".next",
        ".turbo",
        ".parcel-cache",
        "tmp",
        "temp",
    }
)
PROHIBITED_SUFFIXES = frozenset(
    {
        ".env",
        ".pem",
        ".key",
        ".pfx",
        ".p12",
        ".p7b",
        ".p8",
        ".jks",
        ".cer",
        ".crt",
        ".der",
        ".ppk",
        ".asc",
        ".gpg",
        ".kdb",
        ".srl",
        ".mobileprovision",
        ".provisionprofile",
        ".token",
        ".log",
        ".pdf",
        ".docx",
        ".xlsx",
        ".pptx",
        ".pyc",
        ".csv",
        ".ndjson",
        ".parquet",
    }
)
SOURCE_SUFFIXES = frozenset(
    {".py", ".ts", ".tsx", ".js", ".jsx", ".css", ".ps1", ".md", ".txt", ".json", ".html"}
)
PRIVATE_MATERIAL_PATTERN = re.compile(
    r"-----BEGIN (?:[A-Z0-9 ]* )?(?:PRIVATE KEY|CERTIFICATE|PGP PRIVATE KEY BLOCK)-----",
    re.IGNORECASE,
)
SECRET_PATTERNS = (
    PRIVATE_MATERIAL_PATTERN,
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9_]{20,}|glpat-[A-Za-z0-9_-]{20,})\b"),
    re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{20,}\b"),
    re.compile(r"\bAIza[0-9A-Za-z_-]{30,}\b"),
    re.compile(r"\bsk_(?:live|test)_[A-Za-z0-9]{16,}\b"),
    re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b"),
    re.compile(r"(?i)\b(?:SharedAccessSignature|AccountKey|sig)\s*=\s*[^;\s&]{8,}"),
    re.compile(r"(?i)\bhttps?://[^/\s:@]+:[^/\s@]{4,}@"),
    re.compile(
        r"""(?i)\b(?:client[_-]?secret|password|passwd|access[_-]?token|refresh[_-]?token|"""
        r"""api[_-]?key|secret[_-]?key|private[_-]?key|connection[_-]?string)\b"""
        r"""\s*[:=]\s*(?:"[^"\r\n]*"|'[^'\r\n]*'|[^\s,;#]+)"""
    ),
)
SENSITIVE_ASSIGNMENT_FIELDS = frozenset(
    {
        "clientsecret",
        "password",
        "passwd",
        "accesstoken",
        "refreshtoken",
        "apikey",
        "secretkey",
        "privatekey",
        "connectionstring",
    }
)
PLACEHOLDER_OR_REFERENCE = re.compile(
    r"""(?ix)^(?:$|none|null|true|false|example|sample|placeholder|"""
    r"""your[_ -].*|replace[_ -]?me|change[_ -]?me|<[^>]*>|\$\{.*\}|"""
    r"""%[^%]+%|\$env:.*|os\.getenv.*|os\.environ.*|getenv.*|"""
    r"""process\.env.*|settings\..*|config\..*|token_response\..*)$"""
)
SCOPE_LITERAL_PATTERN = re.compile(
    r"""(?ix)
    (?:"|')?(?:customer|tenant|subscription|run)(?:[_-](?:id|key))?(?:"|')?
    \s*[:=]\s*(?:"([^"\r\n]+)"|'([^'\r\n]+)')
    """
)
SCOPE_ID_PATTERN = re.compile(
    r"\b(?:AZRUN|AZLIVE|AZPRA|AZFED|AZEVID)[-_][A-Z0-9-]{6,}\b|"
    r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-"
    r"[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b"
)
COUNT_ASSERTION_PATTERN = re.compile(
    r"""(?ix)
    (?:resource|control|applicable|resolved|partial|finding|confirmed[_ ]finding|
       recommendation|candidate|subscription|record|critical|savings?)[_ ]?
       (?:count|total|findings?|resources?|controls?|items?)?
    [^\r\n]{0,100}?
    (?:==|!=|>=|<=|-eq\b|-ne\b|should\s+-be\b)
    \s*['"]?\s*\d+\b
    """
)
ASSERT_EQUAL_COUNT_PATTERN = re.compile(
    r"""(?ix)
    assert(?:Equal|_equal)\s*\(\s*([^,\r\n]+)\s*,\s*\d+\s*\)
    """
)
ASSERT_EQUAL_REVERSED_COUNT_PATTERN = re.compile(
    r"""(?ix)
    assert(?:Equal|_equal)\s*\(\s*\d+\s*,\s*([^\r\n)]+)\)
    """
)


class ValidationError(Exception):
    """An expected validation failure; callers must not display its details."""


def workspace_root() -> Path:
    try:
        return Path(__file__).resolve().parents[1]
    except Exception as exc:
        raise ValidationError from exc


def git_bytes(*args: str, cwd: Path | None = None) -> bytes:
    try:
        result = subprocess.run(
            ["git", *args],
            cwd=cwd or workspace_root(),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            check=False,
            shell=False,
            env={**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_OPTIONAL_LOCKS": "0"},
        )
    except Exception as exc:
        raise ValidationError from exc
    if result.returncode:
        raise ValidationError
    return result.stdout


def decode_path_list(raw: bytes) -> list[str]:
    try:
        return [entry.decode("utf-8") for entry in raw.split(b"\0") if entry]
    except UnicodeDecodeError as exc:
        raise ValidationError from exc


def parse_allowlist(contents: bytes) -> None:
    try:
        lines = contents.decode("utf-8").splitlines()
    except UnicodeDecodeError as exc:
        raise ValidationError from exc

    prefixes: dict[str, frozenset[str]] = {}
    files: set[str] = set()
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        fields = line.split()
        if fields[0] == "prefix" and len(fields) >= 3:
            prefix = fields[1]
            suffixes = frozenset(item.lower() for item in fields[2:])
            if (
                not prefix.endswith("/")
                or "\\" in prefix
                or ".." in prefix.split("/")
                or prefix in prefixes
                or not suffixes.issubset(SOURCE_SUFFIXES)
            ):
                raise ValidationError
            prefixes[prefix] = suffixes
        elif fields[0] == "file" and len(fields) == 2:
            path = fields[1]
            if (
                path.startswith("/")
                or "\\" in path
                or ".." in path.split("/")
                or path in files
            ):
                raise ValidationError
            files.add(path)
        else:
            raise ValidationError

    if prefixes != EXPECTED_PREFIXES or frozenset(files) != EXPECTED_FILES:
        raise ValidationError


def safe_path(path: str) -> bool:
    if not path or path.startswith("/") or "\\" in path:
        return False
    parts = path.split("/")
    if any(part in ("", ".", "..") for part in parts):
        return False
    lowered_parts = {part.lower() for part in parts}
    name = parts[-1].lower()
    if lowered_parts & PROHIBITED_PATH_PARTS:
        return False
    if name.startswith(".env") or re.search(r"\.env(?:[.-]|$)", name):
        return False
    if name.endswith(tuple(PROHIBITED_SUFFIXES)):
        return False
    if "manifest" in name or "credential" in name or "secret" in name:
        return False
    if name in {"grant", "grant.json", "grants", "grants.json"}:
        return False
    if path in EXPECTED_FILES:
        return True
    for prefix, suffixes in EXPECTED_PREFIXES.items():
        if path.startswith(prefix) and Path(name).suffix.lower() in suffixes:
            return True
    return False


def staged_modes() -> dict[str, set[str]]:
    entries = git_bytes("ls-files", "--stage", "-z")
    result: dict[str, set[str]] = {}
    try:
        for entry in entries.split(b"\0"):
            if not entry:
                continue
            metadata, raw_path = entry.split(b"\t", 1)
            mode = metadata.split(b" ", 1)[0].decode("ascii")
            path = raw_path.decode("utf-8")
            result.setdefault(path, set()).add(mode)
    except (ValueError, UnicodeDecodeError) as exc:
        raise ValidationError from exc
    return result


def staged_or_worktree_file(path: str, modes: dict[str, set[str]]) -> bytes:
    if path in modes:
        if modes[path] != {"100644"}:
            raise ValidationError
        return git_bytes("show", f":{path}")
    root = workspace_root()
    candidate = root / Path(*path.split("/"))
    try:
        if (
            candidate.is_symlink()
            or any(parent.is_symlink() for parent in candidate.parents if parent != root)
            or not candidate.is_file()
            or not candidate.resolve().is_relative_to(root.resolve())
        ):
            raise ValidationError
        return candidate.read_bytes()
    except OSError as exc:
        raise ValidationError from exc


def check_git_root() -> None:
    raw = git_bytes("rev-parse", "--show-toplevel")
    try:
        reported = Path(raw.decode("utf-8").strip()).resolve()
        expected = workspace_root().resolve()
    except (OSError, UnicodeDecodeError) as exc:
        raise ValidationError from exc
    if os.path.normcase(os.path.normpath(str(reported))) != os.path.normcase(
        os.path.normpath(str(expected))
    ):
        raise ValidationError


def check_ignore_policy(contents: bytes) -> None:
    try:
        rules = {line.strip() for line in contents.decode("utf-8").splitlines()}
    except UnicodeDecodeError as exc:
        raise ValidationError from exc
    if not REQUIRED_IGNORE_RULES.issubset(rules):
        raise ValidationError


def sensitive_assignment_field(name: str) -> bool:
    normalized = name.lower().replace("-", "").replace("_", "")
    return any(
        normalized == field or normalized.endswith(field)
        for field in SENSITIVE_ASSIGNMENT_FIELDS
    )


def python_annotation_spans(text: str) -> tuple[str, list[tuple[int, int]], ast.Module]:
    source = text.lstrip("\ufeff")
    tree = ast.parse(source)
    lines = source.splitlines(keepends=True)
    line_offsets: list[int] = []
    offset = 0
    for line in lines:
        line_offsets.append(offset)
        offset += len(line)

    def source_offset(line_number: int, byte_column: int) -> int:
        line = lines[line_number - 1]
        column = len(line.encode("utf-8")[:byte_column].decode("utf-8"))
        return line_offsets[line_number - 1] + column

    spans = []
    for node in ast.walk(tree):
        if isinstance(node, ast.arg) and node.annotation is not None:
            spans.append(
                (
                    source_offset(node.lineno, node.col_offset),
                    source_offset(node.annotation.end_lineno, node.annotation.end_col_offset),
                )
            )
    return source, spans, tree


def sensitive_function_defaults(tree: ast.Module, source: str) -> bool:
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        positional = [*node.args.posonlyargs, *node.args.args]
        defaults = zip(positional[-len(node.args.defaults) :], node.args.defaults) if node.args.defaults else ()
        keyword_defaults = (
            (argument, default)
            for argument, default in zip(node.args.kwonlyargs, node.args.kw_defaults)
            if default is not None
        )
        for argument, default in (*defaults, *keyword_defaults):
            if not sensitive_assignment_field(argument.arg):
                continue
            value = ast.get_source_segment(source, default)
            if value is None or not PLACEHOLDER_OR_REFERENCE.fullmatch(value.strip().strip("\"'")):
                return True
    return False


def dictionary_value_is_reference_or_harmless(value: ast.expr, source: str) -> bool:
    if isinstance(value, (ast.Name, ast.Attribute, ast.Subscript)):
        return True
    if isinstance(value, ast.Constant):
        return not isinstance(value.value, str) or bool(
            PLACEHOLDER_OR_REFERENCE.fullmatch(value.value.strip())
        )
    if isinstance(value, ast.Call):
        value_source = ast.get_source_segment(source, value)
        if value_source is not None and PLACEHOLDER_OR_REFERENCE.fullmatch(value_source.strip()):
            return True
        if (
            isinstance(value.func, ast.Attribute)
            and value.func.attr == "get"
            or isinstance(value.func, ast.Name)
            and value.func.id in {"getenv", "get_secret", "get_secret_value"}
        ):
            return True
        return all(
            dictionary_value_is_reference_or_harmless(argument, source)
            for argument in (*value.args, *(keyword.value for keyword in value.keywords))
        )
    if isinstance(value, ast.BoolOp):
        return all(dictionary_value_is_reference_or_harmless(item, source) for item in value.values)
    if isinstance(value, ast.BinOp):
        return dictionary_value_is_reference_or_harmless(
            value.left, source
        ) and dictionary_value_is_reference_or_harmless(value.right, source)
    if isinstance(value, ast.IfExp):
        return all(
            dictionary_value_is_reference_or_harmless(item, source)
            for item in (value.test, value.body, value.orelse)
        )
    if isinstance(value, ast.UnaryOp):
        return dictionary_value_is_reference_or_harmless(value.operand, source)
    if isinstance(value, ast.Compare):
        return dictionary_value_is_reference_or_harmless(
            value.left, source
        ) and all(
            dictionary_value_is_reference_or_harmless(item, source)
            for item in value.comparators
        )
    return False


def sensitive_dictionary_values(tree: ast.Module, source: str) -> bool:
    for node in ast.walk(tree):
        if not isinstance(node, ast.Dict):
            continue
        for key, value in zip(node.keys, node.values):
            if not (
                isinstance(key, ast.Constant)
                and isinstance(key.value, str)
                and sensitive_assignment_field(key.value)
            ):
                continue
            if not dictionary_value_is_reference_or_harmless(value, source):
                return True
    return False


def contains_secret(text: str, path: str | None = None) -> bool:
    is_python = path is not None and path.lower().endswith(".py")
    source = text
    annotation_spans: list[tuple[int, int]] = []
    tree = None
    if is_python:
        try:
            source, annotation_spans, tree = python_annotation_spans(text)
        except (SyntaxError, UnicodeError, ValueError):
            return True

    for index, pattern in enumerate(SECRET_PATTERNS):
        for match in pattern.finditer(source):
            if index == len(SECRET_PATTERNS) - 1 and is_python and any(
                start <= match.start() <= end
                for start, end in annotation_spans
            ):
                continue
            candidate = match.group(0).strip().strip("\"'")
            if index == len(SECRET_PATTERNS) - 1:
                value_match = re.search(
                    r"""[:=]\s*(?:"([^"\r\n]*)"|'([^'\r\n]*)'|([^\s,;#]+))""",
                    candidate,
                )
                if value_match:
                    value = next((part for part in value_match.groups() if part is not None), "")
                    if PLACEHOLDER_OR_REFERENCE.fullmatch(value.strip()):
                        continue
            return True
    if tree is not None and (
        sensitive_function_defaults(tree, source)
        or sensitive_dictionary_values(tree, source)
    ):
        return True
    return False


def run_synthetic_tests() -> int:
    import unittest

    class SecretDetectionTests(unittest.TestCase):
        def test_parameter_annotations_are_not_credentials(self) -> None:
            name = "client_" + "secret"
            source = f"def connect({name}: str):\n    pass\n"
            self.assertFalse(contains_secret(source, "synthetic.py"))

        def test_hardcoded_assignment_is_detected(self) -> None:
            name = "client_" + "secret"
            source = name + " = " + repr("synthetic-value")
            self.assertTrue(contains_secret(source, "synthetic.py"))

        def test_dictionary_credential_is_detected(self) -> None:
            name = "api_" + "key"
            source = "options = {" + repr(name) + ": " + repr("synthetic-value") + "}"
            self.assertTrue(contains_secret(source, "synthetic.py"))

        def test_dictionary_configuration_reference_is_allowed(self) -> None:
            name = "client_" + "secret"
            source = "options = {" + repr(name) + ": settings.get(" + repr(name) + ")}"
            self.assertFalse(contains_secret(source, "synthetic.py"))

        def test_dictionary_reference_fallback_is_allowed(self) -> None:
            name = "client_" + "secret"
            source = (
                "options = {"
                + repr(name)
                + ": result.get("
                + repr(name)
                + ") or refresh}"
            )
            self.assertFalse(contains_secret(source, "synthetic.py"))

        def test_nested_dictionary_credential_is_detected(self) -> None:
            name = "client_" + "secret"
            source = "options = {" + repr(name) + ': wrap("synthetic-value")}'
            self.assertTrue(contains_secret(source, "synthetic.py"))

        def test_annotated_parameter_default_is_detected(self) -> None:
            name = "password"
            source = f"def connect({name}: str = {'synthetic-value'!r}):\n    pass\n"
            self.assertTrue(contains_secret(source, "synthetic.py"))

        def test_keyword_credential_is_detected(self) -> None:
            name = "access_" + "token"
            source = "connect(" + name + "=" + repr("synthetic-value") + ")"
            self.assertTrue(contains_secret(source, "synthetic.py"))

        def test_configuration_reference_is_allowed(self) -> None:
            name = "client_" + "secret"
            source = name + " = settings.client_secret"
            self.assertFalse(contains_secret(source, "synthetic.py"))

        def test_recognizable_token_is_detected(self) -> None:
            token = "ghp_" + ("A" * 24)
            self.assertTrue(contains_secret(token, "synthetic.py"))

        def test_private_material_marker_is_detected(self) -> None:
            marker = "-----BEGIN " + "PRIVATE KEY-----"
            self.assertTrue(contains_secret(marker, "synthetic.py"))

        def test_non_python_assignment_detection_is_preserved(self) -> None:
            name = "password"
            source = name + " = " + repr("synthetic-value")
            self.assertTrue(contains_secret(source, "synthetic.ps1"))

    suite = unittest.defaultTestLoader.loadTestsFromTestCase(SecretDetectionTests)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return 0 if result.wasSuccessful() else 1


def contains_fixed_test_assumptions(path: str, text: str) -> bool:
    if not path.lower().startswith(("backend/tests/", "scripts/test-")):
        return False
    if SCOPE_ID_PATTERN.search(text):
        return True
    for match in SCOPE_LITERAL_PATTERN.finditer(text):
        value = next((part for part in match.groups() if part is not None), "")
        if value and not PLACEHOLDER_OR_REFERENCE.fullmatch(value.strip()):
            return True
    for match in ASSERT_EQUAL_COUNT_PATTERN.finditer(text):
        if re.search(
            r"(?i)(?:resource|control|applicable|resolved|partial|finding|"
            r"recommendation|candidate|subscription|record|critical|saving|count)",
            match.group(1),
        ):
            return True
    for match in ASSERT_EQUAL_REVERSED_COUNT_PATTERN.finditer(text):
        if re.search(
            r"(?i)(?:resource|control|applicable|resolved|partial|finding|"
            r"recommendation|candidate|subscription|record|critical|saving|count)",
            match.group(1),
        ):
            return True
    return bool(COUNT_ASSERTION_PATTERN.search(text))


def main() -> int:
    try:
        check_git_root()
        if git_bytes("ls-files", "--unmerged", "-z"):
            raise ValidationError
        modes = staged_modes()

        allowlist = staged_or_worktree_file(ALLOWLIST, modes)
        parse_allowlist(allowlist)
        ignore_rules = staged_or_worktree_file(GITIGNORE, modes)
        check_ignore_policy(ignore_rules)

        paths = decode_path_list(git_bytes("diff", "--cached", "--name-only", "-z"))
        if not paths:
            raise ValidationError
        if any(path not in modes for path in paths):
            raise ValidationError
        if any(not safe_path(path) for path in paths):
            raise ValidationError
        if any(modes[path] not in ({"100644"}, {"100755"}) for path in paths):
            raise ValidationError

        for path in paths:
            blob = git_bytes("show", f":{path}")
            if len(blob) > 5_000_000 or b"\0" in blob:
                raise ValidationError
            try:
                text = blob.decode("utf-8")
            except UnicodeDecodeError as exc:
                raise ValidationError from exc
            if contains_secret(text, path) or contains_fixed_test_assumptions(path, text):
                raise ValidationError

        print(f"PASS: {len(paths)} staged file(s) passed source and security checks.")
        print("No files were staged, committed, pushed, or modified by this validator.")
        return 0
    except Exception:
        print(
            "BLOCKED: staged-file validation failed; details withheld.",
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    if sys.argv[1:] == ["--self-test"]:
        raise SystemExit(run_synthetic_tests())
    raise SystemExit(main())
