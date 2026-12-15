"""`rehearse`: dress rehearsals for OpenMinion skills."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console

from . import __version__

app = typer.Typer(add_completion=False, no_args_is_help=True, rich_markup_mode="rich",
                  help="Dress rehearsals for OpenMinion agent skills: does the agent pick the skill at the right "
                       "moments, does the whole recipe reach the model, and does the answer follow it?")
console = Console()
err = Console(stderr=True)


def _progress(msg: str) -> None:
    err.print(f"[dim]· {msg}[/]")


def _version(value: bool) -> None:
    if value:
        import openminion

        console.print(f"rehearsal {__version__} (openminion {openminion.__version__})")
        raise typer.Exit()


@app.callback()
def main(version: bool = typer.Option(False, "--version", callback=_version, is_eager=True, help="Show versions.")) -> None:
    pass


def _target(provider: str, model: Optional[str], base_url: Optional[str], pace: Optional[float] = None):
    from .providers import PRESETS, load_dotenv, resolve

    load_dotenv()
    try:
        target = resolve(provider, model=model, base_url=base_url, pace=pace)
        note = PRESETS[provider].note
        if note:
            _progress(f"{provider}: {note}")
        return target
    except ValueError as exc:
        err.print(f"[red]{exc}[/]")
        raise typer.Exit(2)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# ---------------------------------------------------------------------------------------------
@app.command()
def ping(
    provider: str = typer.Option("cerebras", help="cerebras, groq, cortensor-portal, gemini, openrouter, openai or custom."),
    model: Optional[str] = typer.Option(None, help="Model id (each provider has a default)."),
    base_url: Optional[str] = typer.Option(None, help="Base URL for --provider custom."),
    pace: Optional[float] = typer.Option(None, help="Seconds between model calls (default per provider)."),
    shapes: bool = typer.Option(True, "--shapes/--no-shapes", help="Also send the kinds of request OpenMinion sends."),
) -> None:
    """Check your key and model, and that the provider accepts OpenMinion's requests (about a minute)."""
    from rich.table import Table

    from .ping import ping as run_ping

    t = _target(provider, model, base_url, pace)
    results = run_ping(t, shapes=shapes, progress=_progress)
    table = Table(title=f"{t.provider} · {t.model}")
    for col in ("request", "status", "model seconds", "prompt tokens", "result"):
        table.add_column(col)
    for r in results:
        table.add_row(r.kind, "[green]200[/]" if r.ok else f"[red]{r.status}[/]", f"{r.seconds:.1f}",
                      f"{r.prompt_tokens:,}" if r.prompt_tokens is not None else "—", r.detail)
    console.print(table)
    ok = bool(results) and all(r.ok for r in results)
    console.print("[green]ready to rehearse[/]" if ok else "[red]fix the first failing row, then ping again[/]")
    raise typer.Exit(0 if ok else 1)


# ---------------------------------------------------------------------------------------------
@app.command()
def check(
    skills: list[Path] = typer.Argument(..., help="Skill folders (or SKILL.md files) to check."),
    markdown: Optional[Path] = typer.Option(None, help="Also write a markdown report here."),
    out_dir: Path = typer.Option(Path(".rehearsal/checks"), help="Where run folders go."),
) -> None:
    """Free check, no key: what OpenMinion keeps from each skill file and how much reaches the model."""
    from .report import markdown_check, render_check
    from .runner import check_skills

    report = check_skills([str(s) for s in skills], out_dir=out_dir, progress=_progress)
    render_check(report, console)
    if markdown:
        markdown.write_text(markdown_check(report), encoding="utf-8")
        console.print(f"markdown: {markdown}")
    if any(k.error and not k.load for k in report.skills):
        raise typer.Exit(1)


