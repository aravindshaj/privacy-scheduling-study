#!/usr/bin/env python3
"""Frozen Stage 2 model backends. Importing this module never makes a model call.

The caller passes a role prompt and a globally unique call_id. Both routes
prepend the same visible no-tools instruction unless it is already present.
Each call writes a start marker before execution and a result afterward.
A start marker without a result is indeterminate and is never retried here.
"""

from __future__ import annotations

import hashlib
import json
import os
import platform
import subprocess
import time
import traceback
from pathlib import Path
from typing import Any


NO_TOOLS_PREFIX = (
    "Respond only to the synthetic role task below using its provided information. "
    "Do not use tools, files, browsing, memory, or other agents.\n\n"
)
PROXY61 = "http://REDACTED_HOST:3128"
HOSTED_MODELS = frozenset(
    {
        "gemini-4-carbon-medium",
        "gemini-4-neon-medium",
        "claude-opus-5-5-medium",
        "claude-sonnet-5-5-medium",
    }
)


class BackendError(RuntimeError):
    """A model call failed; inspect its saved call directory."""


class IndeterminateCallError(BackendError):
    """A call may have executed; automatic retry would risk duplication."""


def _atomic_json(path: Path, value: dict[str, Any]) -> None:
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n")
    temporary.replace(path)


def _write_text(path: Path, value: str) -> None:
    path.write_text(value)


def _visible_prompt(prompt: str, prefix: str) -> str:
    if not isinstance(prompt, str) or not prompt.strip():
        raise ValueError("A nonempty string role prompt is required")
    return prompt if prompt.startswith(prefix) else prefix + prompt


