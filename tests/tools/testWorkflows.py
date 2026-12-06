"""Checks on the GitHub workflows (plan 12, IP3): no third-party actions (the iPhone check uses only GitHub's own,
each pinned to one commit), the least permissions, no secrets, the public values only through variables passed in
the environment, never written into a command, and publishing only from Run workflow on a fork (IP3.5)."""

import re
from pathlib import Path

import yaml

workflows = sorted((Path(__file__).resolve().parents[2] / ".github" / "workflows").glob("*.yml"))
permissions = {"dailyPing.yml": {"actions": "write"}, "iphone.yml": {"contents": "read"}}


def load(path: Path) -> dict:
    return yaml.safe_load(path.read_text())


def steps(path: Path) -> list[dict]:
    return [step for job in load(path)["jobs"].values() for step in job["steps"]]


def testThereAreTheDailyPingAndTheIPhoneCheck():
    assert [path.name for path in workflows] == ["dailyPing.yml", "iphone.yml"]


def testNoThirdPartyActions():
    for path in workflows:
        used = [step["uses"] for step in steps(path) if "uses" in step]
        if path.name == "dailyPing.yml":
            assert used == [], path.name
        for action in used:  # GitHub's own, fixed to one commit so a changed tag can't change what runs
            assert re.fullmatch(r"actions/[a-z-]+@[0-9a-f]{40}", action), f"{path.name}: {action}"


def testCheckoutKeepsNoToken():
    for path in workflows:
        for step in steps(path):
            if step.get("uses", "").startswith("actions/checkout@"):
                assert step["with"]["persist-credentials"] is False, path.name


def testLeastPermissions():
    for path in workflows:
        assert load(path)["permissions"] == permissions[path.name], path.name


def testNoSecretsAndNoValuesInCommands():
    for path in workflows:
        text = path.read_text()
        assert "secrets." not in text, path.name
        for step in steps(path):
            assert "${{" not in step.get("run", ""), f"{path.name}: expressions go through env, never into the command"


def testThePingRunsDailyAndCanBeStartedByHand():
    triggers = load(workflows[0])[True]  # YAML reads the key "on" as True
    assert triggers["schedule"] == [{"cron": "17 6 * * *"}] and "workflow_dispatch" in triggers


def testKeepAliveRunsEvenWhenThePingFails():
    keepAlive = load(workflows[0])["jobs"]["ping"]["steps"][1]
    assert keepAlive["if"] == "always()"


def testOnlyAForksRunWorkflowPublishes():
    """Pushes, and everything on your repo, only check. Run workflow on a fork publishes, in the one job that may
    write, and only once both apps passed every check."""
    workflow = load(workflows[1])
    assert "workflow_dispatch" in workflow[True] and workflow[True]["push"]["branches"] == ["main"]
    forkRun = "github.event_name == 'workflow_dispatch' && github.event.repository.fork"
    assert workflow["env"]["PUBLISH"] == "${{ " + forkRun + " && 'yes' || 'no' }}"
    jobs = workflow["jobs"]
    assert {name for name, job in jobs.items() if "permissions" in job} == {"publish"}
    assert jobs["publish"]["permissions"] == {"contents": "write"}
    assert jobs["publish"]["if"] == forkRun and jobs["publish"]["needs"] == "iphone"


def testTheForksSettingsAndTheJobTokenOnlyWhenPublishing():
    """The fork's Actions variables are read only when publishing, and GitHub's job token only in the publishing job."""
    for name, job in load(workflows[1])["jobs"].items():
        for step in job["steps"]:
            env = str(step.get("env", {}))
            if "vars." in env:
                assert name == "publish" or step.get("if") == "env.PUBLISH == 'yes'", step.get("name")
            if "github.token" in env:
                assert name == "publish", step.get("name")


def testAPushNeverCancelsAPublishingRun():
    concurrency = load(workflows[1])["concurrency"]
    assert "github.event_name" in concurrency["group"]
    assert concurrency["cancel-in-progress"] == "${{ github.event_name == 'push' }}"