# ---------------------------------------------------------------------------------------------
@app.command()
def init(
    skill: Path = typer.Argument(..., help="Skill folder (or SKILL.md)."),
    out: Optional[Path] = typer.Option(None, help="Plan file to write (default: <skill folder>/rehearsal.yaml)."),
    draft: bool = typer.Option(False, help="Ask a model to draft realistic requests (needs a provider key)."),
    provider: str = typer.Option("cerebras", help="Provider used when drafting."),
    model: Optional[str] = typer.Option(None, help="Model id used when drafting."),
    base_url: Optional[str] = typer.Option(None, help="Base URL for --provider custom."),
    stub: bool = typer.Option(False, help="Draft with the offline stub model (for trying the flow)."),
    use: int = typer.Option(4, help="How many should-use requests."),
    skip: int = typer.Option(4, help="How many should-skip requests."),
    force: bool = typer.Option(False, help="Overwrite an existing plan."),
) -> None:
    """Write a rehearsal plan for a skill: practice requests it should and should not handle."""
    from .casefile import Case, Plan, dump_plan
    from .skillfile import load_skill

    doc = load_skill(skill)
    out = out or doc.folder / "rehearsal.yaml"
    if out.exists() and not force:
        err.print(f"[red]{out} already exists (use --force to overwrite)[/]")
        raise typer.Exit(2)
    rel_skill = os.path.relpath(doc.folder.resolve(), out.parent.resolve())
    if rel_skill.count("..") > 2:  # far apart: an absolute path is easier to read
        rel_skill = str(doc.folder.resolve())

    if draft or stub:
        from .agents import draft_cases
        from .recorder import Recorder
        from .stub import StubModel
        from .workspace import Workspace
        import tempfile

        recorder = Recorder(responder=StubModel()) if stub else None
        if recorder is None:
            t = _target(provider, model, base_url)
            recorder = Recorder(upstream_base_url=t.base_url, api_key=t.api_key, pace_seconds=t.pace_seconds)
            model_id = t.model
        else:
            model_id = "rehearsal-stub"
        url = recorder.start()
        try:
            with tempfile.TemporaryDirectory(prefix="rehearsal-init-") as tmp:
                ws = Workspace(tmp)
                ws.activate()
                ws.configure(base_url=url, model=model_id)
                _progress(f"drafting {use}+{skip} requests with {model_id}")
                drafted = draft_cases(str(ws.config_path), title=doc.title, description=doc.description,
                                      triggers=doc.triggers, n_use=use, n_skip=skip, timeout=240)
        finally:
            recorder.stop()
        seen: set[str] = set()
        cases = []
        for c in drafted:
            cid = "".join(ch if ch.isalnum() or ch == "-" else "-" for ch in c.id.lower()).strip("-") or f"case-{len(cases) + 1}"
            while cid in seen:
                cid += "-x"
            seen.add(cid)
            cases.append(Case(id=cid, request=c.request, expect=c.expect, note=c.note))
    else:
        topics = doc.triggers or [doc.description or doc.title]
        cases = [Case(id=f"use-{i + 1}", request=f"<a real request where the skill should be used, e.g. about: {topics[i % len(topics)]}>",
                      expect="use") for i in range(use)]
        cases += [Case(id=f"skip-{i + 1}", request="<a near-miss request on a nearby topic where it should NOT be used>",
                       expect="skip") for i in range(skip)]
    plan = Plan(skill=rel_skill, cases=cases)
    out.parent.mkdir(parents=True, exist_ok=True)
    dump_plan(plan, out)
    console.print(f"wrote {out} with {sum(c.expect == 'use' for c in cases)} should-use and "
                  f"{sum(c.expect == 'skip' for c in cases)} should-skip requests"
                  + ("" if draft or stub else " — replace the <placeholders> with real requests"))


# ---------------------------------------------------------------------------------------------
def _finish(report, markdown: Optional[Path]) -> None:
    from .report import markdown_rehearsal, render_rehearsal

    render_rehearsal(report, console)
    md = markdown_rehearsal(report)
    Path(report.run_dir, "report.md").write_text(md, encoding="utf-8")
    if markdown:
        markdown.write_text(md, encoding="utf-8")
        console.print(f"markdown: {markdown}")
    raise typer.Exit(0 if report.verdict == "PASS" else 1)


def _guard_placeholders(plan_path: Path) -> None:
    from .casefile import load_plan

    plan, _ = load_plan(plan_path)
    todo = [c.id for c in plan.cases if c.request.strip().startswith("<")]
    if todo:
        err.print(f"[red]fill in the placeholder requests first: {', '.join(todo)}[/]")
        raise typer.Exit(2)


