"""Skills loader for agent capabilities."""

import re
from pathlib import Path

# Default builtin skills directory (relative to this file)
BUILTIN_SKILLS_DIR = Path(__file__).parent.parent / "skills"


class SkillsLoader:
    """
    Loader for agent skills.

    Skills are markdown files (SKILL.md) in a named directory that teach
    the agent how to use specific tools or perform certain tasks.

    Lookup order: workspace skills > builtin skills (workspace wins on name conflict).
    """

    def __init__(self, workspace: Path, builtin_skills_dir: Path | None = None):
        self.workspace = workspace
        self.workspace_skills = workspace / "skills"
        self.builtin_skills = builtin_skills_dir or BUILTIN_SKILLS_DIR

    def list_skills(self) -> list[dict[str, str]]:
        """List all available skills with name, path, and source."""
        skills: list[dict[str, str]] = []

        # Workspace skills (highest priority)
        if self.workspace_skills.exists():
            for skill_dir in self.workspace_skills.iterdir():
                if skill_dir.is_dir():
                    skill_file = skill_dir / "SKILL.md"
                    if skill_file.exists():
                        skills.append({
                            "name": skill_dir.name,
                            "path": str(skill_file),
                            "source": "workspace",
                        })

        # Built-in skills (skip if workspace already has one with the same name)
        if self.builtin_skills and self.builtin_skills.exists():
            seen = {s["name"] for s in skills}
            for skill_dir in self.builtin_skills.iterdir():
                if skill_dir.is_dir() and skill_dir.name not in seen:
                    skill_file = skill_dir / "SKILL.md"
                    if skill_file.exists():
                        skills.append({
                            "name": skill_dir.name,
                            "path": str(skill_file),
                            "source": "builtin",
                        })

        return skills

    def load_skill(self, name: str) -> str | None:
        """Load a skill's content by name. Returns None if not found."""
        # Check workspace first
        workspace_skill = self.workspace_skills / name / "SKILL.md"
        if workspace_skill.exists():
            return workspace_skill.read_text(encoding="utf-8")

        # Check built-in
        if self.builtin_skills:
            builtin_skill = self.builtin_skills / name / "SKILL.md"
            if builtin_skill.exists():
                return builtin_skill.read_text(encoding="utf-8")

        return None

    def load_skills_for_context(self, skill_names: list[str]) -> str:
        """Load and format specific skills for inclusion in agent context."""
        parts = []
        for name in skill_names:
            content = self.load_skill(name)
            if content:
                content = self._strip_frontmatter(content)
                parts.append(f"### Skill: {name}\n\n{content}")
        return "\n\n---\n\n".join(parts) if parts else ""

    def get_always_skills(self) -> list[str]:
        """Get skills marked as always=true in their frontmatter."""
        result = []
        for s in self.list_skills():
            meta = self._get_skill_metadata(s["name"])
            if meta and meta.get("always", "").lower() == "true":
                result.append(s["name"])
        return result

    def build_skills_summary(self) -> str:
        """Build an XML summary of all skills for the system prompt."""
        all_skills = self.list_skills()
        if not all_skills:
            return ""

        def esc(s: str) -> str:
            return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

        lines = ["<skills>"]
        for s in all_skills:
            name = esc(s["name"])
            path = s["path"]
            meta = self._get_skill_metadata(s["name"]) or {}
            desc = esc(meta.get("description", s["name"]))

            lines.append(f'  <skill>')
            lines.append(f"    <name>{name}</name>")
            lines.append(f"    <description>{desc}</description>")
            lines.append(f"    <location>{path}</location>")
            lines.append("  </skill>")
        lines.append("</skills>")
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _get_skill_metadata(self, name: str) -> dict | None:
        """Parse YAML frontmatter of a skill into a simple dict."""
        content = self.load_skill(name)
        if not content or not content.startswith("---"):
            return None

        match = re.match(r"^---\n(.*?)\n---", content, re.DOTALL)
        if not match:
            return None

        metadata: dict[str, str] = {}
        for line in match.group(1).split("\n"):
            if ":" in line:
                key, value = line.split(":", 1)
                metadata[key.strip()] = value.strip().strip("\"'")
        return metadata

    @staticmethod
    def _strip_frontmatter(content: str) -> str:
        """Remove YAML frontmatter from markdown content."""
        if content.startswith("---"):
            match = re.match(r"^---\n.*?\n---\n", content, re.DOTALL)
            if match:
                return content[match.end():].strip()
        return content