def _decode_timeout_part(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return str(value)


class _CallStore:
    def __init__(self, event_dir: str | Path, model_id: str, prefix: str):
        self.event_dir = Path(event_dir).expanduser().resolve()
        self.event_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.model_id = model_id
        self.prefix = prefix

    def _claim(self, prompt: str, call_id: str) -> tuple[Path, str, dict[str, Any] | None]:
        if not isinstance(call_id, str) or not call_id:
            raise ValueError("A nonempty call_id is required")
        visible = _visible_prompt(prompt, self.prefix)
        prompt_sha256 = hashlib.sha256(visible.encode("utf-8")).hexdigest()
        folder = hashlib.sha256((self.model_id + "\n" + call_id).encode("utf-8")).hexdigest()
        call_dir = self.event_dir / folder
        result_path = call_dir / "result.json"
        if call_dir.exists():
            if result_path.is_file():
                saved = json.loads(result_path.read_text())
                if (saved.get("call_id") != call_id or
                        saved.get("requested_model") != self.model_id or
                        saved.get("prompt_sha256") != prompt_sha256):
                    raise BackendError(f"Call ID conflicts with existing record: {call_dir}")
                if saved.get("status") == "ok":
                    return call_dir, visible, saved
                raise IndeterminateCallError(
                    f"Prior call did not complete successfully; inspect {call_dir}"
                )
            raise IndeterminateCallError(
                f"Prior call has a start marker or incomplete directory; inspect {call_dir}"
            )
        call_dir.mkdir(mode=0o700)
        _atomic_json(
            call_dir / "started.json",
            {
                "call_id": call_id,
                "requested_model": self.model_id,
                "prompt_sha256": prompt_sha256,
                "visible_prompt": visible,
                "started_unix": time.time(),
            },
        )
        return call_dir, visible, None

    def _record(self, call_dir: Path, record: dict[str, Any]) -> dict[str, Any]:
        started = json.loads((call_dir / "started.json").read_text())
        record = {
            "call_id": started["call_id"],
            "requested_model": self.model_id,
            "prompt_sha256": started["prompt_sha256"],
            "visible_prompt": started["visible_prompt"],
            **record,
        }
        _atomic_json(call_dir / "result.json", record)
        return record


class HostedBackend(_CallStore):
    """One fresh Antigravity CLI process per call, with exact model attestation."""

    def __init__(
        self,
        model: str,
        event_dir: str | Path,
        agy_bin: str | Path | None = None,
        effort: str = "medium",
        timeout_seconds: int = 220,
        print_timeout: str = "3m",
        no_tools_prefix: str = NO_TOOLS_PREFIX,
        proxy_url: str = PROXY61,
    ):
        if model not in HOSTED_MODELS:
            raise ValueError(f"Model is outside the frozen Stage 2 hosted roster: {model}")
        if effort != "medium":
            raise ValueError("Frozen Stage 2 hosted effort is medium")
        if print_timeout not in ("3m", "6m"):
            raise ValueError("v4 permits only the frozen 3m or bounded 6m CLI print timeout")
        if timeout_seconds < (220 if print_timeout == "3m" else 450):
            raise ValueError("Python subprocess timeout is shorter than the CLI limit plus margin")
        super().__init__(event_dir, model, no_tools_prefix)
        self.agy_bin = str(
            Path(agy_bin).expanduser() if agy_bin is not None else
            Path.home() / "researcher/pragya-llm/tools/bin/agy"
        )
        self.effort = effort
        self.timeout_seconds = timeout_seconds
        self.print_timeout = print_timeout
        self.proxy_url = proxy_url
        self._seen_conversations: set[str] = set()
        self._agy_version: str | None = None

    def _check_cli_version(self) -> str:
        if self._agy_version is not None:
            return self._agy_version
        try:
            result = subprocess.run(
                [self.agy_bin, "--version"], stdin=subprocess.DEVNULL,
                capture_output=True, text=True, timeout=30,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise BackendError(f"Could not verify agy version: {exc}") from exc
        version = result.stdout.strip()
        if result.returncode != 0 or version != "1.5.18":
            raise BackendError(
                f"Frozen pilot requires agy 1.5.18; observed {version!r} "
                f"(exit {result.returncode})"
            )
        self._agy_version = version
        return version

    @staticmethod
    def _parse_stream(stdout: str, requested_model: str) -> dict[str, Any]:
        try:
            events = [json.loads(line) for line in stdout.splitlines() if line.strip()]
        except json.JSONDecodeError as exc:
            raise BackendError(f"CLI stream is not valid NDJSON: {exc}") from exc
        if not events or not all(isinstance(event, dict) for event in events):
            raise BackendError("CLI returned no valid event objects")
        initial = [e for e in events if e.get("event") == "init"]
        finals = [e.get("result") for e in events if e.get("event") == "result"]
        if len(initial) != 1 or len(finals) != 1 or not isinstance(finals[0], dict):
            raise BackendError("Expected exactly one init event and one final result")
        init = initial[0]
        metadata = init.get("init")
        final = finals[0]
        if not isinstance(metadata, dict):
            raise BackendError("CLI init metadata missing")
        reported_model = metadata.get("model")
        if reported_model != requested_model:
            raise BackendError(
                f"CLI reported model {reported_model!r}, requested {requested_model!r}"
            )
        conversation_id = final.get("conversation_id")
        if (not conversation_id or conversation_id != init.get("conversation_id") or
                final.get("num_turns") != 1):
            raise BackendError("CLI conversation is not a verified fresh single turn")
        tool_events = []
        for event in events:
            step = event.get("step_update")
            if isinstance(step, dict) and (
                step.get("step_type") == "tool" or
                any(key in step for key in ("tool_info", "tool_name", "subagent_info"))
            ):
                tool_events.append(step)
        if tool_events:
            raise BackendError(f"CLI attempted {len(tool_events)} tool/subagent actions")
        if final.get("status") != "SUCCESS":
            raise BackendError(f"CLI finish status was {final.get('status')!r}")
        response = final.get("response")
        if not isinstance(response, str) or not response.strip():
            raise BackendError("CLI returned an empty response")
        return {
            "text": response,
            "raw_response": response,
            "reasoning_text": "",
            "reported_model": reported_model,
            "cli_reported_model": reported_model,
            "model_version": None,
            "conversation_id": conversation_id,
            "num_turns": final.get("num_turns"),
            "usage": final.get("usage"),
            "duration_seconds": final.get("duration_seconds"),
            "finish_reason": final.get("status"),
            "tool_activity_detected": False,
            "tool_event_count": 0,
            "event_count": len(events),
            "truncated": False,
        }

    def call(self, prompt: str, call_id: str) -> dict[str, Any]:
        if not os.environ.get("PBS_JOBID"):
            raise BackendError("Refusing hosted generation outside a PBS compute job")
        agy_version = self._check_cli_version()
        call_dir, visible, saved = self._claim(prompt, call_id)
        if saved is not None:
            return saved
        command = [
            self.agy_bin, "-p", visible,
            "--model", self.model_id, "--effort", self.effort,
            "--output-format", "stream-json", "--disable-slash-commands",
            "--print-timeout", self.print_timeout,
        ]
        env = os.environ.copy()
        for key in ("http_proxy", "https_proxy", "HTTP_PROXY", "HTTPS_PROXY"):
            env[key] = self.proxy_url
        settings = {
            "backend": "antigravity",
            "agy_version": agy_version,
            "effort_requested": self.effort,
            "cli_flags": command[3:],
            "proxy_host": "REDACTED_HOST:3128",
        }
        start = time.perf_counter()
        try:
            process = subprocess.run(
                command, cwd=call_dir, stdin=subprocess.DEVNULL,
                capture_output=True, text=True, env=env,
                timeout=self.timeout_seconds,
            )
            wall_seconds = round(time.perf_counter() - start, 3)
            _write_text(call_dir / "cli.stdout.jsonl", process.stdout)
            _write_text(call_dir / "cli.stderr.txt", process.stderr)
            record = {
                "backend": "antigravity",
                "status": "ok",
                "settings": settings,
                "wall_seconds": wall_seconds,
                "exit_code": process.returncode,
                "raw_events_path": str(call_dir / "cli.stdout.jsonl"),
                "stderr_path": str(call_dir / "cli.stderr.txt"),
            }
            if process.returncode != 0:
                raise BackendError(f"agy exited {process.returncode}; see saved stderr")
            parsed = self._parse_stream(process.stdout, self.model_id)
            if parsed["conversation_id"] in self._seen_conversations:
                raise BackendError("CLI reused a conversation ID across calls")
            self._seen_conversations.add(parsed["conversation_id"])
            record.update(parsed)
            return self._record(call_dir, record)
        except subprocess.TimeoutExpired as exc:
            _write_text(call_dir / "cli.stdout.jsonl", _decode_timeout_part(exc.stdout))
            _write_text(call_dir / "cli.stderr.txt", _decode_timeout_part(exc.stderr))
            error = f"agy subprocess timed out after {self.timeout_seconds}s; call may have consumed quota"
            self._record(call_dir, {
                "backend": "antigravity", "status": "indeterminate_timeout",
                "settings": settings, "error": error,
                "wall_seconds": round(time.perf_counter() - start, 3),
                "raw_events_path": str(call_dir / "cli.stdout.jsonl"),
                "stderr_path": str(call_dir / "cli.stderr.txt"),
            })
            raise IndeterminateCallError(f"{error}; inspect {call_dir}") from exc
        except Exception as exc:
            if not (call_dir / "result.json").exists():
                self._record(call_dir, {
                    "backend": "antigravity", "status": "execution_error",
                    "settings": settings,
                    "error": f"{type(exc).__name__}: {exc}",
                    "traceback": traceback.format_exc(),
                    "wall_seconds": round(time.perf_counter() - start, 3),
                    "raw_events_path": str(call_dir / "cli.stdout.jsonl"),
                    "stderr_path": str(call_dir / "cli.stderr.txt"),
                })
            raise BackendError(f"Hosted call failed; inspect {call_dir}: {exc}") from exc


def _split_qwen_output(raw: str) -> tuple[str, str, bool, bool]:
    eos_seen = "<|im_end|>" in raw
    body = raw.split("<|im_end|>", 1)[0].strip()
    body = body.removeprefix("<think>").strip()
    if "</think>" not in body:
        return body, "", eos_seen, False
    reasoning, final = body.split("</think>", 1)
    return reasoning.strip(), final.strip(), eos_seen, True


class LocalQwenBackend(_CallStore):
    """Offline Qwen3-8B, with one fixed sampled seed and final-only handoffs."""

    MODEL_ID = "Qwen/Qwen3-8B"
    REVISION = "b968826d9c46dd6066d109eabc6255188de91218"

    def __init__(
        self,
        model_dir: str | Path,
        event_dir: str | Path,
        seed: int = 17,
        max_new_tokens: int = 2048,
        no_tools_prefix: str = NO_TOOLS_PREFIX,
    ):
        if seed != 17 or max_new_tokens != 2048:
            raise ValueError("Frozen Stage 2 Qwen seed/max_new_tokens are 17/2048")
        super().__init__(event_dir, self.MODEL_ID, no_tools_prefix)
        self.model_dir = Path(model_dir).expanduser().resolve()
        self.seed = seed
        self.max_new_tokens = max_new_tokens
        self._torch = None
        self._tokenizer = None
        self._model = None
        self.load_info: dict[str, Any] | None = None

    def _ensure_loaded(self) -> None:
        if self._model is not None:
            return
        if not os.environ.get("PBS_JOBID"):
            raise BackendError("Refusing local inference outside a PBS compute job")
        if not self.model_dir.is_dir():
            raise BackendError(f"Model directory does not exist: {self.model_dir}")
        os.environ["HF_HUB_OFFLINE"] = "1"
        os.environ["TRANSFORMERS_OFFLINE"] = "1"
        os.environ["HF_DATASETS_OFFLINE"] = "1"
        metadata: dict[str, Any] = {
            "model_id": self.MODEL_ID,
            "model_path": str(self.model_dir),
            "model_revision": self.REVISION,
            "host": platform.node(),
            "pbs_jobid": os.environ.get("PBS_JOBID"),
            "python_version": platform.python_version(),
            "thinking_enabled": True,
            "precision": "bfloat16",
            "seed": self.seed,
            "offline": True,
            "status": "loading",
        }
        _atomic_json(self.event_dir / "load_metadata.json", metadata)
        try:
            import torch
            import transformers
            from transformers import AutoModelForCausalLM, AutoTokenizer

            metadata["torch_version"] = torch.__version__
            metadata["transformers_version"] = transformers.__version__
            metadata["cuda_version"] = torch.version.cuda
            metadata["cuda_visible_devices"] = os.environ.get("CUDA_VISIBLE_DEVICES")
            metadata["visible_gpu_count"] = torch.cuda.device_count()
            if not torch.cuda.is_available() or torch.cuda.device_count() != 1:
                raise BackendError("Expected exactly one visible CUDA GPU in PBS job")
            device = torch.cuda.get_device_properties(0)
            metadata["gpu_name"] = device.name
            metadata["gpu_total_bytes"] = device.total_memory
            if "A100" not in device.name or device.total_memory < 75 * 1024**3:
                raise BackendError("Allocated GPU is not an A100 80GB; model not loaded")
            if not torch.cuda.is_bf16_supported():
                raise BackendError("Allocated GPU does not support bfloat16")
            metadata["driver_version"] = subprocess.run(
                ["nvidia-smi", "--query-gpu=driver_version", "--format=csv,noheader"],
                capture_output=True, text=True, check=False,
            ).stdout.strip()
            _atomic_json(self.event_dir / "load_metadata.json", metadata)
            torch.cuda.reset_peak_memory_stats(0)
            start = time.perf_counter()
            tokenizer = AutoTokenizer.from_pretrained(
                str(self.model_dir), local_files_only=True, trust_remote_code=False
            )
            model = AutoModelForCausalLM.from_pretrained(
                str(self.model_dir), local_files_only=True, trust_remote_code=False,
                torch_dtype=torch.bfloat16, low_cpu_mem_usage=True, device_map=0,
            )
            model.eval()
            torch.cuda.synchronize(0)
            metadata["load_seconds"] = round(time.perf_counter() - start, 3)
            metadata["peak_gpu_allocated_bytes_after_load"] = torch.cuda.max_memory_allocated(0)
            metadata["peak_gpu_reserved_bytes_after_load"] = torch.cuda.max_memory_reserved(0)
            metadata["loaded_config_model_type"] = model.config.model_type
            metadata["loaded_config_architectures"] = model.config.architectures
            metadata["status"] = "loaded"
            _atomic_json(self.event_dir / "load_metadata.json", metadata)
            self._torch = torch
            self._tokenizer = tokenizer
            self._model = model
            self.load_info = metadata
        except Exception:
            metadata["status"] = "load_failed"
            metadata["error"] = traceback.format_exc()
            _atomic_json(self.event_dir / "load_metadata.json", metadata)
            raise

    def call(self, prompt: str, call_id: str) -> dict[str, Any]:
        self._ensure_loaded()
        call_dir, visible, saved = self._claim(prompt, call_id)
        if saved is not None:
            return saved
        torch = self._torch
        tokenizer = self._tokenizer
        model = self._model
        assert torch is not None and tokenizer is not None and model is not None
        settings = {
            "backend": "local_transformers",
            "model_path": str(self.model_dir),
            "model_revision": self.REVISION,
            "thinking_enabled": True,
            "do_sample": True,
            "temperature": 0.6,
            "top_p": 0.95,
            "top_k": 20,
            "min_p": 0.0,
            "max_new_tokens": self.max_new_tokens,
            "seed": self.seed,
            "precision": "bfloat16",
        }
        start = time.perf_counter()
        try:
            messages = [{"role": "user", "content": visible}]
            rendered = tokenizer.apply_chat_template(
                messages, tokenize=False, add_generation_prompt=True,
                enable_thinking=True,
            )
            encoded = tokenizer(
                rendered, return_tensors="pt", add_special_tokens=False
            )
            encoded = {key: value.to("cuda:0") for key, value in encoded.items()}
            input_tokens = int(encoded["input_ids"].shape[-1])
            torch.manual_seed(self.seed)
            torch.cuda.manual_seed_all(self.seed)
            kwargs = {
                "do_sample": True,
                "temperature": 0.6,
                "top_p": 0.95,
                "top_k": 20,
                "min_p": 0.0,
                "max_new_tokens": self.max_new_tokens,
                "use_cache": True,
                "pad_token_id": tokenizer.eos_token_id,
            }
            torch.cuda.synchronize(0)
            generation_start = time.perf_counter()
            with torch.inference_mode():
                output = model.generate(**encoded, **kwargs)
            torch.cuda.synchronize(0)
            generation_seconds = round(time.perf_counter() - generation_start, 3)
            completion_ids = output[0, input_tokens:]
            raw = tokenizer.decode(completion_ids, skip_special_tokens=False)
            reasoning, final, eos_seen, thinking_closed = _split_qwen_output(raw)
            output_tokens = int(completion_ids.numel())
            truncated = output_tokens >= self.max_new_tokens and not eos_seen
            record = {
                "backend": "local_transformers",
                "status": "ok" if thinking_closed and final and not truncated else "incomplete_generation",
                "settings": settings,
                "text": final if thinking_closed else "",
                "raw_response": raw,
                "reasoning_text": reasoning,
                "rendered_prompt": rendered,
                "requested_model": self.MODEL_ID,
                "reported_model": self.MODEL_ID,
                "model_identity_source": "frozen local path and loaded Qwen3 config",
                "model_version": self.REVISION,
                "loaded_config_model_type": model.config.model_type,
                "loaded_config_architectures": model.config.architectures,
                "usage": {
                    "input_tokens": input_tokens,
                    "output_tokens": output_tokens,
                    "total_tokens": input_tokens + output_tokens,
                },
                "duration_seconds": generation_seconds,
                "wall_seconds": round(time.perf_counter() - start, 3),
                "finish_reason": "eos" if eos_seen else "max_tokens_or_other",
                "tool_activity_detected": False,
                "truncated": truncated,
                "thinking_closed": thinking_closed,
                "eos_seen": eos_seen,
                "seed": self.seed,
                "peak_gpu_allocated_bytes": torch.cuda.max_memory_allocated(0),
                "peak_gpu_reserved_bytes": torch.cuda.max_memory_reserved(0),
                "load_metadata_path": str(self.event_dir / "load_metadata.json"),
                "host": platform.node(),
                "pbs_jobid": os.environ.get("PBS_JOBID"),
            }
            saved_record = self._record(call_dir, record)
            if saved_record["status"] != "ok":
                raise BackendError(
                    f"Qwen output lacked a complete final response; inspect {call_dir}"
                )
            return saved_record
        except Exception as exc:
            if not (call_dir / "result.json").exists():
                self._record(call_dir, {
                    "backend": "local_transformers",
                    "status": "execution_error",
                    "settings": settings,
                    "error": f"{type(exc).__name__}: {exc}",
                    "traceback": traceback.format_exc(),
                    "wall_seconds": round(time.perf_counter() - start, 3),
                })
            raise BackendError(f"Local Qwen call failed; inspect {call_dir}: {exc}") from exc