@app.command()
def run(
    plan: Path = typer.Argument(..., help="Rehearsal plan (YAML)."),
    provider: str = typer.Option("cerebras", help="cerebras, groq, cortensor-portal, gemini, openrouter, openai or custom."),
    model: Optional[str] = typer.Option(None, help="Model id (each provider has a default)."),
    base_url: Optional[str] = typer.Option(None, help="Base URL for --provider custom."),
    pace: Optional[float] = typer.Option(None, help="Seconds between model calls (default per provider; 0 for paid tiers)."),
    stub: bool = typer.Option(False, help="Use the offline stub model instead of a real one (no key; for trying the flow)."),
    markdown: Optional[Path] = typer.Option(None, help="Also write the markdown report here."),
    out_dir: Path = typer.Option(Path(".rehearsal/runs"), help="Where run folders go."),
) -> None:
    """Rehearse a skill against a real model, record every call, grade the answers, print a scorecard."""
    from .runner import rehearse
    from .stub import StubModel

    _guard_placeholders(plan)
    if stub:
        report = rehearse(plan, stub=StubModel(), out_dir=out_dir, progress=_progress)
    else:
        report = rehearse(plan, target=_target(provider, model, base_url, pace), out_dir=out_dir, progress=_progress)
    _finish(report, markdown)


@app.command()
def replay(
    plan: Path = typer.Argument(..., help="Rehearsal plan (YAML)."),
    recording: Path = typer.Argument(..., help="recording.jsonl from an earlier `rehearse run`."),
    markdown: Optional[Path] = typer.Option(None, help="Also write the markdown report here."),
    out_dir: Path = typer.Option(Path(".rehearsal/runs"), help="Where run folders go."),
) -> None:
    """Re-run a rehearsal from a recording: no key, no network, same answers."""
    from .runner import rehearse

    report = rehearse(plan, replay=recording, out_dir=out_dir, progress=_progress)
    _finish(report, markdown)


# ---------------------------------------------------------------------------------------------
@app.command()
def admit(
    report_path: Path = typer.Argument(..., help="report.json from a passing `rehearse run`."),
    yes: bool = typer.Option(False, "--yes", help="Do not ask for confirmation."),
) -> None:
    """Switch the skill on in your own OpenMinion, with the passing rehearsal as the evidence."""
    from .workspace import _openminion_cli, _parse_json

    data = json.loads(report_path.read_text(encoding="utf-8"))
    if data.get("verdict") != "PASS":
        err.print(f"[red]this rehearsal did not pass ({'; '.join(data.get('reasons') or [])}); not admitting[/]")
        raise typer.Exit(1)
    if data.get("mode") == "stub":
        err.print("[red]stub-model rehearsals prove nothing about a real model; run `rehearse run` with a provider[/]")
        raise typer.Exit(1)
    skill_md = Path(data["skill_path"])
    if data.get("skill_sha256") and _sha256(skill_md) != data["skill_sha256"]:
        err.print(f"[red]{skill_md} changed since it was rehearsed; rehearse it again first[/]")
        raise typer.Exit(1)
    skill_id = data["skill_id"]
    score = data.get("score") or {}
    home = os.environ.get("OPENMINION_HOME", "~ (default)")
    if not yes and not typer.confirm(f"Admit `{skill_id}` into your OpenMinion at {home}?"):
        raise typer.Exit(1)

    def om(*args: str) -> dict:
        proc = subprocess.run([*_openminion_cli(), *args], capture_output=True, text=True)
        if proc.returncode != 0:
            err.print(f"[red]openminion {' '.join(args[:2])} failed: {(proc.stderr or proc.stdout)[-800:]}[/]")
            raise typer.Exit(2)
        return _parse_json(proc.stdout)

    try:
        active = om("skill", "show", skill_id).get("skill") or {}
        active_hash = active.get("version_hash") if active.get("status") in {"verified", "blessed"} else None
    except typer.Exit:
        active_hash = None
    ingested = om("skill", "ingest", "--file", str(skill_md), "--scope", "global")
    check = (f"rehearsal {data.get('rehearsal_version')}: picked right {score.get('trigger_accuracy', 0):.0%}, "
             f"checks {score.get('checks_pass_rate') or 0:.0%} on {data.get('model')}")
    result = om("skill", "admit", "--skill-id", skill_id, "--version-hash", ingested["version_hash"],
                "--expected-active-version-hash", active_hash or "none", "--target-status", "verified",
                "--reason", "passed a Rehearsal dress rehearsal", "--verification-check", check,
                "--verification-result", "passed", "--verification-evidence-ref", report_path.resolve().as_uri())
    console.print(f"[green]admitted[/] `{skill_id}` (version {str(result.get('active_version_hash'))[:12]}…) "
                  f"with evidence {report_path}")


if __name__ == "__main__":
    app()
