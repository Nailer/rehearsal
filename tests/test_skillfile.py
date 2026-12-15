from pathlib import Path

from rehearsal.skillfile import load_skill, normalize


def test_reads_openminion_example(plan_checkpoints: Path) -> None:
    doc = load_skill(plan_checkpoints)
    assert doc.declared_id == "plan-checkpoints"
    assert doc.title == "Plan with Checkpoints"
    assert [s.split(":")[0] for s in doc.steps] == [
        "Step 1 - Restate the goal", "Step 2 - Build checkpoints", "Step 3 - Define tasks",
        "Step 4 - Add risks and fallback", "Step 5 - Output",
    ]
    assert doc.checks == ["Contains 2-5 checkpoints.", "Every task has Action and Verify.", "Ends with Next action."]
    assert "User asks for an implementation plan" in doc.triggers
    assert "Implementation planning" in doc.triggers  # from the **Triggers:** line in the Skill Card
    assert len(doc.recipe_units()) == 8


def test_reads_numbered_procedure_and_stop_conditions(tmp_path: Path) -> None:
    (tmp_path / "SKILL.md").write_text(
        "# Purpose\n\nProduce a handoff.\n\n# Metadata\n\n1. `skill_id`: `ops-handoff`\n\n"
        "# Procedure\n\n1. Inspect the target.\n2. Collect evidence.\n\n# Stop Conditions\n\n1. Stop when reproducible.\n",
        encoding="utf-8",
    )
    doc = load_skill(tmp_path)
    assert doc.declared_id == "ops-handoff"
    assert doc.steps == ["Inspect the target.", "Collect evidence."]
    assert doc.checks == ["Stop when reproducible."]
    assert doc.description == "Produce a handoff."


def test_normalize_ignores_markdown() -> None:
    assert normalize("## Step 2 - **Build** checkpoints:") == "step 2 - build checkpoints"


def test_prose_procedure_and_recipe_heading(tmp_path: Path) -> None:
    (tmp_path / "SKILL.md").write_text(
        "---\nname: care\ndescription: Care for orders.\n---\n\n# Procedure\nUse exact typed results. Keep each "
        "mutation separate so policy stays in control.\n\n# Verification\nReport the observed lifecycle.\n",
        encoding="utf-8",
    )
    doc = load_skill(tmp_path)
    assert doc.steps == ["Use exact typed results.", "Keep each mutation separate so policy stays in control."]
    assert doc.checks == ["Report the observed lifecycle."]
    (tmp_path / "SKILL.md").write_text("# Recipe\n\n1. Normalize name.\n2. Call the tool.\n\n# Expected Output\n\n1. Plain text.\n")
    doc = load_skill(tmp_path)
    assert doc.steps == ["Normalize name.", "Call the tool."] and doc.checks == ["Plain text."]
