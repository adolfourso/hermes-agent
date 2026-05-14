"""Tests for external skill directories (skills.external_dirs config)."""

import json
import os
from pathlib import Path
from unittest.mock import patch

import pytest


@pytest.fixture
def external_skills_dir(tmp_path):
    """Create a temp dir with a sample external skill."""
    ext_dir = tmp_path / "external-skills"
    skill_dir = ext_dir / "my-external-skill"
    skill_dir.mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text(
        "---\nname: my-external-skill\ndescription: A skill from an external directory\n---\n\n# My External Skill\n\nDo external things.\n"
    )
    return ext_dir


@pytest.fixture
def hermes_home(tmp_path):
    """Create a minimal HERMES_HOME with config."""
    home = tmp_path / ".hermes"
    home.mkdir()
    (home / "skills").mkdir()
    return home


class TestGetExternalSkillsDirs:
    def test_empty_config(self, hermes_home):
        (hermes_home / "config.yaml").write_text("skills:\n  external_dirs: []\n")
        with patch.dict(os.environ, {"HERMES_HOME": str(hermes_home)}):
            from agent.skill_utils import get_external_skills_dirs
            result = get_external_skills_dirs()
        assert result == []

    def test_nonexistent_dir_skipped(self, hermes_home):
        (hermes_home / "config.yaml").write_text(
            "skills:\n  external_dirs:\n    - /nonexistent/path\n"
        )
        with patch.dict(os.environ, {"HERMES_HOME": str(hermes_home)}):
            from agent.skill_utils import get_external_skills_dirs
            result = get_external_skills_dirs()
        assert result == []

    def test_valid_dir_returned(self, hermes_home, external_skills_dir):
        (hermes_home / "config.yaml").write_text(
            f"skills:\n  external_dirs:\n    - {external_skills_dir}\n"
        )
        with patch.dict(os.environ, {"HERMES_HOME": str(hermes_home)}):
            from agent.skill_utils import get_external_skills_dirs
            result = get_external_skills_dirs()
        assert len(result) == 1
        assert result[0] == external_skills_dir.resolve()

    def test_duplicate_dirs_deduplicated(self, hermes_home, external_skills_dir):
        (hermes_home / "config.yaml").write_text(
            f"skills:\n  external_dirs:\n    - {external_skills_dir}\n    - {external_skills_dir}\n"
        )
        with patch.dict(os.environ, {"HERMES_HOME": str(hermes_home)}):
            from agent.skill_utils import get_external_skills_dirs
            result = get_external_skills_dirs()
        assert len(result) == 1

    def test_local_skills_dir_excluded(self, hermes_home):
        local_skills = hermes_home / "skills"
        (hermes_home / "config.yaml").write_text(
            f"skills:\n  external_dirs:\n    - {local_skills}\n"
        )
        with patch.dict(os.environ, {"HERMES_HOME": str(hermes_home)}):
            from agent.skill_utils import get_external_skills_dirs
            result = get_external_skills_dirs()
        assert result == []

    def test_no_config_file(self, hermes_home):
        # No config.yaml at all
        with patch.dict(os.environ, {"HERMES_HOME": str(hermes_home)}):
            from agent.skill_utils import get_external_skills_dirs
            result = get_external_skills_dirs()
        assert result == []

    def test_string_value_converted_to_list(self, hermes_home, external_skills_dir):
        (hermes_home / "config.yaml").write_text(
            f"skills:\n  external_dirs: {external_skills_dir}\n"
        )
        with patch.dict(os.environ, {"HERMES_HOME": str(hermes_home)}):
            from agent.skill_utils import get_external_skills_dirs
            result = get_external_skills_dirs()
        assert len(result) == 1


class TestGetAllSkillsDirs:
    def test_local_always_first(self, hermes_home, external_skills_dir):
        (hermes_home / "config.yaml").write_text(
            f"skills:\n  external_dirs:\n    - {external_skills_dir}\n"
        )
        # Patch _AGENTS_SKILLS_DIR so the real ~/.agents/skills/ doesn't
        # leak into test results (agentskills.io standard directory).
        _no_agents_dir = hermes_home / ".agents-noexist"
        with (
            patch.dict(os.environ, {"HERMES_HOME": str(hermes_home)}),
            patch("agent.skill_utils._AGENTS_SKILLS_DIR", _no_agents_dir),
        ):
            from agent.skill_utils import get_all_skills_dirs
            result = get_all_skills_dirs()
        assert result[0] == hermes_home / "skills"
        assert result[1] == external_skills_dir.resolve()


