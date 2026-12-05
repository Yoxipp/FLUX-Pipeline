"""Tests for tools/publish/checks.py and pre_push.py (public repo publication guard)."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

_TOOLS = Path(__file__).resolve().parents[3] / "tools" / "publish"
sys.path.insert(0, str(_TOOLS))

import checks  # noqa: E402
import pre_commit  # noqa: E402
import pre_push  # noqa: E402

GOOD = ("Alice", "alice@example.com")
BAD = ("Mallory", "mallory@example.com")


class _author:
    """Sets the git author env vars (read by `git var GIT_AUTHOR_IDENT`) for the block."""

    def __init__(self, who):
        self.env = {"GIT_AUTHOR_NAME": who[0], "GIT_AUTHOR_EMAIL": who[1]}

    def __enter__(self):
        self.old = {k: os.environ.get(k) for k in self.env}
        os.environ.update(self.env)

    def __exit__(self, *exc):
        for key, value in self.old.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


def _git(repo: Path, *args: str, author=GOOD) -> str:
    env = dict(os.environ, GIT_AUTHOR_NAME=author[0], GIT_AUTHOR_EMAIL=author[1],
               GIT_COMMITTER_NAME=author[0], GIT_COMMITTER_EMAIL=author[1])
    proc = subprocess.run(["git", *args], cwd=str(repo), env=env, check=True,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    return proc.stdout.decode().strip()


class PublishChecksTest(unittest.TestCase):

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        root = Path(self._tmp.name)
        self.repo = root / "repo"
        self.remote = root / "remote.git"
        self.repo.mkdir()
        _git(root, "init", "--quiet", "--bare", self.remote.as_posix())
        _git(self.repo, "init", "--quiet", "-b", "main")
        _git(self.repo, "remote", "add", "origin", self.remote.as_posix())
        private = self.repo / "PRIVATE"
        (private / "publish").mkdir(parents=True)
        (private / "kit").mkdir()
        (private / "publish" / "private_paths.txt").write_text("# comment\nPRIVATE/*\nsecret_notes/*\n",
                                                               encoding="utf-8")
        (private / "publish" / "allowed_authors.txt").write_text(f"{GOOD[0]} <{GOOD[1]}>\n", encoding="utf-8")
        (private / "publish" / "strings_source.txt").write_text("kit/replace.txt\n", encoding="utf-8")
        (private / "kit" / "replace.txt").write_bytes(
            "\\\\server42==>\\\\server\nregex:(?i)codename_[a-z]+==>x\nglob:room*b==>room\nBrévallec\n".encode())
        (self.repo / ".gitignore").write_text("PRIVATE/\n", encoding="utf-8")
        (self.repo / "app.py").write_text("print('ok')\n", encoding="utf-8")
        _git(self.repo, "add", ".gitignore", "app.py")
        _git(self.repo, "commit", "--quiet", "-m", "feat: start")
        _git(self.repo, "push", "--quiet", "origin", "main")
        self.rules = checks.load_rules(private)

    def tearDown(self):
        self._tmp.cleanup()

    def _commit(self, name: str, text: str, message: str = "feat: change", author=GOOD) -> str:
        path = self.repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8"))
        _git(self.repo, "add", "-f", name, author=author)
        _git(self.repo, "commit", "--quiet", "-m", message, author=author)
        return _git(self.repo, "rev-parse", "HEAD")

    def _pushed(self, tip: str) -> list[checks.Finding]:
        remote_sha = _git(self.repo, "rev-parse", "origin/main")
        rev_args = checks.range_args(tip, remote_sha, self.repo)
        commits = checks.commits_in(rev_args, self.repo)
        return checks.check_paths(tip, self.repo, self.rules) + checks.check_commits(commits, self.repo, self.rules)

    def test_rules_parse_every_syntax(self):
        self.assertEqual(len(self.rules.content), 4)
        self.assertEqual(self.rules.path_globs[0][0], "PRIVATE/*")

    def test_clean_commit_passes(self):
        tip = self._commit("lib/util.py", "VALUE = 1\n")
        self.assertEqual(self._pushed(tip), [])

    def test_private_path_refused(self):
        tip = self._commit("Secret_Notes/plan.md", "nothing\n")
        kinds = [f.kind for f in self._pushed(tip)]
        self.assertEqual(kinds, ["path"])

    def test_literal_regex_glob_and_unicode_strings_refused(self):
        for text in ("root = r'\\\\server42\\share'\n", "name = 'CODENAME_blue'\n",
                     "where = 'room12b'\n", "who = 'Brévallec'\n"):
            with self.subTest(text=text):
                _git(self.repo, "reset", "--quiet", "--hard", "origin/main")  # temp test repo only
                tip = self._commit("lib/conf.py", text)
                findings = self._pushed(tip)
                self.assertEqual([f.kind for f in findings], ["content"])
                self.assertNotIn(text.strip(), str(findings[0]))  # never echo the private string

    def test_message_and_author_refused(self):
        tip = self._commit("lib/a.py", "A = 1\n", message="feat: codename_red work", author=BAD)
        kinds = sorted(f.kind for f in self._pushed(tip))
        self.assertEqual(kinds, ["author", "author", "message"])

    def test_already_pushed_content_not_rescanned(self):
        tip = self._commit("lib/conf.py", "name = 'codename_old'\n")
        _git(self.repo, "push", "--quiet", "origin", "main")
        tip = self._commit("lib/b.py", "B = 2\n")
        self.assertEqual(self._pushed(tip), [])

    def test_new_branch_range_excludes_remote_commits(self):
        _git(self.repo, "checkout", "--quiet", "-b", "dev")
        tip = self._commit("lib/c.py", "C = 3\n")
        rev_args = checks.range_args(tip, checks.ZERO_SHA, self.repo)
        self.assertEqual(checks.commits_in(rev_args, self.repo), [tip])

    def test_commit_public_on_another_branch_not_rescanned(self):
        # A commit made on GitHub (main) by an author outside the list, merged into dev.
        _git(self.repo, "checkout", "--quiet", "-b", "dev")
        _git(self.repo, "push", "--quiet", "origin", "dev")
        _git(self.repo, "checkout", "--quiet", "main")
        self._commit("README.md", "readme\n", author=BAD)
        _git(self.repo, "push", "--quiet", "origin", "main")
        _git(self.repo, "checkout", "--quiet", "dev")
        _git(self.repo, "merge", "--quiet", "--no-edit", "main")
        tip = self._commit("lib/e.py", "E = 5\n")
        rev_args = checks.range_args(tip, _git(self.repo, "rev-parse", "origin/dev"), self.repo)
        self.assertEqual(checks.commits_in(rev_args, self.repo), [tip])

    def _stage(self, name: str, text: str) -> None:
        path = self.repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8"))
        _git(self.repo, "add", "-f", name)

    def test_staged_clean_passes(self):
        self._stage("lib/ok.py", "OK = 1\n")
        with _author(GOOD):
            self.assertEqual(checks.check_staged(self.repo, self.rules), [])

    def test_staged_path_content_and_author_refused(self):
        self._stage("secret_notes/a.md", "x\n")
        self._stage("lib/conf.py", "name = 'codename_green'\n")
        with _author(BAD):
            findings = checks.check_staged(self.repo, self.rules)
        self.assertEqual(sorted(f.kind for f in findings), ["author", "content", "path"])
        self.assertNotIn("codename_green", " ".join(map(str, findings)))

    def test_message_checked_without_comment_lines(self):
        self.assertEqual(checks.check_message(b"feat: ok\n# codename_x in a git comment\n", self.rules), [])
        self.assertEqual([f.kind for f in checks.check_message(b"feat: codename_x\n", self.rules)],
                         ["message"])

    def test_commit_hook_refuses_private_staged_line(self):
        self._stage("lib/e.py", "E = 'codename_e'\n")
        cwd = os.getcwd()
        old_which = checks.shutil.which
        try:
            os.chdir(self.repo)
            checks.shutil.which = lambda name: None  # no gitleaks: warned, string check still refuses
            with _author(GOOD):
                self.assertEqual(pre_commit.main([]), 1)
        finally:
            checks.shutil.which = old_which
            os.chdir(cwd)

    def test_missing_rule_file_is_an_error(self):
        (self.repo / "PRIVATE" / "publish" / "allowed_authors.txt").unlink()
        with self.assertRaises(checks.CheckError):
            checks.load_rules(self.repo / "PRIVATE")

    def test_hook_refuses_without_gitleaks(self):
        tip = self._commit("lib/d.py", "D = 4\n")
        cwd = os.getcwd()
        old_which = checks.shutil.which
        try:
            os.chdir(self.repo)
            checks.shutil.which = lambda name: None
            stdin = f"refs/heads/main {tip} refs/heads/main {_git(self.repo, 'rev-parse', 'origin/main')}\n"
            self.assertEqual(pre_push.main(["origin"], stdin), 1)
        finally:
            checks.shutil.which = old_which
            os.chdir(cwd)


if __name__ == "__main__":
    unittest.main()
