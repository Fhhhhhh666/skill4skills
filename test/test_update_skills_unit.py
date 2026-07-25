import importlib.util
import subprocess
import tempfile
import unittest
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_PATH = (
    PROJECT_ROOT / "skill-update" / "scripts" / "update_skills.py"
)
SPEC = importlib.util.spec_from_file_location("update_skills", SCRIPT_PATH)
UPDATE_SKILLS = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(UPDATE_SKILLS)


def git(path, *arguments):
    completed = subprocess.run(
        ["git", "-C", str(path)] + list(arguments),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if completed.returncode:
        raise AssertionError(completed.stderr or completed.stdout)
    return completed.stdout.strip()


class UpdateSkillsTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.remote = self.root / "remote.git"
        self.seed = self.root / "seed"
        self.installed = self.root / "installed"

        subprocess.run(
            ["git", "init", "--bare", str(self.remote)],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        subprocess.run(
            ["git", "clone", str(self.remote), str(self.seed)],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        git(self.seed, "config", "user.email", "skill-update@example.invalid")
        git(self.seed, "config", "user.name", "Skill Update Test")
        (self.seed / "skill-one").mkdir()
        (self.seed / "skill-one" / "SKILL.md").write_text(
            "---\nname: skill-one\ndescription: Test Skill.\n---\n",
            encoding="utf-8",
        )
        (self.seed / "skill-two").mkdir()
        (self.seed / "skill-two" / "SKILL.md").write_text(
            "---\nname: skill-two\ndescription: Test Skill.\n---\n",
            encoding="utf-8",
        )
        git(self.seed, "add", ".")
        git(self.seed, "commit", "-m", "initial")
        git(self.seed, "branch", "-M", "main")
        git(self.seed, "push", "-u", "origin", "main")
        subprocess.run(
            ["git", "symbolic-ref", "HEAD", "refs/heads/main"],
            cwd=str(self.remote),
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        subprocess.run(
            ["git", "clone", str(self.remote), str(self.installed)],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )

    def tearDown(self):
        self.temporary.cleanup()

    def push_update(self):
        marker = self.seed / "skill-one" / "version.txt"
        marker.write_text("latest\n", encoding="utf-8")
        git(self.seed, "add", ".")
        git(self.seed, "commit", "-m", "update")
        git(self.seed, "push")
        return git(self.seed, "rev-parse", "HEAD")

    def test_updates_shared_repository_once(self):
        expected = self.push_update()
        result = UPDATE_SKILLS.update_skills([self.installed], timeout=10)

        self.assertEqual(result["skills_found"], 2)
        self.assertEqual(result["repositories_found"], 1)
        self.assertEqual(result["counts"]["updated"], 1)
        self.assertEqual(git(self.installed, "rev-parse", "HEAD"), expected)
        self.assertTrue((self.installed / "skill-one" / "version.txt").exists())

    def test_skips_dirty_repository_without_fetching_changes_into_worktree(self):
        before = git(self.installed, "rev-parse", "HEAD")
        self.push_update()
        (self.installed / "local-note.txt").write_text(
            "do not overwrite\n", encoding="utf-8"
        )

        result = UPDATE_SKILLS.update_skills([self.installed], timeout=10)

        self.assertEqual(result["counts"]["skipped"], 1)
        self.assertEqual(git(self.installed, "rev-parse", "HEAD"), before)
        self.assertIn(
            "Working tree has",
            result["repositories"][0]["message"],
        )

    def test_reports_non_git_skill(self):
        standalone = self.root / "standalone"
        standalone.mkdir()
        skill_file = standalone / "SKILL.md"
        skill_file.write_text(
            "---\nname: standalone\ndescription: Test Skill.\n---\n",
            encoding="utf-8",
        )

        result = UPDATE_SKILLS.update_skills([standalone], timeout=10)

        self.assertEqual(result["skills_found"], 1)
        self.assertEqual(result["repositories_found"], 0)
        self.assertEqual(result["non_git_skills"], [str(skill_file.resolve())])
        self.assertEqual(result["status"], "partial")

    def test_reports_up_to_date_repository(self):
        result = UPDATE_SKILLS.update_skills([self.installed], timeout=10)

        self.assertEqual(result["counts"]["up-to-date"], 1)
        self.assertEqual(result["status"], "ok")

    def test_redacts_credentials_from_git_messages(self):
        message = "fatal: unable to access 'https://user:secret@example.com/repo.git'"

        sanitized = UPDATE_SKILLS.sanitize_message(message)

        self.assertNotIn("user:secret", sanitized)
        self.assertIn("https://***@example.com/repo.git", sanitized)


if __name__ == "__main__":
    unittest.main()
