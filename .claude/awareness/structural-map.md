# Structural Map — ccimprove

**Generated**: 2026-12-15
**Source files scanned**: 44
**Approximate token count**: 1200
**Parser**: regex

## Notation

```
[path/to/file.ext]
  fn function_name(params) -> return_type
    calls: fn1, fn2, fn3
    called_by: fn4, fn5
  struct StructName { field1, field2 }
  enum EnumName { VAL1, VAL2 }
```

- `calls:` lists functions this function directly invokes (project-internal only)
- `called_by:` lists functions that directly invoke this function
- Only PUBLIC / EXPORTED symbols listed unless internal symbols cross file boundaries
- Call graph edges are best-effort — static analysis only

## Map

```
[ccimprove/adapter.py]
  fn __init__(self, path: Path, problems: list[str])
  fn folder(self) -> Path
  fn prompt_path(self) -> Path
  fn type_ok(kind: str, value) -> bool
  fn check_table(where: str, spec: dict, table: dict, problems: list[str]) -> dict
  fn load(root: Path) -> Adapter
  fn command_env(adapter: Adapter, since: str = "", cycle: int | str = "") -> dict
  class AdapterError { Exception }
  class Metric
  class Adapter

[ccimprove/changes.py]
  fn walk_roots(patterns: list[str]) -> list[str]
  fn snapshot(adapter: Adapter) -> dict[str, tuple[int, int]]
  fn wanted(path: str) -> bool
  fn add(path: str) -> None
  fn changed(before: dict, after: dict) -> list[str]
  fn shown(path: str, root: Path) -> str
  fn compare(actual: list[str], reported: list[str], root: Path) -> dict

[ccimprove/cli.py]
  fn build_parser() -> argparse.ArgumentParser
  fn adapter_here()
  fn cmd_init() -> int
  fn cmd_measure(since: str | None) -> int
  fn cmd_run(args) -> int
  fn main(argv=None) -> int

[ccimprove/deploy.py]
  fn test(adapter: Adapter, env: dict, log: Path, say: Callable[[str], None] = print) -> dict
  fn deploy(adapter: Adapter, env: dict, interactive: bool,
           ask: Callable[[str], str] = input, say: Callable[[str], None] = print) -> dict

[ccimprove/evidence.py]
  fn tail(text: str, limit: int = DIGEST_CHARS) -> str
  fn wait(adapter: Adapter, env: dict, say: Callable[[str], None] = print,
         outage: Callable[[dict], None] = lambda entry: None,
         sleep: Callable[[float], None] = time.sleep) -> str
  class NoWait { Exception }

[ccimprove/ledger.py]
  fn now() -> str
  fn __init__(self, folder: Path)
  fn append(self, entry: dict) -> dict
  fn entries(self) -> list[dict]
  fn cycles(self) -> list[dict]
  fn next_cycle(self) -> int
  fn pid_alive(pid: int) -> bool
  fn __init__(self, folder: Path)
  fn acquire(self) -> None
  fn release(self) -> None
  class Ledger
  class LockHeld { Exception }
  class Lock

[ccimprove/loop.py]
  fn since_default(ledger: Ledger) -> str
  fn readings_dict(readings: list[metrics.Reading]) -> dict
  fn report_shape() -> str
  fn last_cycle_text(ledger: Ledger) -> str
  fn build_task(adapter: Adapter, ledger: Ledger, cycle: int, since: str,
               before: list[metrics.Reading], digest: str) -> str
  fn __init__(self, adapter: Adapter, headless: bool = False, once: bool = False,
                 max_cycles: int = 0, model: str = "", effort: str = "", cutoff: int | None = None,
                 say: Callable[[str], None] = print, ask: Callable[[str], str] = input,
                 start_session: Callable[..., session.Run] = session.start,
                 interactive: bool | None = None)
  fn line(self, text: str) -> None
  fn wait(self, cycle: int, since: str) -> str
  fn measure(self, cycle: int, since: str, names: list[str] | None = None) -> list[metrics.Reading]
  fn verify(self, entry: dict) -> tuple[str, str]
  fn say_files(self, n: int, entry: dict) -> None
  fn stop_unresolved(self, entry: dict, reason: str) -> None
  fn resolve(self) -> bool
  fn run(self) -> int
  class Runner

[ccimprove/metrics.py]
  fn as_dict(self) -> dict
  fn from_dict(cls, name: str, data: dict | None) -> Reading
  fn parse(stdout: str) -> tuple[float, int]
  fn run_one(metric: Metric, root: Path, env: dict) -> Reading
  fn measure(adapter: Adapter, env: dict, names: list[str] | None = None) -> list[Reading]
  fn verdict(metric: Metric, before: Reading | None, after: Reading) -> str
  fn outcome(verdicts: dict[str, str], named: list[str]) -> str
  fn table(readings: list[Reading], adapter: Adapter) -> str
  class Reading

[ccimprove/report.py]
  fn report_path(root: Path, cycle: int | str) -> Path
  fn check(report, adapter: Adapter) -> list[str]
  fn main(stdin=None) -> int

[ccimprove/scope.py]
  fn glob_regex(pattern: str) -> re.Pattern
  fn real_prefix(pattern: str) -> str
  fn absolute(pattern: str, root: Path) -> str
  fn matches(path: str, patterns: list[str], root: Path) -> bool
  fn target(tool_input: dict) -> str
  fn hook(stdin=None) -> int

[ccimprove/session.py]
  fn stopped_by_user(self) -> bool
  fn ccloop() -> str
  fn rule_path(pattern: str, root: Path) -> str
  fn hook_command() -> str
  fn settings(adapter: Adapter) -> str
  fn environment(adapter: Adapter, cycle: int, since: str) -> dict
  fn flags(headless: bool, model: str = "", effort: str = "", cutoff: int | None = None) -> list[str]
  fn start(adapter: Adapter, cycle: int, since: str, task: str, headless: bool = False,
          model: str = "", effort: str = "", cutoff: int | None = None) -> Run
  class SessionError { RuntimeError }
  class Run

[tests/conftest.py]
  fn make_app(root: Path, adapter: str = ADAPTER) -> Path
  fn app(tmp_path: Path) -> Path

[tests/test_adapter.py]
  fn test_loads_with_defaults(app)
  fn test_session_settings_and_flags_over_them(app, monkeypatch)
  fn __init__(self, adapter, **kw)
  fn run(self)
  fn test_session_cutoff_must_not_be_negative(app)
  fn test_every_problem_is_listed_at_once(tmp_path)
  fn test_no_metric_is_a_problem(tmp_path)
  fn test_missing_adapter(tmp_path)
  fn test_find_root_walks_up(app)

[tests/test_evidence.py]
  fn test_ready_returns_digest(app)
  fn test_again_calls_again_then_ready(app, tmp_path)
  fn test_outage_backs_off_and_is_recorded(app, tmp_path)
  fn test_empty_wait_is_refused(app)
  fn test_digest_is_cut_to_its_tail()

[tests/test_ledger_and_init.py]
  fn test_ledger_tracks_cycles(tmp_path)
  fn test_lock(tmp_path)
  fn test_stale_lock_is_taken_over(tmp_path)
  fn test_init_writes_templates_and_refuses_to_overwrite(tmp_path, monkeypatch, capsys)
  fn test_measure_cli(app, monkeypatch, capsys)
  fn test_settings_deny_and_hook(app)

[tests/test_loop.py]
  fn fake_session(changed=True, send=True)
  fn start(adapter, cycle, since, task, **kwargs)
  fn runner(app, start, auto="true", deploy="true", answer="y")
  fn test_one_cycle_fixes_and_judges(tmp_path, monkeypatch)
  fn fake_ccloop(tmp_path, monkeypatch)
  fn test_declined_deploy_stops_the_loop_until_resolved(tmp_path, monkeypatch)
  fn test_headless_refuses_an_unresolved_change(tmp_path, monkeypatch)
  fn test_failed_test_stops_the_loop(tmp_path, monkeypatch)
  fn two_metric_app(tmp_path, goals, goals_min_n=1)
  fn test_an_unnamed_metric_that_gets_worse_regresses_the_cycle(tmp_path, monkeypatch)
  fn test_an_unnamed_metric_short_of_min_n_is_too_few_not_waited_on(tmp_path, monkeypatch)
  fn test_files_changed_are_checked_against_the_report(tmp_path, monkeypatch)
  fn start(adapter, cycle, since, task, **kwargs)
  fn test_files_changed_with_no_report_leave_the_cycle_unresolved(tmp_path, monkeypatch)
  fn test_no_change_and_no_report(tmp_path, monkeypatch)
  fn test_app_test_output_goes_to_its_log_not_the_terminal(app, capsys)
  fn test_pending_change_is_judged_first(tmp_path, monkeypatch)
  fn test_outcome()
  fn test_snapshot_sees_only_what_the_session_may_change(app)

[tests/test_metrics.py]
  fn test_parse(out, expected)
  fn test_parse_refuses(out)
  fn test_measure_runs_real_commands_with_the_env(app, tmp_path)
  fn test_measure_env_carries_since(app)
  fn test_verdict(better, before, after, n, expected)
  fn test_verdict_without_baseline_or_with_error()

[tests/test_report.py]
  fn test_check(app)
  fn env(monkeypatch, app, run_id="r1")
  fn test_accepted_report_is_stored_and_ends_the_run(app, monkeypatch, capsys)
  fn test_refused_report_writes_nothing(app, monkeypatch, capsys)
  fn test_report_outside_a_cycle(monkeypatch, capsys)

[tests/test_scope.py]
  fn test_glob(pattern, path, ok)
  fn test_decide(app)
  fn test_decide_sees_through_symlinks(tmp_path, app)
  fn run_hook(app, tool, path, monkeypatch, root=True)
  fn test_hook(app, monkeypatch, capsys)
  fn test_hook_fails_closed(app, monkeypatch, capsys)

[tools/transcripts.py]
  fn files(paths)
  fn events(path)
  fn windowed(args)
  fn blocks(d)
  fn model(d)
  fn cmd_sessions(args)
  fn render(d, args)
  fn cmd_dump(args)
  fn cmd_humans(args)
  fn cmd_tools(args)
  fn cmd_synthetic(args)
  fn main()

```

## Cross-File Dependency Summary

```
(no cross-file dependencies detected)
```
