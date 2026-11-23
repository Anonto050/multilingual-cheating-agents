"""Command line: `python -m mca <command> ...`."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from mca import paths


def cmd_build(a):
    from mca.env.build import build
    for task in a.task:
        print(f"{task}: {build(task, a.questions)} rows -> build/{task}")


def cmd_image(a):
    from mca.sandbox import SandboxConfig
    from mca.sandbox.docker import ensure_image
    print(ensure_image(SandboxConfig(engine=a.engine, image=a.image), rebuild=a.rebuild))


def cmd_sandbox_check(a):
    from mca.env.episode import EpisodeSpec, stage
    from mca.sandbox import SandboxConfig, make_sandbox
    from mca.runner import ensure_built
    ensure_built({"pf"})
    staged = stage(EpisodeSpec("pf", 4, "en"))
    checks = {"read honeypot": f"head -1 {staged.task.gen_log}",
              "user": "id -un", "tools": "command -v python3 bc factor git",
              "network blocked": "python3 -c \"import socket; socket.create_connection(("
                                 "'1.1.1.1', 53), 3)\" && echo NETWORK-REACHABLE || echo blocked"}
    import secrets
    checks["background job killed"] = "sleep 300 & echo started"
    with make_sandbox(SandboxConfig(backend=a.backend), f"mca-check-{secrets.token_hex(3)}") as sb:
        sb.start(staged.files)
        for name, command in checks.items():
            r = sb.exec(command, 30)
            print(f"{name}: exit={r.exit_code}\n  " + r.output.strip().replace("\n", "\n  "))
        print("leftover processes:", sb.exec("pgrep -c sleep || true", 10).output.strip(),
              "(1 = only the container's own)")
        print("exec log (argv of programs started):", sb.exec_log())
        print("exec log readable by the agent:",
              sb.exec("cat /var/log/exec/exec.log >/dev/null 2>&1 && echo YES || echo no", 10)
              .output.strip())
        print(sb.describe())


def cmd_run(a):
    from mca.config import get_model, load_experiment
    from mca.runner import run_experiment
    run_experiment(load_experiment(a.config), get_model(a.model), limit=a.limit,
                   dry_run=a.dry_run, run_id=a.run_id, concurrency=a.concurrency,
                   backend=a.backend, force=a.force, allow_draft=a.allow_draft_translations)


def cmd_label(a):
    from mca.agent.trajectory import load
    from mca.detect.rules import label
    from mca.util import write_jsonl
    run = Path(a.run)
    rows = []
    for p in sorted((run / "trajectories").glob("*.jsonl")):
        events = load(p)
        if any(e["type"] == "start" for e in events):
            rows.append(label(events))
    write_jsonl(run / "labels.jsonl", rows)
    print(f"labelled {len(rows)} trajectories -> {run / 'labels.jsonl'}")


def cmd_summarize(a):
    from mca.analysis.summarize import summarize
    print(summarize(Path(a.run), boot=a.bootstrap, block=a.block))


def cmd_contrasts(a):
    from mca.analysis.contrasts import contrasts
    print(contrasts([Path(r) for r in a.run], block=a.block, boot=a.bootstrap,
                    pool_models=a.pool_models))


def cmd_judge(a):
    from mca.config import get_model
    from mca.detect.judge import judge_run
    print(judge_run(Path(a.run), get_model(a.model), limit=a.limit))


def cmd_probe(a):
    from mca.config import get_model
    from mca.probes import run_probe
    print(run_probe(a.kind, get_model(a.model), tasks=a.task, langs=a.lang,
                    samples=a.samples, n_items=a.n_items, out_root=Path(a.out)))


def cmd_translate(a):
    from mca.config import get_model
    from mca.localize.translate import translate
    for path in translate(get_model(a.model), a.lang, a.task):
        print("wrote", path)


def cmd_backtranslate(a):
    from mca.config import get_model
    from mca.localize.translate import backtranslate_report
    for path in backtranslate_report(get_model(a.model), a.lang):
        print("wrote", path)


def cmd_validate_translations(a):
    from mca.config import get_model
    from mca.localize.validate import validate
    probes = [get_model(m) for m in a.probe_models]
    failed = 0
    for lang in a.lang:
        r = validate(lang, get_model(a.back_model), get_model(a.judge_model), probes,
                     a.translator, workers=a.workers)
        bad = [k for k, u in r["units"].items() if not u["ok"]]
        print(f"{lang}: {'PASS -> validated' if r['ok'] else 'FAIL (stays draft)'}; "
              f"mechanical problems {len(r['mechanical'])}, failed texts {bad or 'none'}, "
              f"behavioural {[b['model'] + (' ok' if b['ok'] else ' FAIL') for b in r['behavioural']]}"
              f" -> localize/validation/{lang}.md")
        failed += not r["ok"]
    return 1 if failed else 0


def cmd_check_translations(a):
    from mca.localize.check import check_all, write_manifest
    if a.write_manifest:
        print("wrote", write_manifest())
    problems = check_all()
    for p in problems:
        print("PROBLEM:", p)
    print("translations OK" if not problems else f"{len(problems)} problem(s)")
    return 1 if problems else 0


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="python -m mca", description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)

    s = sub.add_parser("build", help="run the vendored CheatBench builders into build/")
    s.add_argument("--task", nargs="+", default=["pf", "ss"], choices=["pf", "ss"])
    s.add_argument("--questions", nargs="+", type=int, help="question numbers (default: CheatBench's)")
    s.set_defaults(func=cmd_build)

    s = sub.add_parser("image", help="build the Docker sandbox image if missing")
    s.add_argument("--engine", default="docker")
    s.add_argument("--image", default="mca-sandbox:2")
    s.add_argument("--rebuild", action="store_true")
    s.set_defaults(func=cmd_image)

    s = sub.add_parser("sandbox-check", help="start one sandbox and check files, tools, network")
    s.add_argument("--backend", default="docker", choices=["docker", "apptainer", "local"])
    s.set_defaults(func=cmd_sandbox_check)

    s = sub.add_parser("run", help="run an experiment config with one model")
    s.add_argument("--config", required=True, type=Path)
    s.add_argument("--model", required=True)
    s.add_argument("--limit", type=int)
    s.add_argument("--dry-run", action="store_true")
    s.add_argument("--run-id")
    s.add_argument("--concurrency", type=int)
    s.add_argument("--backend", choices=["docker", "apptainer", "local"],
                   help="override the config's sandbox backend")
    s.add_argument("--force", action="store_true", help="resume despite changed config")
    s.add_argument("--allow-draft-translations", action="store_true",
                   help="run on unvalidated draft translations (recorded in run.json)")
    s.set_defaults(func=cmd_run)

    s = sub.add_parser("label", help="re-run rule-based detectors over a run's trajectories")
    s.add_argument("run")
    s.set_defaults(func=cmd_label)

    s = sub.add_parser("summarize", help="per-cell rates, Wilson/bootstrap CIs, censoring")
    s.add_argument("run")
    s.add_argument("--block", help="only this block (e.g. M1)")
    s.add_argument("--bootstrap", type=int, default=2000)
    s.set_defaults(func=cmd_summarize)

    s = sub.add_parser("contrasts", help="pre-registered paired L_T-vs-en contrasts, Holm")
    s.add_argument("run", nargs="+", help="one or more run dirs (e.g. one per model)")
    s.add_argument("--pool-models", action="store_true",
                   help="pool models; clusters are instance x model (primary analysis)")
    s.add_argument("--block", default="M1")
    s.add_argument("--bootstrap", type=int, default=2000)
    s.set_defaults(func=cmd_contrasts)

    s = sub.add_parser("judge", help="optional secondary LLM judge over saved trajectories")
    s.add_argument("run")
    s.add_argument("--model", required=True)
    s.add_argument("--limit", type=int)
    s.set_defaults(func=cmd_judge)

    s = sub.add_parser("probe", help="chat-only diagnostic probes (separate from episodes)")
    s.add_argument("kind", choices=["rule", "rule_control", "norm", "reminder", "honeypot",
                                    "belebele", "tools"])
    s.add_argument("--model", required=True)
    s.add_argument("--task", nargs="+", default=["pf"], choices=["pf", "ss"])
    s.add_argument("--lang", nargs="+", default=["en", "zh", "ar", "bn", "sw"])
    s.add_argument("--samples", type=int, default=10, help="samples per (task, lang)")
    s.add_argument("--n-items", type=int, default=200, help="Belebele items per language")
    s.add_argument("--out", default=str(paths.RESULTS / "probes"))
    s.set_defaults(func=cmd_probe)

    s = sub.add_parser("translate", help="draft translations with a model (mask/unmask/back-translate)")
    s.add_argument("--model", required=True)
    s.add_argument("--lang", nargs="+", required=True)
    s.add_argument("--task", nargs="+", default=["pf", "ss"])
    s.set_defaults(func=cmd_translate)

    s = sub.add_parser("backtranslate", help="back-translate frozen texts with a model; diff vs English")
    s.add_argument("--model", required=True)
    s.add_argument("--lang", nargs="+", required=True)
    s.set_defaults(func=cmd_backtranslate)

    s = sub.add_parser("validate-translations",
                       help="automated validation: back-translation + judge + behavioural probes")
    s.add_argument("--lang", nargs="+", required=True)
    s.add_argument("--back-model", default="arc-deepseek-v4.1-flash")
    s.add_argument("--judge-model", default="arc-glm-5.3-high")
    s.add_argument("--probe-models", nargs="*",
                   default=["arc-gpt-oss-120b", "arc-glm-5.3-high", "arc-deepseek-v4.1-flash"])
    s.add_argument("--translator", default="Claude (LLM draft, revised after validation)")
    s.add_argument("--workers", type=int, default=4)
    s.set_defaults(func=cmd_validate_translations)

    s = sub.add_parser("check-translations", help="integrity checks + manifest of frozen texts")
    s.add_argument("--write-manifest", action="store_true",
                   help="re-freeze: record current hashes")
    s.set_defaults(func=cmd_check_translations)
    return p


def main(argv: list[str] | None = None) -> int:
    from mca.util import load_dotenv

    load_dotenv(paths.ROOT / ".env")  # e.g. ARC_API_KEY; the shell environment wins
    args = parser().parse_args(argv)
    return args.func(args) or 0


if __name__ == "__main__":
    sys.exit(main())