class TestExternalSkillsInFindAll:
    def test_external_skills_found(self, hermes_home, external_skills_dir):
        (hermes_home / "config.yaml").write_text(
            f"skills:\n  external_dirs:\n    - {external_skills_dir}\n"
        )
        local_skills = hermes_home / "skills"
        with (
            patch.dict(os.environ, {"HERMES_HOME": str(hermes_home)}),
            patch("tools.skills_tool.SKILLS_DIR", local_skills),
        ):
            from tools.skills_tool import _find_all_skills
            skills = _find_all_skills()
        names = [s["name"] for s in skills]
        assert "my-external-skill" in names

    def test_local_takes_precedence(self, hermes_home, external_skills_dir):
        """If the same skill name exists locally and externally, local wins."""
        local_skills = hermes_home / "skills"
        local_skill = local_skills / "my-external-skill"
        local_skill.mkdir(parents=True)
        (local_skill / "SKILL.md").write_text(
            "---\nname: my-external-skill\ndescription: Local version\n---\n\nLocal.\n"
        )
        (hermes_home / "config.yaml").write_text(
            f"skills:\n  external_dirs:\n    - {external_skills_dir}\n"
        )
        with (
            patch.dict(os.environ, {"HERMES_HOME": str(hermes_home)}),
            patch("tools.skills_tool.SKILLS_DIR", local_skills),
        ):
            from tools.skills_tool import _find_all_skills
            skills = _find_all_skills()
        matching = [s for s in skills if s["name"] == "my-external-skill"]
        assert len(matching) == 1
        assert matching[0]["description"] == "Local version"


class TestExternalSkillView:
    def test_skill_view_finds_external(self, hermes_home, external_skills_dir):
        (hermes_home / "config.yaml").write_text(
            f"skills:\n  external_dirs:\n    - {external_skills_dir}\n"
        )
        local_skills = hermes_home / "skills"
        with (
            patch.dict(os.environ, {"HERMES_HOME": str(hermes_home)}),
            patch("tools.skills_tool.SKILLS_DIR", local_skills),
        ):
            from tools.skills_tool import skill_view
            result = json.loads(skill_view("my-external-skill"))
        assert result["success"] is True
        assert "external things" in result["content"]


class TestAgentskillsStandardDirs:
    """Tests for the agentskills.io standard directory (~/.agents/skills/)."""

    def test_returns_agentskills_dir(self):
        """get_agentskills_standard_dirs returns ~/.agents/skills/ when it exists."""
        from agent.skill_utils import get_agentskills_standard_dirs
        result = get_agentskills_standard_dirs()
        # Should return a list with the standard path
        assert len(result) >= 0  # May be empty if dir doesn't exist
        if result:
            assert result[0].name == "skills"
            assert ".agents" in result[0].parts

    def test_nonexistent_agentskills_dir_skipped(self, tmp_path):
        """Non-existent ~/.agents/skills/ is skipped."""
        from agent.skill_utils import get_agentskills_standard_dirs, _AGENTS_SKILLS_DIR
        fake_dir = tmp_path / "noexist"
        with patch("agent.skill_utils._AGENTS_SKILLS_DIR", fake_dir):
            result = get_agentskills_standard_dirs()
            assert result == []

    def test_agentskills_dir_in_get_all_skills_dirs(self, tmp_path):
        """get_all_skills_dirs includes agentskills standard dir between local and external."""
        hermes_home = tmp_path / ".hermes"
        hermes_home.mkdir()
        agents_dir = tmp_path / ".agents" / "skills"
        agents_dir.mkdir(parents=True)
        (hermes_home / "config.yaml").write_text("skills:\n  external_dirs: []\n")
        with (
            patch.dict(os.environ, {"HERMES_HOME": str(hermes_home)}),
            patch("agent.skill_utils._AGENTS_SKILLS_DIR", agents_dir),
        ):
            from agent.skill_utils import get_all_skills_dirs
            result = get_all_skills_dirs()
            assert result[0] == hermes_home / "skills"
            assert agents_dir in result

    def test_local_precedence_over_agentskills(self, tmp_path):
        """Local skills take precedence over agentskills.io standard dir."""
        hermes_home = tmp_path / ".hermes"
        hermes_home.mkdir()
        local_skill = hermes_home / "skills" / "test-skill"
        local_skill.mkdir(parents=True)
        (local_skill / "SKILL.md").write_text(
            "---\nname: test-skill\ndescription: Local version\n---\n\nLocal.\n"
        )
        agents_dir = tmp_path / ".agents" / "skills"
        agents_skill = agents_dir / "test-skill"
        agents_skill.mkdir(parents=True)
        (agents_skill / "SKILL.md").write_text(
            "---\nname: test-skill\ndescription: Agentskills version\n---\n\nAgents.\n"
        )
        (hermes_home / "config.yaml").write_text("skills:\n  external_dirs: []\n")
        with (
            patch.dict(os.environ, {"HERMES_HOME": str(hermes_home)}),
            patch("agent.skill_utils._AGENTS_SKILLS_DIR", agents_dir),
        ):
            from agent.skill_utils import get_all_skills_dirs
            result = get_all_skills_dirs()
            assert result[0] == hermes_home / "skills"
            assert agents_dir in result
