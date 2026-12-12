"""Validate Home repository inventory without reserializing it."""
from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import urlsplit

from rulers_lib.initialization_home import home_git


DEFAULT_SOURCE_ROOT = "sources"
EMPTY_MANIFEST = b"source_root: sources\nrepositories: []\n"
_SOURCE_COMPONENT = re.compile(r"[A-Za-z0-9_.-]+")
_GITLAB_COMPONENT = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]*")


def read_manifest(content: bytes, root: Path) -> tuple[str, list[dict]]:
    directory, _, repositories = read_inventory(content, root)
    return directory, repositories


def read_inventory(content: bytes, root: Path) -> tuple[str, str | None, list[dict]]:
    if content == EMPTY_MANIFEST:
        return DEFAULT_SOURCE_ROOT, None, []
    try:
        import yaml
    except ImportError as exc:
        raise ValueError(
            "Supplied repos.yaml requires PyYAML in the local Python environment"
        ) from exc

    class InventoryLoader(yaml.SafeLoader):
        def construct_mapping(self, node, deep=False):
            keys = set()
            for key_node, _ in node.value:
                # The safe loader itself handles aliases and YAML merge keys.
                if key_node.tag == "tag:yaml.org,2002:merge":
                    continue
                key = self.construct_object(key_node, deep=deep)
                try:
                    if key in keys:
                        raise ValueError(f"Duplicate repos.yaml key at line {key_node.start_mark.line + 1}")
                    keys.add(key)
                except TypeError as exc:
                    raise ValueError("repos.yaml mapping key must be scalar") from exc
            return super().construct_mapping(node, deep=deep)

    try:
        data = yaml.load(content.decode("utf-8-sig"), Loader=InventoryLoader)
    except yaml.YAMLError as exc:
        mark = getattr(exc, "problem_mark", None)
        where = f" at line {mark.line + 1}, column {mark.column + 1}" if mark else ""
        raise ValueError("Invalid or unsupported repos.yaml" + where) from exc

    if not isinstance(data, dict) or not isinstance(data.get("repositories"), list):
        raise ValueError("repos.yaml requires a repositories list")
    source_root = data.get("source_root", DEFAULT_SOURCE_ROOT)
    if (not isinstance(source_root, str) or not source_root
        or any(part in {".", "..", ".git"} or not _SOURCE_COMPONENT.fullmatch(part)
               for part in source_root.split("/"))):
        raise ValueError("repos.yaml source_root must be a project-relative directory path")
    base_url = data.get("gitlab_base_url")
    if base_url is not None:
        if not isinstance(base_url, str):
            raise ValueError("repos.yaml gitlab_base_url must be a URL")
        address = urlsplit(base_url)
        if (address.scheme not in {"http", "https", "ssh", "file"}
            or not (address.hostname or (address.scheme == "file" and address.path))
            or address.password is not None or address.query or address.fragment
            or (address.scheme in {"http", "https"} and address.username is not None)):
            raise ValueError("repos.yaml gitlab_base_url requires a base URL without credentials")

    projects = set()
    for repo in data["repositories"]:
        project = repo.get("path") if isinstance(repo, dict) else None
        if (not isinstance(project, str) or "/" not in project
            or any(not _GITLAB_COMPONENT.fullmatch(part) or part.casefold() == ".git"
                   for part in project.split("/"))):
            raise ValueError("repos.yaml project path must be a complete platform path")
        key = project.casefold()
        if any(key == prior or key.startswith(prior + "/") or prior.startswith(key + "/")
               for prior in projects):
            raise ValueError(f"repos.yaml project paths overlap: {project}")
        projects.add(key)
        for field in ("main_branch", "test_branch"):
            value = repo.get(field)
            if field not in repo:
                raise ValueError(f"repos.yaml {project} requires {field}")
            if value is None:
                continue
            if (not isinstance(value, str) or not value or value.startswith(("-", "refs/"))
                or home_git(root, "check-ref-format", "refs/heads/" + value).returncode):
                raise ValueError(f"repos.yaml {project} requires a confirmed {field}")
    return source_root, base_url, data["repositories"]


def repository_url(base, project):
    return f"{base.rstrip('/')}/{project}.git" if base else None


def _local_value(path, *args):
    result = home_git(path, *args)
    if result.returncode:
        raise ValueError("无法核对清单和 origin，请检查本地 Git 配置")
    return result.stdout.removesuffix("\n")


def effective_url(path, declared):
    url = _local_value(path, "ls-remote", "--get-url", declared)
    if not url or not url.isprintable():
        raise ValueError("Git 的实际远端地址无效")
    scp_address = "://" not in url and re.fullmatch(r"(?:[\w.-]+@)?(?:[\w.-]+|\[[0-9A-Fa-f:]+\]):[^:]+", url)
    if Path(url).is_absolute() or scp_address:
        return url
    parsed = urlsplit(url)
    if (parsed.scheme not in {"file", "http", "https", "ssh"}
            or not (parsed.hostname or parsed.scheme == "file" and parsed.path.startswith("/"))
            or parsed.password is not None or parsed.query or parsed.fragment
            or (parsed.scheme != "ssh" and parsed.username is not None)):
        raise ValueError("Git URL 重写结果含凭据或使用了未支持的地址格式")
    return url


def checked_origin(path, expected):
    if expected is None:
        raise ValueError("清单缺少可核对的克隆地址")
    url = effective_url(path, expected)
    if _local_value(path, "remote", "get-url", "origin") != url:
        raise ValueError("origin 与清单的实际克隆地址不符")
    return url
